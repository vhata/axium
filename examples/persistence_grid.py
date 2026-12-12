"""Durable combat continuation through real process exits.

Run ``uv run --no-sync python -m examples.persistence_grid``. These are trusted
developer recovery checks, not a player query interface or a gameplay archive.
The existing combat programs still receive only observations and private memory.
"""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, cast
from unittest.mock import patch

from axium_persistence import Store, hash_session, hash_snapshot
from axium_persistence.session import Session
from axium_protocol import decode_json, encode_json
from axium_rules import Registry
from axium_rules.combat import WRECKAGE, make_registry
from axium_rules.resources import make_registry as resource_registry
from examples.combat_grid import (
    GUARD_ID,
    SCENARIO,
    SOFTWARE_VERSION,
    TICKS,
    Trial,
    make_session,
    run_trial,
)

type WorkerMode = Literal["initialize", "crash-before", "crash-after", "continue", "replay"]
type Ruleset = Literal["combat", "resource"]

PRECOMMIT_EXIT = 71
POSTCOMMIT_EXIT = 72


@dataclass(frozen=True)
class ProcessEvidence:
    """A child reports its published tick immediately before exiting."""

    mode: WorkerMode
    pid: int
    published_tick: int
    returncode: int


@dataclass(frozen=True)
class Demonstration:
    checkpoint: Session
    after_rollback: Session
    after_unpublished_commit: Session
    recovered: Session
    uninterrupted: Trial
    processes: tuple[ProcessEvidence, ...]


def _registry(name: Ruleset) -> Registry:
    return make_registry() if name == "combat" else resource_registry()


def _report(session: Session) -> None:
    # The parent checks this against its own recovery. Nothing here is supplied
    # to a controller, and no private memory or complete world is printed.
    print(
        encode_json({"pid": os.getpid(), "published_tick": session.snapshot.world.tick}),
        flush=True,
    )


def _worker(mode: WorkerMode, path: Path, ruleset: Ruleset, end_tick: int) -> None:
    registry = _registry(ruleset)
    if mode == "initialize":
        if ruleset != "combat":
            raise ValueError("the demonstration initializes only the existing combat scenario")
        session, _ = make_session("destroy")
        with Store.create(path, session, registry, checkpoint_interval=2) as store:
            while store.session.snapshot.world.tick < 2:
                store.advance()
            _report(store.session)
        return
    if mode == "replay":
        _report(recover_without_controllers(path, registry))
        return
    with Store.open(path, registry) as store:
        if mode in ("crash-before", "crash-after"):
            point = "before_commit" if mode == "crash-before" else "after_commit"
            code = PRECOMMIT_EXIT if mode == "crash-before" else POSTCOMMIT_EXIT

            def terminate_at_boundary(stage: str) -> None:
                if stage == point:
                    _report(store.session)
                    # Deliberately bypass context-manager cleanup and Python
                    # exception handling, leaving SQLite to recover on reopen.
                    os._exit(code)

            store.advance(fault=terminate_at_boundary)
            raise AssertionError(f"the {point} failure injection did not run")
        while store.session.snapshot.world.tick < end_tick:
            store.advance()
        _report(store.session)


def run_child(
    mode: WorkerMode,
    path: Path,
    *,
    ruleset: Ruleset = "combat",
    end_tick: int = TICKS,
) -> ProcessEvidence:
    """Run one independent process with its own storage connection and memory."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "examples.persistence_grid",
            "--worker",
            mode,
            str(path.resolve()),
            ruleset,
            str(end_tick),
        ],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    expected_code = {
        "initialize": 0,
        "crash-before": PRECOMMIT_EXIT,
        "crash-after": POSTCOMMIT_EXIT,
        "continue": 0,
        "replay": 0,
    }[mode]
    if result.returncode != expected_code:
        raise RuntimeError(
            f"{mode} exited {result.returncode}, expected {expected_code}: "
            f"stdout={result.stdout!r}; stderr={result.stderr!r}"
        )
    report = decode_json(result.stdout)
    if not isinstance(report, dict):
        raise ValueError("child recovery report must be an object")
    pid, tick = report.get("pid"), report.get("published_tick")
    if type(pid) is not int or pid == os.getpid() or type(tick) is not int:
        raise ValueError("child recovery report lacks its process identity and published tick")
    return ProcessEvidence(mode, pid, tick, result.returncode)


def recover_without_controllers(path: Path, registry: Registry) -> Session:
    """Verify authoritative history and recover continuation without software."""
    with patch("subprocess.Popen", side_effect=AssertionError("recovery invoked a controller")):
        with Store.open(path, registry) as store:
            if store.replay() != store.session.snapshot:
                raise AssertionError("accepted-input replay differs from recovered authority")
            return store.session


def run_demonstration(path: Path) -> Demonstration:
    """Compare one interrupted encounter with its uninterrupted execution.

    Both use guarded-deposit-v1, combat-v1, protocol 5, seed 11, 32 ticks,
    combat-base/expedition/guard version 2 and the destruction policy. This
    fixed synthetic comparison demonstrates recovery, not gameplay balance.
    """
    uninterrupted = run_trial("destroy")
    registry = make_registry()
    evidence = [run_child("initialize", path)]
    checkpoint = recover_without_controllers(path, registry)
    if checkpoint != uninterrupted.turns[1].session:
        raise AssertionError("checkpoint differs from uninterrupted tick 2")
    if not checkpoint.snapshot.world.data.pending_messages:
        raise AssertionError("the restart checkpoint must contain pending communication")

    evidence.append(run_child("crash-before", path))
    after_rollback = recover_without_controllers(path, registry)
    if after_rollback != checkpoint:
        raise AssertionError("pre-commit process loss changed committed progress")

    evidence.append(run_child("crash-after", path))
    after_commit = recover_without_controllers(path, registry)
    if evidence[-1].published_tick != 2 or after_commit != uninterrupted.turns[2].session:
        raise AssertionError("committed tick 3 did not recover beyond the process's old tick 2")
    guard = after_commit.snapshot.world.data.get_entity(GUARD_ID)
    if guard is None or guard.get_component(WRECKAGE) is None:
        raise AssertionError("recovery lost the structurally destroyed guard")
    if any(item.entity_id == GUARD_ID for item in after_commit.deployments):
        raise AssertionError("recovery revived a retired controller")

    evidence.append(run_child("continue", path))
    recovered = recover_without_controllers(path, registry)
    if recovered != uninterrupted.session:
        raise AssertionError("restarted autonomous continuation differs from uninterrupted play")
    if hash_session(recovered) != hash_session(uninterrupted.session):
        raise AssertionError("canonical checkpoint hashes disagree after equivalent execution")
    return Demonstration(
        checkpoint,
        after_rollback,
        after_commit,
        recovered,
        uninterrupted,
        tuple(evidence),
    )


def main() -> None:
    if len(sys.argv) > 1:
        if len(sys.argv) != 6 or sys.argv[1] != "--worker":
            raise SystemExit("Run this developer demonstration without arguments.")
        mode, ruleset = sys.argv[2], sys.argv[4]
        if mode not in ("initialize", "crash-before", "crash-after", "continue", "replay"):
            raise SystemExit("unknown recovery worker mode")
        if ruleset not in ("combat", "resource"):
            raise SystemExit("unknown recovery worker ruleset")
        _worker(cast(WorkerMode, mode), Path(sys.argv[3]), cast(Ruleset, ruleset), int(sys.argv[5]))
        return
    with TemporaryDirectory(prefix="axium-persistence-") as directory:
        result = run_demonstration(Path(directory) / "session.sqlite")
        print(f"{SCENARIO}; combat-v1; protocol=5; seed=11; ticks={TICKS}; policy=destroy")
        print(
            f"combat-base/expedition/guard={SOFTWARE_VERSION}; "
            "memory_schema=1; checkpoint interval=2."
        )
        print("DEVELOPER recovery evidence; no authoritative data enters controller requests.")
        for process in result.processes:
            print(
                f"  {process.mode}: pid={process.pid}, "
                f"published_tick={process.published_tick}, exit={process.returncode}"
            )
        print("Tick 2 checkpoint retained pending radio, damaged hardware and private memories.")
        print(
            "Pre-commit process loss recovered tick 2; committed unpublished loss recovered tick 3."
        )
        print("Retired guard stayed retired; survivors continued to tick 32 and repaired damage.")
        print("Full session equals uninterrupted play; accepted-input replay ran no controllers.")
        print(f"Authoritative snapshot SHA-256: {hash_snapshot(result.recovered.snapshot)}")
        print(f"Complete session SHA-256:       {hash_session(result.recovered)}")
        print("Matter and energy balance under the existing encounter's accounting checks.")
        print("Trusted subprocess host effects are outside database rollback guarantees.")


if __name__ == "__main__":
    main()
