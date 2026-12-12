"""Play the first-controller tutorial and copied civilization over loopback HTTP."""

import json
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from axium_client import Client
from examples.server_lifecycle import Server, tick

AXIUM = Path(sys.executable).with_name("axium")


@pytest.fixture
def civilization(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    source = Path(__file__).resolve().parents[1] / "civilization-starter"
    player = tmp_path / "civilization"
    player.mkdir()
    for script in ("factory.py", "patrol.py", "workflow.py"):
        shutil.copyfile(source / script, player / script)
    world = tmp_path / "world"
    # The operator's startup probe uses urllib. Keep even temporary tokens local.
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("AXIUM_TOKEN_FILE", str(world / "management.token"))
    subprocess.run(
        [sys.executable, "-m", "axium_server", "init", "--data-dir", world],
        check=True,
        timeout=30,
    )
    return player


@contextmanager
def serving(root: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    server = Server.start(root / "world", root / "server.log", state="paused")
    try:
        monkeypatch.setenv("AXIUM_URL", f"http://127.0.0.1:{server.port}")
        yield server
    finally:
        server.stop()


def command(directory: Path, *args: str | Path) -> dict[str, Any]:
    output = subprocess.check_output(args, cwd=directory, timeout=120)
    result = json.loads(output)
    assert isinstance(result, dict)
    return result


def test_first_controller(civilization: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def cli(*args: str) -> dict[str, Any]:
        return command(civilization, AXIUM, *args)

    def deploy(version: str, mode: str) -> dict[str, Any]:
        software = ("--identity", "tutorial-factory", "--version", version)
        cli(
            "software", "publish", "factory.py", *software, "--memory-schema", "tutorial-factory-v1"
        )
        return cli("deployments", "replace", "1", *software, "--memory-mode", mode)

    with serving(civilization.parent, monkeypatch) as server:
        assert cli("ops", "status")["committed_tick"] == 0
        home = cli("observe")
        assert home["home_entity_id"] == 1
        assert home["observation"]["position"] == {"x": 1, "y": 7}
        assert home["observation"]["storage"] == {"amount": 0, "capacity": 40}
        assert [item["entity_id"] for item in cli("targets")["targets"]] == [1, 2]
        assert deploy("1", "reset")["revision"] == 1
        assert cli("ops", "step")["committed_tick"] == 1
        assert cli("targets")["targets"][1]["position"] == {"x": 2, "y": 7}

        client = Client.from_config()
        deliveries = []
        previous = 0
        for _ in range(80):
            observed = client.observation()
            base = observed["observation"]
            assert isinstance(base, dict) and isinstance(base["storage"], dict)
            amount = base["storage"]["amount"]
            assert type(amount) is int
            if amount != previous:
                deliveries.append((observed["tick"], amount))
                previous = amount
            if amount >= 6:
                break
            client.step()
        assert deliveries == [(23, 2), (48, 4), (73, 6)]

        factory = civilization / "factory.py"
        factory.write_text(factory.read_text().replace("BUILD_LIMIT = 0", "BUILD_LIMIT = 1", 1))
        receipt = deploy("2", "retain")
        assert (receipt["committed_tick"], receipt["revision"]) == (73, 75)
        assert cli("ops", "step")["committed_tick"] == 74
        result = cli("observe")["observation"]
        assert result["storage"]["amount"] == 0
        assert result["previous_outcomes"] == [
            {"action": "manufacture", "index": 0, "reason": None, "status": "applied"}
        ]
        newborn = cli("targets")["targets"][-1]
        assert newborn == {"entity_id": 4, "position": {"x": 1, "y": 8}, "software": None}

        (civilization / "patrol-memory.json").write_text('{"home": {"x": 1, "y": 7}}')
        patrol = ("--identity", "tutorial-patrol", "--version", "1")
        cli("software", "publish", "patrol.py", *patrol, "--memory-schema", "tutorial-patrol-v1")
        cli(
            "deployments",
            "install",
            "4",
            *patrol,
            "--memory-mode",
            "reset",
            "--memory-file",
            "patrol-memory.json",
        )
        for _ in range(5):
            client.step()
        unit = next(item for item in cli("targets")["targets"] if item["entity_id"] == 4)
        assert unit["software"] == {"identity": "tutorial-patrol", "version": "1"}
        assert unit["position"] != newborn["position"]

        # Shorten the wait for unattended ticks and poll instead of sleeping.
        cli("ops", "interval", "0.1")
        cli("ops", "resume")
        server.until(lambda status: tick(status) >= 81)
        paused = cli("ops", "pause")
        targets = cli("targets")

    with serving(civilization.parent, monkeypatch):
        assert cli("ops", "status") == paused
        assert cli("targets") == targets


def test_copied_starter_workflow(civilization: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with serving(civilization.parent, monkeypatch):
        result = command(civilization, sys.executable, "-I", "workflow.py", "run")
        assert result["new_entity_id"] == 4
        assert result["committed_tick"] == 87
        assert result["remote_target_rejected"] is True
    with serving(civilization.parent, monkeypatch):
        verified = command(civilization, sys.executable, "-I", "workflow.py", "verify")
        assert verified == {"committed_tick": 87, "restart_continuity": "verified"}
