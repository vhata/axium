"""Transactional storage and retained-history contracts."""

import json
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from random import Random
from typing import Any

import pytest

from axium_engine import Simulation, Transition, WorldState
from axium_persistence import (
    PersistenceError,
    RecoveryRequired,
    Session,
    SoftwareUnavailable,
    StaleSession,
    Store,
    advance,
)
from axium_persistence import store as store_module
from axium_persistence.codec import JSON, canonical, decode_events, digest, hash_session, obj, parse
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.illustrative import make_registry as illustrative_registry
from axium_rules.radio import RADIO, Radio, make_registry
from axium_rules.spatial import POSITION, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software


def make_session(tmp_path: Path) -> tuple[Session, Registry]:
    script = tmp_path / "inhabitant.py"
    script.write_text("""import json, sys
request = json.load(sys.stdin)
count = (request["memory"] or {}).get("count", 0) + 1
print(json.dumps({
    "protocol_version": 5,
    "actions": [{"action": "transmit", "arguments": {
        "recipient": 3 - request["entity_id"], "payload": {"count": count}}}],
    "memory": {"count": count}, "diagnostics": ["tick completed"]}))
""")
    software = Software("inhabitant", "1", (sys.executable, "-I", "-S", str(script)))
    world = RulesWorld(terrain=GridTerrain(3, (True,) * 9))
    for position in (Position(0, 0), Position(1, 0)):
        world, _ = world.create_entity((POSITION.make(position), RADIO.make(Radio(2))))
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    return Session(
        simulation.snapshot(), (Deployment(1, software), Deployment(2, software))
    ), registry


def test_checkpoints_and_replay_preserve_complete_session(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry, checkpoint_interval=2) as store:
        for _ in range(4):
            store.advance()
        expected = store.session
        assert store.replay() == expected.snapshot
    with Store.open(path, registry) as store:
        assert store.session == expected
        store.advance()
        assert store.session.snapshot.world.tick == 5


@pytest.mark.parametrize("stage", ["before_commit", "after_commit"])
def test_commit_publication_failure_contract(tmp_path: Path, stage: str) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"

    def fail(where: str) -> None:
        if where == stage:
            raise RuntimeError(where)

    with Store.create(path, session, registry) as store:
        with pytest.raises(RuntimeError, match=stage):
            store.advance(fault=fail)
        assert store.session == session
        if stage == "after_commit":
            with pytest.raises(RecoveryRequired):
                store.advance()
    with Store.open(path, registry) as store:
        assert store.session.snapshot.world.tick == (1 if stage == "after_commit" else 0)


def test_create_never_replaces_existing_database(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    path.write_text("existing data")
    with pytest.raises(FileExistsError):
        Store.create(path, session, registry)
    assert path.read_text() == "existing data"


def test_missing_database_is_not_created(tmp_path: Path) -> None:
    _, registry = make_session(tmp_path)
    path = tmp_path / "missing.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        Store.open(path, registry)
    assert not path.exists()


def test_actual_sql_write_failure_rolls_back_journal_checkpoint_and_memory(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        with sqlite3.connect(path) as database:
            database.execute(
                "CREATE TRIGGER fail_checkpoint BEFORE INSERT ON checkpoints "
                "BEGIN SELECT RAISE(ABORT,'disk-write-injection'); END"
            )
        with pytest.raises(sqlite3.IntegrityError, match="disk-write-injection"):
            store.advance(checkpoint=True)
        assert store.session == session
        with sqlite3.connect(path) as database:
            assert database.execute("SELECT COUNT(*) FROM journal").fetchone() == (0,)
            assert database.execute("SELECT head_tick FROM metadata").fetchone() == (0,)
            database.execute("DROP TRIGGER fail_checkpoint")
        turn = store.advance(checkpoint=True)
        assert turn.session.snapshot.world.tick == 1
        assert len(turn.session.snapshot.world.data.pending_messages) == 2
        assert [deployment.memory_json for deployment in turn.session.deployments] == [
            '{"count":1}'
        ] * 2
    with Store.open(path, registry) as recovered:
        assert recovered.session == turn.session


def test_base_exception_before_commit_rolls_back_and_retry_is_equivalent(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    expected = advance(session, registry)

    def interrupted(stage: str) -> None:
        if stage == "before_commit":
            raise KeyboardInterrupt

    with Store.create(path, session, registry) as store:
        with pytest.raises(KeyboardInterrupt):
            store.advance(fault=interrupted)
        assert store.session == session
        assert store.advance() == expected


def test_stale_owner_fails_before_invoking_controllers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as owner, Store.open(path, registry) as stale:
        owner.advance()

        def forbidden(*args: object, **kwargs: object) -> None:
            raise AssertionError("stale owner invoked controllers")

        monkeypatch.setattr(store_module, "advance", forbidden)
        with pytest.raises(StaleSession):
            stale.advance()
        assert stale.session == session
        assert owner.replay() == owner.session.snapshot


@pytest.mark.parametrize(
    ("sql", "error"),
    [
        ("DELETE FROM checkpoints WHERE tick=0", "missing initial checkpoint"),
        ("DELETE FROM checkpoints WHERE tick=2", "missing committed checkpoint"),
        ("DELETE FROM journal WHERE tick=1", "journal revisions are not contiguous"),
        ("DELETE FROM journal WHERE tick=2", "retained journal is incomplete"),
        ("UPDATE journal SET tick=9 WHERE tick=2", "journal hash chain mismatch"),
        ("UPDATE metadata SET head_tick=1", "retained journal is incomplete"),
        ("UPDATE metadata SET head_hash='wrong'", "retained journal is incomplete"),
        ("UPDATE checkpoints SET hash='wrong' WHERE tick=2", "checkpoint differs"),
        ("UPDATE journal SET hash='wrong' WHERE tick=2", "journal hash chain mismatch"),
        ("UPDATE journal SET payload='{' WHERE tick=2", "invalid or noncanonical durable JSON"),
        (
            "INSERT INTO checkpoints SELECT 99,tick,payload,hash FROM checkpoints WHERE tick=0",
            "retained journal is incomplete",
        ),
        ("PRAGMA user_version=99", "unsupported SQLite schema version"),
    ],
)
def test_corrupt_or_missing_retained_records_fail_recovery(
    tmp_path: Path, sql: str, error: str
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry, checkpoint_interval=2) as store:
        store.advance()
        store.advance()
    with sqlite3.connect(path) as database:
        database.execute(sql)
    with pytest.raises(PersistenceError, match=error):
        Store.open(path, registry)


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("checkpoint_interval", 6, "initial checkpoint hash mismatch"),
        ("version", True, "expected integer"),
        ("schema_version", 99, "unsupported schema, protocol or ruleset version"),
        ("protocol_version", 99, "unsupported schema, protocol or ruleset version"),
        ("implementation", {}, "implementation identity changed"),
    ],
)
def test_metadata_changes_are_not_silently_accepted(
    tmp_path: Path, field: str, value: JSON, error: str
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    Store.create(path, session, registry).close()
    with sqlite3.connect(path) as database:
        config = obj(
            parse(database.execute("SELECT config FROM metadata").fetchone()[0]),
            "version schema_version ruleset_version protocol_version "
            "implementation origin_tick origin_revision migration checkpoint_interval",
        )
        config[field] = value
        database.execute("UPDATE metadata SET config=?", (canonical(config),))
    with pytest.raises(PersistenceError, match=error):
        Store.open(path, registry)


@pytest.mark.parametrize("reopen", [False, True])
def test_software_identity_stays_pinned_after_removal(tmp_path: Path, reopen: bool) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    store = Store.create(path, session, registry)
    try:
        store.advance(deployments=())
        if reopen:
            store.close()
            store = Store.open(path, registry)
        script = Path(session.deployments[0].software.command[3])
        script.write_text(script.read_text() + "\n# modified software\n")
        with pytest.raises(SoftwareUnavailable):
            store.advance(deployments=session.deployments)
        assert store.session.deployments == ()
        assert store.session.snapshot.world.tick == 1
        new_software = replace(session.deployments[0].software, version="2")
        replacements = tuple(
            replace(deployment, software=new_software) for deployment in session.deployments
        )
        store.advance(deployments=replacements)
        expected = store.session
    finally:
        store.close()
    with Store.open(path, registry) as store:
        assert store.session == expected


def test_same_label_modified_registry_is_rejected(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    wrong = replace(registry, validate_world=lambda world: None)
    with pytest.raises(PersistenceError, match="exact supported built-in"):
        Store.create(tmp_path / "session.sqlite", session, wrong)
    assert not (tmp_path / "session.sqlite").exists()


def test_memory_isolation_pending_inboxes_and_invocation_records(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    session = replace(
        session,
        deployments=(
            replace(session.deployments[0], memory_json='{"count":2}'),
            replace(session.deployments[1], memory_json='{"count":10}'),
        ),
    )
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry, checkpoint_interval=1) as store:
        store.advance()
    with Store.open(path, registry) as store:
        assert [item.memory_json for item in store.session.deployments] == [
            '{"count":3}',
            '{"count":11}',
        ]
        assert len(store.session.snapshot.world.data.pending_messages) == 2
        store.advance()
        messages = store.session.snapshot.world.data.received_messages
        assert [(item.sender, item.recipient, item.payload_json) for item in messages] == [
            (1, 2, '{"count":3}'),
            (2, 1, '{"count":11}'),
        ]
        assert len({(item.sender, item.sent_tick) for item in messages}) == 2
        expected = store.session
    with sqlite3.connect(path) as database:
        payload = json.loads(
            database.execute("SELECT payload FROM journal WHERE tick=1").fetchone()[0]
        )
        assert all(item["succeeded"] for item in payload["invocations"])
        assert payload["invocations"][0]["diagnostics"] == [
            {"code": "controller_message", "message": "tick completed"}
        ]
        assert "world" not in payload["inputs"]
    with Store.open(path, registry) as store:
        assert store.session == expected
        store.advance()
        assert all(
            message.sent_tick == 1
            for message in store.session.snapshot.world.data.received_messages
        )


def test_failed_invocations_commit_diagnostics_and_preserve_memory(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    Path(session.deployments[0].software.command[3]).write_text("raise SystemExit(3)\n")
    session = replace(
        session,
        deployments=(
            replace(session.deployments[0], memory_json='{"private":1}'),
            replace(session.deployments[1], memory_json='{"private":2}'),
        ),
    )
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        turn = store.advance()
        assert turn.session.deployments == session.deployments
        assert not turn.inputs.entries
        assert len(turn.diagnostics) == 2
    with Store.open(path, registry) as store:
        assert store.session == turn.session
        assert store.replay() == turn.session.snapshot
    with sqlite3.connect(path) as database:
        payload = json.loads(database.execute("SELECT payload FROM journal").fetchone()[0])
        assert all(item["succeeded"] is False for item in payload["invocations"])
        assert all(item["diagnostics"][0]["code"] == "crashed" for item in payload["invocations"])


def test_nonzero_initial_checkpoint_preserves_rng_continuation(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    session = advance(session, registry).session
    rng = Random(session.snapshot.seed)
    rng.gauss(0, 1)
    rng.getrandbits(32)
    session = replace(session, snapshot=replace(session.snapshot, random_state=rng.getstate()))
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry, checkpoint_interval=2) as store:
        store.advance()
        expected = store.session
    with Store.open(path, registry) as store:
        assert store.session == expected
        continued = Random()
        continued.setstate(store.session.snapshot.random_state)
        assert (continued.gauss(0, 1), continued.random()) == (rng.gauss(0, 1), rng.random())


@pytest.mark.parametrize("committed", [False, True])
def test_ambiguous_commit_error_requires_recovery(tmp_path: Path, committed: bool) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"

    class CommitFailure(sqlite3.Connection):
        def commit(self) -> None:
            if committed:
                super().commit()
            raise sqlite3.OperationalError("injected commit acknowledgement failure")

    with Store.create(path, session, registry) as store:
        store._connection.close()
        store._connection = sqlite3.connect(path, factory=CommitFailure, isolation_level=None)
        with pytest.raises(sqlite3.OperationalError, match="acknowledgement failure"):
            store.advance()
        assert store.session == session
        with pytest.raises(RecoveryRequired):
            store.advance()
    with Store.open(path, registry) as store:
        assert store.session.snapshot.world.tick == int(committed)
        store.advance()
        assert store.session.snapshot.world.tick == int(committed) + 1
        assert all(
            deployment.memory_json == canonical({"count": int(committed) + 1})
            for deployment in store.session.deployments
        )


def test_unexpected_rule_failure_discards_world_rng_memory_and_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session, registry = make_session(tmp_path)
    expected = advance(session, registry)
    path = tmp_path / "session.sqlite"
    original = type(registry).transition

    def broken_transition(
        self: Registry, world: WorldState[RulesWorld], inputs: tuple[PreparedTick, ...], rng: Random
    ) -> Transition[RulesWorld]:
        original(self, world, inputs, rng)
        rng.random()
        raise RuntimeError("unexpected trusted failure")

    with Store.create(path, session, registry) as store:
        monkeypatch.setattr(type(registry), "transition", broken_transition)
        with pytest.raises(RuntimeError, match="unexpected trusted failure"):
            store.advance()
        assert store.session == session
        with sqlite3.connect(path) as database:
            assert database.execute("SELECT COUNT(*) FROM journal").fetchone() == (0,)
        monkeypatch.undo()
        assert store.advance() == expected


def test_unsupported_controller_ruleset_fails_before_database_creation(tmp_path: Path) -> None:
    registry = illustrative_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        RulesWorld(), seed=1, ruleset_version=registry.version, transition=registry.transition
    )
    with pytest.raises(PersistenceError, match="exact supported built-in"):
        Store.create(tmp_path / "session.sqlite", Session(simulation.snapshot(), ()), registry)
    assert not (tmp_path / "session.sqlite").exists()


def test_rehashed_checkpoint_with_boolean_version_is_rejected(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        store.advance(checkpoint=True)
    with sqlite3.connect(path) as database:
        payload = json.loads(
            database.execute("SELECT payload FROM checkpoints WHERE tick=1").fetchone()[0]
        )
        payload["version"] = True  # Python equality would mistake this for version 1.
        database.execute(
            "UPDATE checkpoints SET payload=?,hash=? WHERE tick=1",
            (canonical(payload), digest(payload)),
        )
    with pytest.raises(PersistenceError, match="checkpoint differs"):
        Store.open(path, registry)


@contextmanager
def edit_tick(path: Path) -> Iterator[dict[str, Any]]:
    """Rehash a single-tick journal so recovery reaches the semantic checks."""
    with sqlite3.connect(path) as database:
        record = json.loads(
            database.execute("SELECT payload FROM journal WHERE revision=1").fetchone()[0]
        )
        yield record
        checksum = digest(record)
        database.execute(
            "UPDATE journal SET tick=?,payload=?,hash=? WHERE revision=1",
            (record["tick"], canonical(record), checksum),
        )
        database.execute("UPDATE metadata SET head_tick=?,head_hash=?", (record["tick"], checksum))


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("tick", 2, "journal ticks are not contiguous"),
        ("checkpoint", False, "required checkpoint cadence violated"),
        ("checkpoint", 1, "required checkpoint cadence violated"),
        ("snapshot_hash", "wrong", "authoritative replay differs"),
        ("invocations", [], "invocation roster differs"),
        ("session_hash", "wrong", "controller continuation hash mismatch"),
        ("artifacts", [], "deployment has no pinned artifact"),
    ],
)
def test_rehashed_tick_must_continue_verified_history(
    tmp_path: Path, field: str, value: JSON, error: str
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry, checkpoint_interval=1) as store:
        store.advance()
    with edit_tick(path) as record:
        record[field] = value
    with pytest.raises(PersistenceError, match=error):
        Store.open(path, registry)


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        (("entity_id",), 2, "invalid invocation identity or success flag"),
        (("succeeded",), 1, "invalid invocation identity or success flag"),
        (("replacement",), [], "invocation cannot change deployment identity"),
        (("replacement", 0, "entity_id"), 2, "invocation cannot change deployment identity"),
        (
            ("replacement", 0, "software", "version"),
            "2",
            "invocation cannot change deployment identity",
        ),
        (("actions",), [{}], "invalid invocation response record"),
        (("diagnostics", 0, "code"), "", "empty diagnostic code"),
        (("actions",), [], "accepted inputs differ from recorded controller proposals"),
        (("replacement", 0, "memory_json"), "null", "controller continuation differs"),
    ],
)
def test_rehashed_invocation_must_explain_inputs_and_continuation(
    tmp_path: Path, field: tuple[str | int, ...], value: JSON, error: str
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        store.advance()
    with edit_tick(path) as record:
        target = record["invocations"][0]
        for key in field[:-1]:
            target = target[key]
        target[field[-1]] = value
    with pytest.raises(PersistenceError, match=error):
        Store.open(path, registry)


@pytest.mark.parametrize("violation", ["memory", "actions"])
def test_rehashed_failed_invocation_cannot_have_effects(tmp_path: Path, violation: str) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        store.advance()
    with edit_tick(path) as record:
        invocation = record["invocations"][0]
        invocation["succeeded"] = False
        # Keep just one forbidden effect of the original successful call.
        if violation == "memory":
            invocation["actions"] = []
        else:
            invocation["replacement"] = [record["starting_deployments"][0]]
    with pytest.raises(
        PersistenceError, match="failed invocation changed memory or proposed actions"
    ):
        Store.open(path, registry)


def test_rehashed_tick_cannot_change_pinned_software(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        store.advance()
    with edit_tick(path) as record:
        record["artifacts"][0]["script_sha256"] = "0" * 64
    with pytest.raises(PersistenceError, match="software bytes changed"):
        Store.open(path, registry)


@pytest.mark.parametrize("replacement_actor", [True, 1.0])
def test_rehashed_events_must_equal_exact_authoritative_scalar_types(
    tmp_path: Path, replacement_actor: JSON
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        store.advance()
        committed = store.session
    with edit_tick(path) as record:
        fields = record["events"][0]["fields"]
        assert fields[1] == ["actor", 1]
        fields[1][1] = replacement_actor
        altered = replace(committed, previous_events=decode_events(record["events"], 1))
        record["session_hash"] = hash_session(altered)
    with pytest.raises(PersistenceError, match="authoritative replay differs"):
        Store.open(path, registry)


def test_verify_software_checks_active_pins_without_invocation(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry) as store:
        store.verify_software()
        assert store.session == session
        (tmp_path / "inhabitant.py").unlink()
        with pytest.raises(SoftwareUnavailable):
            store.verify_software()
        assert store.session == session
    with pytest.raises(PersistenceError, match="closed"):
        store.verify_software()
