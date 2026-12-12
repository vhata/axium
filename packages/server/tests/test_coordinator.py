"""Controllable scheduling and real durable-owner lifecycle checks."""

import json
import shutil
import sqlite3
import sys
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from axium_engine import Simulation
from axium_persistence import Session, Store, Turn, hash_session
from axium_persistence import store as store_module
from axium_rules import PreparedTick, RulesWorld
from axium_rules.combat import make_registry
from axium_rules.spatial import POSITION, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from axium_server.cli import main
from axium_server.coordinator import Coordinator, next_deadline
from axium_server.models import OperationError, Status
from axium_server.player_store import initialize_player
from axium_server.settings import SettingsStore, initialize_settings


class Clock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value

    def set(self, owner: Coordinator, value: float) -> None:
        with owner._condition:
            self.value = value
            owner._condition.notify_all()


def wait(owner: Coordinator, predicate: Callable[[Status], bool]) -> Status:
    with owner._condition:
        assert owner._condition.wait_for(lambda: predicate(owner.status()), timeout=5)
        return owner.status()


def initialize(path: Path, *, paused: bool = True, interval: float = 5) -> Path:
    (path / "artifacts").mkdir()
    script = path / "artifacts" / "gather.py"
    script.write_text("""import json, sys
request = json.load(sys.stdin)
count = (request["memory"] or {}).get("count", 0) + 1
print(json.dumps({"protocol_version": 5, "actions": [], "memory": {"count": count}}))
""")
    world, entity = RulesWorld(terrain=GridTerrain(2, (True,) * 4)).create_entity(
        (POSITION.make(Position(0, 0)),)
    )
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    software = Software("counter", "1", (sys.executable, "-I", "-S", str(script)))
    with Store.create(
        path / "world.sqlite3",
        Session(simulation.snapshot(), (Deployment(entity, software),)),
        registry,
    ) as store:
        initialize_player(path, store.session)
    initialize_settings(path / "world.sqlite3", paused=paused, interval=interval)
    return script


@contextmanager
def running(path: Path, clock: Clock | None = None) -> Iterator[Coordinator]:
    owner = Coordinator(path) if clock is None else Coordinator(path, clock=clock)
    owner.start()
    wait(owner, lambda status: status.state != "initializing")
    try:
        yield owner
    finally:
        owner.stop()


def counts(path: Path) -> tuple[int, int, str]:
    with Store.open(path / "world.sqlite3", make_registry()) as store:
        return (
            store.session.snapshot.world.tick,
            json.loads(store.session.deployments[0].memory_json)["count"],
            hash_session(store.session),
        )


@pytest.mark.parametrize(
    ("previous", "now", "interval", "expected"),
    [
        (105, 105, 5, 110),
        (105, 109, 5, 110),
        (105, 120, 5, 125),
        (105, 121, 5, 125),
        (100, 100.02, 0.01, 100.03),
        (1000, 1000.05, 0.01, 1000.06),
    ],
)
def test_cadence_skips_elapsed_opportunities(
    previous: float, now: float, interval: float, expected: float
) -> None:
    assert next_deadline(previous, now, interval) == pytest.approx(expected, abs=1e-12)


def test_monotonic_cadence_pause_step_resume_and_interval(tmp_path: Path) -> None:
    initialize(tmp_path)
    clock = Clock()
    with running(tmp_path, clock) as owner:
        assert owner.status().state == "paused"
        assert owner.submit("resume").result(5).committed_tick == 0
        clock.set(owner, 104)
        assert owner.submit("resume").result(5).committed_tick == 0
        clock.set(owner, 105)
        wait(owner, lambda status: status.committed_tick == 1 and not status.tick_in_progress)
        assert owner.submit("pause").result(5).committed_tick == 1
        clock.set(owner, 10000)
        assert owner.submit("pause").result(5).committed_tick == 1
        assert owner.submit("step").result(5).committed_tick == 2
        assert owner.submit("interval", interval=2).result(5).tick_interval == 2
        assert owner.submit("resume").result(5).state == "running"
        clock.set(owner, 10001)
        assert owner.submit("resume").result(5).committed_tick == 2
        clock.set(owner, 10002)
        wait(owner, lambda status: status.committed_tick == 3 and not status.tick_in_progress)
        assert owner.submit("pause").result(5).committed_tick == 3
    assert counts(tmp_path)[:2] == (3, 3)


def test_interval_change_resets_next_boundary(tmp_path: Path) -> None:
    initialize(tmp_path, paused=False)
    clock = Clock()
    with running(tmp_path, clock) as owner:
        clock.set(owner, 104)
        owner.submit("interval", interval=10).result(5)
        clock.set(owner, 105)
        assert owner.submit("resume").result(5).committed_tick == 0
        clock.set(owner, 114)
        wait(owner, lambda status: status.committed_tick == 1 and not status.tick_in_progress)


def test_slow_tick_never_overlaps_or_catches_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path, paused=False)
    clock = Clock()
    entered, release = threading.Event(), threading.Event()
    advance = Store.advance
    calls = 0
    active = 0

    def slow(self: Store, *args: Any, **kwargs: Any) -> Turn:
        nonlocal calls, active
        calls += 1
        active += 1
        assert active == 1
        entered.set()
        assert release.wait(5)
        result = advance(self, *args, **kwargs)
        active -= 1
        return result

    monkeypatch.setattr(Store, "advance", slow)
    with running(tmp_path, clock) as owner:
        clock.set(owner, 105)
        assert entered.wait(5)
        clock.set(owner, 121)
        assert owner.status().committed_tick == 0
        release.set()
        wait(owner, lambda status: status.committed_tick == 1 and not status.tick_in_progress)
        assert owner.submit("resume").result(5).committed_tick == 1
        assert calls == 1
        clock.set(owner, 124)
        assert owner.submit("resume").result(5).committed_tick == 1
        clock.set(owner, 125)
        wait(owner, lambda status: status.committed_tick == 2 and not status.tick_in_progress)
        owner.submit("pause").result(5)
        assert calls == 2


def test_concurrent_steps_are_serial_and_memory_survives_restart(tmp_path: Path) -> None:
    initialize(tmp_path)
    with running(tmp_path) as owner, ThreadPoolExecutor(max_workers=8) as callers:
        futures = [callers.submit(lambda: owner.submit("step").result(5)) for _ in range(12)]
        ticks = [future.result(10).committed_tick for future in futures]
        assert set(ticks) == set(range(1, 13))
        owner.submit("interval", interval=37).result(5)
    expected = counts(tmp_path)
    assert expected[:2] == (12, 12)
    clock = Clock()
    clock.value = 999999
    with running(tmp_path, clock) as owner:
        assert owner.status().state == "paused"
        assert owner.status().tick_interval == 37
        assert owner.status().committed_tick == 12
        assert counts(tmp_path) == expected
        assert owner.submit("step").result(5).committed_tick == 13
    assert counts(tmp_path)[:2] == (13, 13)


def test_running_restart_starts_a_fresh_interval(tmp_path: Path) -> None:
    initialize(tmp_path, paused=False)
    clock = Clock()
    with running(tmp_path, clock) as owner:
        clock.set(owner, 105)
        wait(owner, lambda status: status.committed_tick == 1 and not status.tick_in_progress)
    clock.value = 100000
    with running(tmp_path, clock) as owner:
        assert owner.submit("resume").result(5).committed_tick == 1
        clock.set(owner, 100004)
        assert owner.submit("resume").result(5).committed_tick == 1
        clock.set(owner, 100005)
        wait(owner, lambda status: status.committed_tick == 2 and not status.tick_in_progress)


def test_pause_waits_for_boundary_and_canceled_queue_is_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path, paused=False)
    clock = Clock()
    entered, release = threading.Event(), threading.Event()
    advance = Store.advance

    def blocked(self: Store, *args: Any, **kwargs: Any) -> Turn:
        entered.set()
        assert release.wait(5)
        return advance(self, *args, **kwargs)

    monkeypatch.setattr(Store, "advance", blocked)
    with running(tmp_path, clock) as owner:
        clock.set(owner, 105)
        assert entered.wait(5)
        canceled = owner.submit("interval", interval=9)
        assert canceled.cancel()
        pause = owner.submit("pause")
        step = owner.submit("step")
        assert not pause.done() and not step.done()
        assert owner.status().committed_tick == 0
        release.set()
        assert pause.result(5).committed_tick == 1
        assert step.result(5).committed_tick == 2
        assert owner.status().state == "paused" and owner.status().tick_interval == 5


def test_shutdown_finishes_inflight_tick_rejects_queued_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)
    entered, release, stopped = threading.Event(), threading.Event(), threading.Event()
    advance = Store.advance

    def blocked(self: Store, *args: Any, **kwargs: Any) -> Turn:
        entered.set()
        assert release.wait(5)
        return advance(self, *args, **kwargs)

    monkeypatch.setattr(Store, "advance", blocked)
    with running(tmp_path) as owner:
        first = owner.submit("step")
        assert entered.wait(5)
        second = owner.submit("step")

        def shutdown() -> None:
            owner.stop()
            stopped.set()

        stopping = threading.Thread(target=shutdown)
        stopping.start()
        wait(owner, lambda status: status.state == "stopping")
        assert not stopped.is_set()
        with pytest.raises(OperationError):
            second.result(5)
        with pytest.raises(OperationError):
            owner.submit("resume").result(5)
        release.set()
        assert first.result(5).committed_tick == 1
        stopping.join(5)
        assert stopped.is_set() and owner.status().state == "stopped"
    assert counts(tmp_path)[:2] == (1, 1)


def test_stop_during_initial_recovery_never_starts_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path, paused=False, interval=0.01)
    entered, release = threading.Event(), threading.Event()
    original = Store.open

    def blocked(path: Path, registry: Any) -> Store:
        entered.set()
        assert release.wait(5)
        return original(path, registry)

    monkeypatch.setattr(Store, "open", blocked)
    owner = Coordinator(tmp_path)
    owner.start()
    assert entered.wait(5)
    stopping = threading.Thread(target=owner.stop)
    stopping.start()
    wait(owner, lambda status: status.state == "stopping")
    release.set()
    stopping.join(5)
    assert owner.status().state == "stopped" and owner.status().committed_tick == 0


@pytest.mark.parametrize("stage", ["before_commit", "after_commit"])
def test_failure_recovers_durable_head_and_never_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    initialize(tmp_path)
    advance = Store.advance
    calls = 0

    def fail(where: str) -> None:
        if stage == where:
            raise RuntimeError("private diagnostic must stay out of status")

    def failing(self: Store, *args: Any, **kwargs: Any) -> Turn:
        nonlocal calls
        calls += 1
        return advance(self, *args, fault=fail, **kwargs)

    monkeypatch.setattr(Store, "advance", failing)
    with running(tmp_path) as owner:
        with pytest.raises(OperationError):
            owner.submit("step").result(5)
        status = owner.status()
        assert status.state == "failed" and status.recovery_required and not status.ready
        assert status.committed_tick == (1 if stage == "after_commit" else 0)
        assert status.error_code == "transition_failure"
        with pytest.raises(OperationError):
            owner.submit("resume").result(5)
        assert calls == 1
    monkeypatch.setattr(Store, "advance", advance)
    with running(tmp_path) as owner:
        assert owner.status().state == "paused"
        owner.submit("step").result(5)
    assert counts(tmp_path)[:2] == ((2, 2) if stage == "after_commit" else (1, 1))


def test_persistence_failure_latches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    initialize(tmp_path)

    def fail(*args: Any, **kwargs: Any) -> Turn:
        raise sqlite3.OperationalError("disk unavailable")

    monkeypatch.setattr(store_module, "advance", fail)
    with running(tmp_path) as owner:
        with pytest.raises(OperationError):
            owner.submit("step").result(5)
        assert owner.status().error_code == "persistence_failure"
        assert owner.status().committed_tick == 0
        assert owner.status().state == "failed"


@pytest.mark.parametrize("change", ["missing", "changed"])
def test_artifact_failure_at_startup_does_not_run_or_reset(tmp_path: Path, change: str) -> None:
    script = initialize(tmp_path, paused=False)
    if change == "missing":
        script.unlink()
    else:
        script.write_text("raise SystemExit(0)")
    with running(tmp_path) as owner:
        assert owner.status().state == "failed"
        assert owner.status().error_code == "software_unavailable"
        wait(owner, lambda status: status.tick_interval == 5)
        assert owner.status().committed_tick == 0
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert store.session.snapshot.world.tick == 0


def test_resume_verifies_artifacts_before_acknowledging(tmp_path: Path) -> None:
    script = initialize(tmp_path)
    with running(tmp_path) as owner:
        script.unlink()
        with pytest.raises(OperationError):
            owner.submit("resume").result(5)
        assert owner.status().error_code == "software_unavailable"
        assert owner.status().state == "failed" and owner.status().committed_tick == 0


def test_ordinary_controller_failure_commits_tick_and_retains_memory(tmp_path: Path) -> None:
    initialize(tmp_path)
    failing = tmp_path / "artifacts" / "failure.py"
    failing.write_text("raise RuntimeError('ordinary invocation failure')")
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        deployment = store.session.deployments[0]
        new = replace(
            deployment,
            software=Software("failure", "1", (sys.executable, "-I", "-S", str(failing))),
            memory_json='{"count":7}',
        )
        store.advance(deployments=(new,))
    with running(tmp_path) as owner:
        assert owner.submit("step").result(5).committed_tick == 2
        assert owner.status().ready
    assert counts(tmp_path)[:2] == (2, 7)


def test_stale_external_store_is_rejected_before_controller_invocation(tmp_path: Path) -> None:
    initialize(tmp_path)
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as stale:
        with running(tmp_path) as owner:
            owner.submit("step").result(5)
            with pytest.raises(store_module.StaleSession):
                stale.advance()


def test_competing_coordinator_cannot_change_settings(tmp_path: Path) -> None:
    initialize(tmp_path, paused=False)
    clock = Clock()
    with running(tmp_path, clock) as owner, running(tmp_path, clock) as other:
        assert owner.status().state == "running"
        assert other.status().state == "failed" and other.status().error_code == "world_in_use"
        settings = SettingsStore(tmp_path / "world.sqlite3")
        assert not settings.value.paused
        settings.close()
    assert other.status().state == "stopped"


def test_interrupted_tick_marker_recovers_and_pauses(tmp_path: Path) -> None:
    initialize(tmp_path, paused=False)
    settings = SettingsStore(tmp_path / "world.sqlite3")
    settings.save(replace(settings.value, tick_active=True))
    settings.close()
    with running(tmp_path) as owner:
        assert owner.status().state == "paused" and owner.status().committed_tick == 0
        assert owner.submit("step").result(5).committed_tick == 1


@pytest.mark.parametrize("existing", [False, True])
def test_missing_initialization_never_creates_files(tmp_path: Path, existing: bool) -> None:
    data = tmp_path / "world"
    if existing:
        data.mkdir()
    with running(data) as owner:
        assert owner.status().state == "failed"
        assert owner.status().error_code == "initialization_required"
    for command in ("inspect", "validate"):
        assert main([command, "--data-dir", str(data)]) == 1
    assert data.exists() == existing
    assert not (data / "world.sqlite3").exists()
    assert not (data / ".owner.lock").exists()


@pytest.mark.parametrize("keep_original", [True, False])
def test_relocated_world_refuses_to_run_original_scripts(
    tmp_path: Path,
    keep_original: bool,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source, copy = tmp_path / "original", tmp_path / "copy"
    source.mkdir()
    script = initialize(source, paused=False)
    if keep_original:
        shutil.copytree(source, copy)
    else:
        source.rename(copy)
    assert main(["validate", "--data-dir", str(copy)]) == 1
    diagnostic = capsys.readouterr().err
    with running(copy, Clock()) as owner:
        assert owner.status().state == "failed"
        assert owner.status().error_code == "software_unavailable"
    for output in (diagnostic, caplog.text):
        assert str(script) in output and str(copy / "artifacts") in output
    if keep_original:
        alias = tmp_path / "alias"
        alias.symlink_to(source, target_is_directory=True)
        with running(alias, Clock()) as owner:
            assert owner.status().state == "running"
            assert owner.status().committed_tick == 0


def test_missing_controller_python_reports_recorded_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    executable = tmp_path / "program" / "python"
    executable.parent.mkdir()
    executable.symlink_to(sys.executable)
    with monkeypatch.context() as context:
        context.setattr(sys, "executable", str(executable))
        initialize(tmp_path)
    executable.unlink()
    assert main(["validate", "--data-dir", str(tmp_path)]) == 1
    diagnostic = capsys.readouterr().err
    with running(tmp_path) as owner:
        assert owner.status().error_code == "software_unavailable"
        assert str(executable) not in str(owner.status())
    for output in (diagnostic, caplog.text):
        assert f"controller executable is missing: {executable}" in output


def test_invalid_operations_do_not_fail_owner(tmp_path: Path) -> None:
    initialize(tmp_path, paused=False)
    with running(tmp_path, Clock()) as owner:
        with pytest.raises(OperationError, match="world_not_paused"):
            owner.submit("step").result(5)
        with pytest.raises(OperationError, match="invalid_request"):
            owner.submit("interval", interval=float("nan")).result(5)
        assert owner.status().ready and owner.status().committed_tick == 0


def test_stop_between_timer_selection_and_admission_prevents_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path, paused=False)
    clock = Clock()
    selected, release = threading.Event(), threading.Event()
    tick = Coordinator._tick

    def delayed_admission(self: Coordinator) -> bool:
        selected.set()
        assert release.wait(5)
        return tick(self)

    monkeypatch.setattr(Coordinator, "_tick", delayed_admission)
    with running(tmp_path, clock) as owner:
        clock.set(owner, 105)
        assert selected.wait(5)
        assert not owner.status().tick_in_progress
        stopping = threading.Thread(target=owner.stop)
        stopping.start()
        wait(owner, lambda status: status.state == "stopping")
        release.set()
        stopping.join(5)
        assert not stopping.is_alive()
        assert owner.status().committed_tick == 0
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert store.session.deployments[0].memory_json == "null"


def test_external_writer_makes_production_owner_stale(tmp_path: Path) -> None:
    initialize(tmp_path)
    with running(tmp_path) as owner:
        with Store.open(tmp_path / "world.sqlite3", make_registry()) as outsider:
            outsider.advance()
        with pytest.raises(OperationError):
            owner.submit("step").result(5)
        assert owner.status().error_code == "stale_owner"
        assert owner.status().committed_tick == 1
    assert counts(tmp_path)[:2] == (1, 1)


def test_trusted_transition_failure_preserves_durable_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)

    def fail(*args: Any, **kwargs: Any) -> Turn:
        raise RuntimeError("trusted transition failed")

    monkeypatch.setattr(store_module, "advance", fail)
    with running(tmp_path) as owner:
        with pytest.raises(OperationError):
            owner.submit("step").result(5)
        assert owner.status().error_code == "transition_failure"
        assert owner.status().committed_tick == 0


def test_settings_failure_after_tick_commit_pauses_on_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)
    save = SettingsStore.save
    calls = 0

    def failed_clear(self: SettingsStore, value: Any) -> None:
        nonlocal calls
        calls += 1
        if calls >= 2:
            raise sqlite3.OperationalError("cannot clear interrupted marker")
        save(self, value)

    monkeypatch.setattr(SettingsStore, "save", failed_clear)
    with running(tmp_path) as owner:
        with pytest.raises(OperationError):
            owner.submit("step").result(5)
        assert owner.status().state == "failed"
    monkeypatch.setattr(SettingsStore, "save", save)
    assert counts(tmp_path)[:2] == (1, 1)
    with running(tmp_path) as owner:
        assert owner.status().state == "paused"
        assert owner.status().committed_tick == 1
        assert owner.submit("step").result(5).committed_tick == 2


def test_connection_open_tick_and_close_stay_on_owner_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)
    threads: list[int] = []
    original_open, original_advance, original_close = Store.open, Store.advance, Store.close

    def opening(path: Path, registry: Any) -> Store:
        threads.append(threading.get_ident())
        return original_open(path, registry)

    def advancing(self: Store, *args: Any, **kwargs: Any) -> Turn:
        threads.append(threading.get_ident())
        return original_advance(self, *args, **kwargs)

    def closing(self: Store) -> None:
        threads.append(threading.get_ident())
        original_close(self)

    monkeypatch.setattr(Store, "open", opening)
    monkeypatch.setattr(Store, "advance", advancing)
    monkeypatch.setattr(Store, "close", closing)
    with running(tmp_path) as owner:
        owner.submit("step").result(5)
    assert len(threads) == 3
    assert len(set(threads)) == 1 and threads[0] != threading.get_ident()


def test_cancellation_at_pending_rejection_boundary_cannot_interrupt_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)
    entered, release = threading.Event(), threading.Event()
    errors: list[BaseException] = []
    advance = Store.advance

    def blocked(self: Store, *args: Any, **kwargs: Any) -> Turn:
        entered.set()
        assert release.wait(5)
        return advance(self, *args, **kwargs)

    monkeypatch.setattr(Store, "advance", blocked)
    with running(tmp_path) as owner:
        first = owner.submit("step")
        assert entered.wait(5)
        pending = owner.submit("step")
        claim = pending.set_running_or_notify_cancel

        def cancel_after_check() -> bool:
            # Model cancellation immediately after a non-atomic done check.
            pending.cancel()
            return False

        def cancel_before_claim() -> bool:
            pending.cancel()
            return claim()

        monkeypatch.setattr(pending, "done", cancel_after_check)
        monkeypatch.setattr(pending, "set_running_or_notify_cancel", cancel_before_claim)

        def shutdown() -> None:
            try:
                owner.stop()
            except BaseException as error:
                errors.append(error)

        stopping = threading.Thread(target=shutdown)
        stopping.start()
        wait(owner, lambda status: status.state == "stopping")
        release.set()
        stopping.join(5)
        assert not stopping.is_alive() and not errors
        assert first.result(5).committed_tick == 1
        with pytest.raises(CancelledError):
            pending.result(5)
        assert owner.status().state == "stopped"


def test_trusted_system_exit_fails_world_and_completes_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)

    def fail(*args: Any, **kwargs: Any) -> Turn:
        raise SystemExit("trusted code exited")

    monkeypatch.setattr(store_module, "advance", fail)
    with running(tmp_path) as owner:
        with pytest.raises(OperationError, match="world_failed"):
            owner.submit("step").result(5)
        assert owner.status().state == "failed" and not owner.status().ready
        assert owner.status().committed_tick == 0


def test_world_lifecycle_logs_transitions_and_failure_codes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO", logger="axium_server.coordinator")
    script = initialize(tmp_path)
    with running(tmp_path, Clock()) as owner:
        for command in ("resume", "resume", "pause", "pause"):
            owner.submit(command).result(5)
        script.unlink()
        with pytest.raises(OperationError, match="world_failed"):
            owner.submit("resume").result(5)
    assert caplog.messages[:4] == [
        "Opening world",
        "World ready state=paused tick=0",
        "World resumed tick=0",
        "World paused tick=0",
    ]
    assert "World operation failed error_code=software_unavailable" in caplog.messages
    assert caplog.messages[-1] == "World stopped"
    caplog.clear()
    with running(tmp_path / "missing") as owner:
        assert owner.status().state == "failed"
    assert "World initialization failed error_code=initialization_required" in caplog.messages
