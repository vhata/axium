"""Same-tick deployment commits, durable revisions and safe retry receipts."""

import json
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from axium_engine import Simulation
from axium_persistence import (
    OperationConflict,
    PersistenceError,
    RecoveryRequired,
    Session,
    SoftwareUnavailable,
    StaleSession,
    Store,
)
from axium_persistence import store as store_module
from axium_persistence.codec import canonical, digest, hash_session
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.radio import RADIO, Radio, make_registry
from axium_rules.spatial import POSITION, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software

REQUEST = '{"artifact_id":"counter-v2","entity_id":1,"memory_policy":"reset"}'
RESULT = '{"artifact_id":"counter-v2","entity_id":1,"status":"deployed"}'


def initial(tmp_path: Path) -> tuple[Session, Registry]:
    script = tmp_path / "counter.py"
    script.write_text("""import json, sys
request = json.load(sys.stdin)
count = (request["memory"] or {}).get("count", 0) + 1
print(json.dumps({"protocol_version": 5,
    "actions": [{"action": "transmit", "arguments": {
        "recipient": 3 - request["entity_id"], "payload": {"count": count}}}],
    "memory": {"count": count}}))
""")
    world = RulesWorld(terrain=GridTerrain(3, (True,) * 9))
    for position in (Position(0, 0), Position(1, 0)):
        world, _ = world.create_entity((POSITION.make(position), RADIO.make(Radio(2))))
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    software = Software("counter", "1", (sys.executable, "-I", "-S", str(script)))
    return Session(
        simulation.snapshot(), (Deployment(1, software), Deployment(2, software))
    ), registry


def forbidden(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("management or recovery invoked a controller")


def test_management_preserves_world_rng_events_and_messages_without_ticking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    with Store.create(path, session, registry, checkpoint_interval=1) as store:
        first = store.advance()
        before = store.session
        assert before.snapshot.world.data.pending_messages
        replacements = (
            replace(before.deployments[0], memory_json='{"count":50}'),
            before.deployments[1],
        )
        with monkeypatch.context() as patch:
            patch.setattr(store_module, "advance", forbidden)
            receipt = store.manage("deploy-1", REQUEST, replacements, RESULT)
        assert (receipt.revision, receipt.committed_tick, store.revision) == (2, 1, 2)
        assert receipt.result_json == RESULT and str(tmp_path) not in repr(receipt)
        assert store.session.snapshot == before.snapshot
        assert store.session.previous_events == before.previous_events
        assert store.session.deployments == replacements
        second = store.advance()
        assert store.revision == 3 and store.session.snapshot.world.tick == 2
        assert json.loads(store.session.deployments[0].memory_json) == {"count": 51}
        removed = store.manage("remove-1", '{"remove":true}', (), '{"removed":true}')
        assert (removed.revision, removed.committed_tick) == (4, 2)
        expected = store.session
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT revision,tick FROM checkpoints ORDER BY revision"
        ).fetchall() == [(0, 0), (1, 1), (3, 2)]
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    with Store.open(path, registry) as store:
        assert store.session == expected
        assert store.revision == 4 and store.operations == (receipt, removed)
        assert store.replay() == expected.snapshot
        assert store.committed_events() == first.result.events + second.result.events


def test_duplicate_operation_returns_original_after_ticks_removal_restart_and_missing_artifact(
    tmp_path: Path,
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    with Store.create(path, session, registry) as store:
        receipt = store.manage("deploy-1", REQUEST, session.deployments, RESULT)
        store.advance()
        store.advance()
        current = store.session
        assert store.manage("deploy-1", REQUEST, session.deployments, "{}") == receipt
        assert store.session == current and store.revision == 3
        store.manage("remove", '{"remove":true}', (), "{}")
        expected = store.session
    (tmp_path / "counter.py").unlink()
    with Store.open(path, registry) as store:
        assert store.operation("deploy-1", REQUEST) == receipt
        assert (
            store.manage(
                "deploy-1", REQUEST, (replace(session.deployments[0], entity_id=999),), "bad JSON"
            )
            == receipt
        )
        assert store.session == expected and store.revision == 4
        with pytest.raises(OperationConflict):
            store.operation("deploy-1", '{"different":true}')
        with pytest.raises(OperationConflict):
            store.manage("deploy-1", '{"different":true}', (), "{}")
        assert store.revision == 4


def test_stale_owners_detect_same_tick_management_before_execution_or_duplicate_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    with Store.create(path, session, registry) as owner, Store.open(path, registry) as stale:
        receipt = owner.manage("deploy-1", REQUEST, session.deployments, RESULT)
        assert owner.session.snapshot.world.tick == stale.session.snapshot.world.tick == 0
        monkeypatch.setattr(store_module, "advance", forbidden)
        with pytest.raises(StaleSession):
            stale.advance()
        with pytest.raises(StaleSession):
            stale.manage("deploy-1", REQUEST, session.deployments, RESULT)
        with pytest.raises(StaleSession):
            stale.operation("deploy-1", REQUEST)
        with pytest.raises(StaleSession):
            _ = stale.operations
        with pytest.raises(StaleSession):
            stale.committed_events()
        assert stale.revision == 0 and owner.operation("deploy-1", REQUEST) == receipt


@pytest.mark.parametrize("stage", ["before_commit", "after_commit"])
def test_management_faults_publish_only_committed_revision_and_receipt(
    tmp_path: Path, stage: str
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    replacements = (replace(session.deployments[0], memory_json='{"count":99}'),)

    def fail(where: str) -> None:
        if where == stage:
            raise RuntimeError(stage)

    with Store.create(path, session, registry) as store:
        with pytest.raises(RuntimeError, match=stage):
            store.manage("deploy-1", REQUEST, replacements, RESULT, fault=fail)
        assert store.session == session and store.revision == 0
        if stage == "after_commit":
            with pytest.raises(RecoveryRequired):
                store.operation("deploy-1", REQUEST)
            with pytest.raises(RecoveryRequired):
                store.advance()
    with Store.open(path, registry) as store:
        assert store.session.snapshot == session.snapshot
        assert store.revision == int(stage == "after_commit")
        if stage == "before_commit":
            assert store.operation("deploy-1", REQUEST) is None
        else:
            assert store.session.deployments == replacements
        receipt = store.manage("deploy-1", REQUEST, replacements, RESULT)
        assert (receipt.revision, receipt.committed_tick) == (1, 0)
        assert len(store.operations) == 1 and store.revision == 1


@pytest.mark.parametrize("committed", [False, True])
def test_ambiguous_management_commit_recovers_before_safe_retry(
    tmp_path: Path, committed: bool
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"

    class CommitFailure(sqlite3.Connection):
        def commit(self) -> None:
            if committed:
                super().commit()
            raise sqlite3.OperationalError("commit acknowledgement lost")

    with Store.create(path, session, registry) as store:
        store._connection.close()
        store._connection = sqlite3.connect(path, factory=CommitFailure, isolation_level=None)
        with pytest.raises(sqlite3.OperationalError, match="acknowledgement lost"):
            store.manage("deploy-1", REQUEST, (), RESULT)
        with pytest.raises(RecoveryRequired):
            store.manage("deploy-1", REQUEST, (), RESULT)
    with Store.open(path, registry) as store:
        assert store.revision == int(committed)
        receipt = store.manage("deploy-1", REQUEST, (), RESULT)
        assert receipt.revision == 1 and store.revision == 1
        assert store.session.snapshot.world.tick == 0


@pytest.mark.parametrize("reopen", [False, True])
def test_management_preserves_historical_artifact_pins_after_removal(
    tmp_path: Path, reopen: bool
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    store = Store.create(path, session, registry)
    try:
        store.manage("remove", "{}", (), "{}")
        if reopen:
            store.close()
            store = Store.open(path, registry)
        script = tmp_path / "counter.py"
        script.write_text(script.read_text() + "\n# changed\n")
        with pytest.raises(SoftwareUnavailable):
            store.manage("restore", REQUEST, session.deployments, RESULT)
        assert store.revision == 1 and store.operation("restore", REQUEST) is None
    finally:
        store.close()


@pytest.mark.parametrize("identity", ["", "x" * 129, "../world", "contains space", "é"])
def test_operation_identifiers_are_bounded_ascii(tmp_path: Path, identity: str) -> None:
    session, registry = initial(tmp_path)
    with Store.create(tmp_path / "world.sqlite3", session, registry) as store:
        with pytest.raises(PersistenceError):
            store.manage(identity, REQUEST, (), RESULT)
        assert store.revision == 0 and store.session == session


@pytest.mark.parametrize("payload", ['{"x":1,"x":2}', '{"x": NaN}', '{ "x":1}', "not JSON"])
def test_management_requests_must_be_canonical_and_unambiguous(
    tmp_path: Path, payload: str
) -> None:
    session, registry = initial(tmp_path)
    with Store.create(tmp_path / "world.sqlite3", session, registry) as store:
        with pytest.raises(PersistenceError):
            store.manage("deploy", payload, (), RESULT)
        assert store.revision == 0 and not store.operations


def test_invalid_roster_leaves_no_operation_receipt(tmp_path: Path) -> None:
    session, registry = initial(tmp_path)
    with Store.create(tmp_path / "world.sqlite3", session, registry) as store:
        with pytest.raises(PersistenceError):
            store.manage(
                "deploy", REQUEST, (replace(session.deployments[0], entity_id=99),), RESULT
            )
        assert store.operation("deploy", REQUEST) is None
        assert store.revision == 0 and store.session == session


@pytest.mark.parametrize(
    ("sql", "error"),
    [
        ("DELETE FROM journal WHERE revision=1", "journal revisions are not contiguous"),
        ("UPDATE journal SET revision=4 WHERE revision=2", "journal revisions are not contiguous"),
        ("UPDATE journal SET tick=1 WHERE revision=1", "journal hash chain mismatch"),
        ("UPDATE metadata SET head_revision=0", "retained journal is incomplete"),
        ("UPDATE checkpoints SET revision=4 WHERE revision=0", "missing initial checkpoint"),
    ],
)
def test_revision_corruption_is_rejected_without_repair(
    tmp_path: Path, sql: str, error: str
) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    with Store.create(path, session, registry) as store:
        store.manage("one", "{}", session.deployments, "{}")
        store.manage("two", "{}", session.deployments, "{}")
    with sqlite3.connect(path) as connection:
        connection.execute(sql)
    before = path.read_bytes()
    with pytest.raises(PersistenceError, match=error):
        Store.open(path, registry)
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    ("field", "error"),
    [
        ("tick", "management commit changed logical time or starting session"),
        ("prior_session_hash", "management commit changed logical time or starting session"),
        ("session_hash", "controller continuation hash mismatch"),
        ("request_hash", "operation request hash mismatch"),
        ("duplicate_id", "operation ID committed more than once"),
        ("extra_artifact", "deployment roster differs from artifact roster"),
    ],
)
def test_rehashed_management_semantics_are_verified(tmp_path: Path, field: str, error: str) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    with Store.create(path, session, registry) as store:
        store.manage("one", "{}", session.deployments, "{}")
        store.manage("two", "{}", (), "{}")
    with sqlite3.connect(path) as connection:
        record = json.loads(
            connection.execute("SELECT payload FROM journal WHERE revision=2").fetchone()[0]
        )
        if field == "tick":
            record["tick"] = 1
        elif field == "extra_artifact":
            # The second revision removed every deployment.
            previous = connection.execute(
                "SELECT payload FROM journal WHERE revision=1"
            ).fetchone()[0]
            record["artifacts"] = json.loads(previous)["artifacts"]
        elif field in ("prior_session_hash", "session_hash"):
            record[field] = "wrong"
        elif field == "request_hash":
            record["operation"]["request_hash"] = "wrong"
        else:
            record["operation"]["id"] = "one"
        checksum = digest(record)
        connection.execute(
            "UPDATE journal SET tick=?,payload=?,hash=? WHERE revision=2",
            (record["tick"], canonical(record), checksum),
        )
        connection.execute(
            "UPDATE metadata SET head_tick=?,head_hash=?", (record["tick"], checksum)
        )
    with pytest.raises(PersistenceError, match=error):
        Store.open(path, registry)


def test_sql_failure_cannot_leave_roster_without_receipt(tmp_path: Path) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    with Store.create(path, session, registry) as store:
        with sqlite3.connect(path) as connection:
            connection.execute(
                "CREATE TRIGGER fail_head BEFORE UPDATE ON metadata "
                "BEGIN SELECT RAISE(ABORT, 'failed write'); END"
            )
        with pytest.raises(sqlite3.IntegrityError):
            store.manage("deploy", REQUEST, (), RESULT)
        assert hash_session(store.session) == hash_session(session) and not store.operations
        assert store.revision == 0
        with sqlite3.connect(path) as connection:
            assert connection.execute("SELECT count(*) FROM journal").fetchone() == (0,)


def test_legacy_schema_is_rejected_without_migration(tmp_path: Path) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    Store.create(path, session, registry).close()
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA user_version=1")
    before = path.read_bytes()
    with pytest.raises(PersistenceError, match="schema version"):
        Store.open(path, registry)
    assert path.read_bytes() == before


@pytest.mark.parametrize("stage", ["before_commit", "after_commit"])
def test_fresh_process_exit_keeps_one_management_revision(tmp_path: Path, stage: str) -> None:
    session, registry = initial(tmp_path)
    path = tmp_path / "world.sqlite3"
    Store.create(path, session, registry).close()
    child = """import os, sys
from dataclasses import replace
from axium_persistence import Store
from axium_rules.radio import make_registry
path, stage = sys.argv[1:]
def fault(where):
    if where == stage:
        os._exit(23)
with Store.open(path, make_registry()) as store:
    replacement = (replace(store.session.deployments[0], memory_json='{"count":77}'),)
    store.manage("process-crash", '{"deploy":1}', replacement, '{"status":"deployed"}', fault=fault)
"""
    result = subprocess.run([sys.executable, "-c", child, str(path), stage], check=False)
    assert result.returncode == 23
    with Store.open(path, registry) as store:
        assert store.session.snapshot == session.snapshot
        assert store.revision == int(stage == "after_commit")
        if stage == "after_commit":
            assert store.session.deployments[0].memory_json == '{"count":77}'
            assert store.operation("process-crash", '{"deploy":1}') is not None
        else:
            assert store.session.deployments == session.deployments
            assert store.operation("process-crash", '{"deploy":1}') is None
        receipt = store.manage(
            "process-crash",
            '{"deploy":1}',
            (replace(session.deployments[0], memory_json='{"count":77}'),),
            '{"status":"deployed"}',
        )
        assert receipt.revision == 1 and receipt.committed_tick == 0
        assert store.revision == 1 and len(store.operations) == 1
