"""Real-process operator demonstration; trusted local diagnostics stay off HTTP.

Run ``uv run --no-sync python -m examples.server_lifecycle --duration 60``.
Owns temporary data, initializes once, and exercises real HTTP and process
restart. This is one fixed synthetic starter workload, not a scale benchmark.
"""

from __future__ import annotations

import argparse
import json
import platform
import signal
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, cast

from axium_persistence import Store, hash_session
from axium_rules.combat import make_registry


def tick(status: dict[str, object]) -> int:
    value = status["committed_tick"]
    assert type(value) is int
    return value


def request(
    port: int,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, object] | None = None,
    expected: int = 200,
    token: str = "",
) -> dict[str, object]:
    body = json.dumps(payload).encode() if payload is not None else None
    operation = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method=method,
    )
    try:
        response = urllib.request.urlopen(operation, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        if response.status != expected:
            raise AssertionError(f"{method} {path}: expected {expected}, got {response.status}")
        result = json.load(response)
    assert isinstance(result, dict)
    return cast(dict[str, object], result)


@dataclass
class Server:
    process: subprocess.Popen[bytes]
    port: int
    log: IO[bytes]
    startup_seconds: float
    token: str

    @classmethod
    def start(cls, data: Path, log_path: Path, *, state: str) -> Server:
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        log = log_path.open("ab")
        started = time.monotonic()
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "axium_server",
                "serve",
                "--data-dir",
                str(data),
                "--port",
                str(port),
            ],
            stdout=log,
            stderr=log,
        )
        server = cls(process, port, log, 0, (data / "management.token").read_text().strip())
        try:
            server.until(lambda value: value["state"] == state)
        except BaseException:
            server.stop()
            print(log_path.read_text(), file=sys.stderr)
            raise
        server.startup_seconds = time.monotonic() - started
        return server

    def until(self, predicate: Callable[[dict[str, object]], bool]) -> dict[str, object]:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise AssertionError(f"server exited with code {self.process.returncode}")
            try:
                status = request(self.port, "/status", token=self.token)
            except (OSError, urllib.error.URLError):
                time.sleep(0.02)
                continue
            if predicate(status):
                return status
            if status["state"] == "failed":
                raise AssertionError(f"world failed: {status['error_code']}")
            time.sleep(0.02)
        raise AssertionError("server did not reach the expected state within 20 seconds")

    def command(self, name: str) -> dict[str, object]:
        return request(self.port, f"/{name}", method="POST", payload={}, token=self.token)

    def interval(self, seconds: float) -> dict[str, object]:
        return request(
            self.port, "/interval", method="PUT", payload={"seconds": seconds}, token=self.token
        )

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=40)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
                raise AssertionError("server exceeded its graceful shutdown allowance") from None
        self.log.close()
        # Uvicorn re-raises the handled SIGTERM after ASGI shutdown.
        if self.process.returncode not in (0, -signal.SIGTERM):
            raise AssertionError(f"server shutdown exited with {self.process.returncode}")


def diagnostics(database: Path) -> tuple[int, str, tuple[str, ...], float]:
    started = time.monotonic()
    with Store.open(database, make_registry()) as store:
        result = (
            store.session.snapshot.world.tick,
            hash_session(store.session),
            tuple(deployment.memory_json for deployment in store.session.deployments),
        )
    return *result, time.monotonic() - started


def demonstrate(*, duration: float = 60.0) -> dict[str, object]:
    if not 0 <= duration <= 3600:
        raise ValueError("duration must be in [0, 3600] seconds")
    with tempfile.TemporaryDirectory(prefix="axium-server-lifecycle-") as temporary:
        root = Path(temporary)
        data, log_path = root / "civilization", root / "server.log"
        initialization = subprocess.run(
            [
                sys.executable,
                "-m",
                "axium_server",
                "init",
                "--data-dir",
                str(data),
                "--scenario",
                "starter-v1",
                "--seed",
                "11",
                "--interval",
                "0.1",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        assert json.loads(initialization.stdout)["state"] == "paused"
        database = data / "world.sqlite3"
        origin = diagnostics(database)
        origin_bytes = database.stat().st_size
        server = Server.start(data, log_path, state="paused")
        process_ids = [server.process.pid]
        try:
            assert tick(request(server.port, "/status", token=server.token)) == 0
            assert request(server.port, "/livez") == {"live": True}
            assert request(server.port, "/readyz")["ready"] is True
            server.command("resume")
            server.until(lambda value: tick(value) >= 3)
            paused = server.command("pause")
            time.sleep(0.25)
            assert tick(request(server.port, "/status", token=server.token)) == tick(paused)
            stepped = server.command("step")
            assert tick(stepped) == tick(paused) + 1
            assert stepped["state"] == "paused"
            latency = []
            for _ in range(5):
                started = time.monotonic()
                server.command("step")
                latency.append(time.monotonic() - started)
            before_run = tick(server.command("resume"))
            started = time.monotonic()
            while time.monotonic() - started < duration:
                time.sleep(max(0, min(0.2, duration - (time.monotonic() - started))))
            server.until(lambda value: tick(value) >= before_run + 2)
            after_run = server.command("pause")
            measured_seconds = time.monotonic() - started
            run_ticks = tick(after_run) - before_run
            # Long enough to inspect the first recovered head before a new
            # scheduling boundary. This interval also persists across restart.
            server.interval(2.0)
            server.command("resume")
        finally:
            server.stop()
        stopped = diagnostics(database)
        assert stopped[0] > origin[0]
        assert stopped[2] != origin[2]
        time.sleep(2.1)  # Longer than the interval: downtime must not tick.
        during_downtime = diagnostics(database)
        assert stopped[:3] == during_downtime[:3]
        server = Server.start(data, log_path, state="running")
        process_ids.append(server.process.pid)
        restart_seconds = server.startup_seconds
        try:
            resumed = server.command("pause")
            assert tick(resumed) == stopped[0]
            assert resumed["tick_interval"] == 2.0
            # Paused but live: a trusted read-only recovery verifies private
            # memories and complete session hash without adding an HTTP leak.
            recovered = diagnostics(database)
            assert stopped[:3] == recovered[:3]
            assert tick(server.command("step")) == stopped[0] + 1
            server.interval(0.1)
            server.command("resume")
            server.until(lambda value: tick(value) >= stopped[0] + 3)
            server.command("pause")
        finally:
            server.stop()
        final = diagnostics(database)
        with Store.open(database, make_registry()) as store:
            entity_count = len(store.session.snapshot.world.data.entities)
            deployment_count = len(store.session.deployments)
        with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True) as connection:
            checkpoint_count = connection.execute("SELECT count(*) FROM checkpoints").fetchone()[0]
        artifact = data / "artifacts" / "gather.py"
        saved_artifact = artifact.with_suffix(".missing")
        artifact.rename(saved_artifact)
        server = Server.start(data, log_path, state="failed")
        process_ids.append(server.process.pid)
        try:
            failed = request(server.port, "/status", token=server.token)
            assert failed["ready"] is False
            assert failed["error_code"] is not None
            assert request(server.port, "/livez") == {"live": True}
            assert request(server.port, "/readyz", expected=503)["ready"] is False
            assert diagnostics(database)[:3] == final[:3]
            assert saved_artifact.exists() and not artifact.exists()
        finally:
            server.stop()
        return {
            "python": sys.version,
            "platform": platform.platform(),
            "scenario": "starter-v1",
            "ruleset": "combat-v1",
            "seed": 11,
            "controller_versions": {"starter-gather": "3", "starter-manufacture": "3"},
            "initial_deployments": 2,
            "final_deployments": deployment_count,
            "final_entities": entity_count,
            "final_controller_memory_utf8_bytes": sum(
                len(value.encode("utf-8")) for value in final[2]
            ),
            "checkpoint_interval": 5,
            "retained_checkpoints": checkpoint_count,
            "process_ids": process_ids,
            "last_committed_tick": final[0],
            "run_seconds": round(measured_seconds, 3),
            "autonomous_run_ticks": run_ticks,
            "initial_database_bytes": origin_bytes,
            "final_database_bytes": database.stat().st_size,
            "step_http_latency_samples": len(latency),
            "step_http_latency_median_seconds": round(statistics.median(latency), 6),
            "step_http_latency_max_seconds": round(max(latency), 6),
            "recovery_seconds": round(final[3], 6),
            "server_restart_to_ready_seconds": round(restart_seconds, 6),
            "pause_step_downtime_memory_continuity": "verified",
            "missing_artifact_no_reset": "verified",
            "limits": (
                "one fixed local workload; step latency includes controllers, SQLite and HTTP; "
                "no Docker runtime or filesystem power-loss proof"
            ),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=60.0)
    args = parser.parse_args()
    print(json.dumps(demonstrate(duration=args.duration), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
