"""Migration boundaries preserve authority without replaying source actions.

These unit fixtures exercise the trusted Store handoff seam. Process-level
source-version approval and full civilization conversion belong to the server.
"""

import json
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from random import Random
from typing import Any

import pytest

from axium_engine import Simulation
from axium_persistence import (
    OperationConflict,
    PersistenceError,
    SoftwareUnavailable,
    Store,
    advance,
)
from axium_persistence.codec import JSON, canonical, digest, hash_session, hash_snapshot
from axium_persistence.identity import implementation_identity, pin, pins_value, software_key
from axium_persistence.session import Session
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.radio import RADIO, Radio, make_registry
from axium_rules.spatial import POSITION, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software


def make_session(tmp_path: Path) -> tuple[Session, Registry]:
    script = tmp_path / "inhabitant.py"
    script.write_text("""import json, sys
request = json.load(sys.stdin)
count = (request["memory"] or {}).get("count", 0) + 1
print(json.dumps({"protocol_version": 5,
    "actions": [{"action": "transmit", "arguments": {
        "recipient": 3 - request["entity_id"], "payload": {"count": count}}}],
    "memory": {"count": count}}))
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


def boundary(session: Session, revision: int = 7) -> dict[str, Any]:
    return {
        "version": 1,
        "migration": "schema2-to-epoch1",
        "source": {
            "origin_hash": "1" * 64,
            "head_hash": "2" * 64,
            "implementation": implementation_identity(),
            "server_implementation": "3" * 64,
            "revision": revision,
            "tick": session.snapshot.world.tick,
            "session_hash": hash_session(session),
            "snapshot_hash": hash_snapshot(session.snapshot),
            "archive_sha256": "4" * 64,
            "handoff_hash": "5" * 64,
        },
    }


def operation(identity: str = "old-install", revision: int = 2, tick: int = 0) -> dict[str, Any]:
    return {
        "revision": revision,
        "tick": tick,
        "operation": {
            "id": identity,
            "request": {"install": 1},
            "request_hash": digest({"install": 1}),
            "result": {"installed": True},
        },
    }


def pins(session: Session) -> JSON:
    return pins_value(
        {software_key(item.software): pin(item.software) for item in session.deployments}
    )


def migrated(path: Path, session: Session, registry: Registry, **changes: Any) -> Store:
    arguments: dict[str, Any] = {
        "provenance": boundary(session),
        "historical_pins": pins(session),
        "operations": [operation()],
        "checkpoint_interval": 2,
    }
    arguments.update(changes)
    return Store.create_migrated(path, session, registry, **arguments)


def forbid(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("migration recovery invoked controller software")


def test_boundary_preserves_complete_state_receipts_and_segment_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session, registry = make_session(tmp_path)
    session = replace(
        session,
        deployments=(
            replace(session.deployments[0], memory_json='{"count":3}'),
            replace(session.deployments[1], memory_json='{"count":20}'),
        ),
    )
    session = advance(session, registry).session
    session = advance(session, registry).session
    assert session.snapshot.world.data.pending_messages
    assert session.snapshot.world.data.received_messages
    rng = Random(91)
    rng.gauss(0, 1)
    rng.random()
    session = replace(session, snapshot=replace(session.snapshot, random_state=rng.getstate()))
    expected = advance(session, registry)
    path = tmp_path / "target.sqlite3"
    provenance = boundary(session)
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "Popen", forbid)
        with migrated(path, session, registry, provenance=provenance) as store:
            assert store.session == session
            assert store.revision == 8 and store.session.snapshot.world.tick == 2
            assert store.provenance == provenance
            assert store.committed_events() == ()
            assert store.replay() == session.snapshot
            receipt = store.operation("old-install", '{"install":1}')
            assert receipt is not None and receipt.revision == 2 and receipt.committed_tick == 0
            assert store.manage("old-install", '{"install":1}', (), "invalid") == receipt
            with pytest.raises(OperationConflict):
                store.operation("old-install", '{"install":2}')
            assert store.revision == 8
            provenance["source"]["revision"] = 999
            returned = store.provenance
            assert isinstance(returned, dict) and isinstance(returned["source"], dict)
            returned["source"]["tick"] = 999
            assert store.provenance == boundary(session)
        with Store.open(path, registry) as recovered:
            assert recovered.session == session and recovered.revision == 8
            continued = Random()
            continued.setstate(recovered.session.snapshot.random_state)
            assert (continued.gauss(0, 1), continued.random()) == (rng.gauss(0, 1), rng.random())
    with Store.open(path, registry) as recovered:
        turn = recovered.advance()
        assert turn == expected and recovered.revision == 9
        assert recovered.committed_events() == turn.result.events
        recovered.manage("new-install", "{}", recovered.session.deployments, "{}")
        recovered.advance()
        assert recovered.revision == 11
    with sqlite3.connect(path) as database:
        assert database.execute(
            "SELECT revision,tick FROM checkpoints ORDER BY revision"
        ).fetchall() == [(8, 2), (11, 4)]
    with Store.open(path, registry) as recovered:
        assert [receipt.revision for receipt in recovered.operations] == [2, 10]
        assert recovered.replay() == recovered.session.snapshot


def test_relocated_active_software_retains_old_artifact_bindings(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    historical = pins(session)
    destination_script = tmp_path / "relocated.py"
    original = Path(session.deployments[0].software.command[3])
    destination_script.write_bytes(original.read_bytes())
    relocated = replace(
        session,
        deployments=tuple(
            replace(
                item,
                software=replace(
                    item.software, command=(sys.executable, "-I", "-S", str(destination_script))
                ),
            )
            for item in session.deployments
        ),
    )
    path = tmp_path / "target.sqlite3"
    with migrated(
        path, relocated, registry, historical_pins=historical, provenance=boundary(session)
    ) as store:
        assert [item.memory_json for item in store.session.deployments] == [
            item.memory_json for item in session.deployments
        ]
    original.write_text(original.read_text() + "\n# changed historical bytes\n")
    with Store.open(path, registry) as store:
        store.verify_software()
        with pytest.raises(SoftwareUnavailable):
            store.manage("restore-old-path", "{}", session.deployments, "{}")
        assert store.revision == 8
        store.advance()


@pytest.mark.parametrize(
    "field,value",
    [
        ("revision", True),
        ("revision", -1),
        ("revision", 2**63 - 1),
        ("tick", 1),
        ("snapshot_hash", "0" * 64),
        ("archive_sha256", "invalid"),
        ("head_hash", "A" * 64),
        ("implementation", {}),
    ],
)
def test_invalid_source_boundary_rejected_before_destination_creation(
    tmp_path: Path, field: str, value: JSON
) -> None:
    session, registry = make_session(tmp_path)
    provenance = boundary(session)
    provenance["source"][field] = value
    path = tmp_path / "target.sqlite3"
    with pytest.raises(PersistenceError):
        migrated(path, session, registry, provenance=provenance)
    assert not path.exists()


@pytest.mark.parametrize("change", ["unsupported", "extra", "boolean-version", "none"])
def test_unknown_migration_contract_rejected(tmp_path: Path, change: str) -> None:
    session, registry = make_session(tmp_path)
    provenance: Any = boundary(session)
    if change == "unsupported":
        provenance["migration"] = "arbitrary-rules-change"
    elif change == "extra":
        provenance["source"]["ignored"] = True
    elif change == "boolean-version":
        provenance["version"] = True
    else:
        provenance = None
    with pytest.raises(PersistenceError):
        migrated(tmp_path / "target.sqlite3", session, registry, provenance=provenance)


@pytest.mark.parametrize(
    "change",
    [
        "duplicate-id",
        "duplicate-revision",
        "future-revision",
        "future-tick",
        "unsorted",
        "request-hash",
        "extra",
    ],
)
def test_invalid_inherited_receipts_are_rejected(tmp_path: Path, change: str) -> None:
    session, registry = make_session(tmp_path)
    records = [operation(), operation("second", revision=3)]
    if change == "duplicate-id":
        records[1]["operation"]["id"] = "old-install"
    elif change == "duplicate-revision":
        records[1]["revision"] = 2
    elif change == "future-revision":
        records[1]["revision"] = 8
    elif change == "future-tick":
        records[1]["tick"] = 1
    elif change == "unsorted":
        records.reverse()
    elif change == "request-hash":
        records[0]["operation"]["request_hash"] = "0" * 64
    else:
        records[0]["operation"]["ignored"] = 1
    with pytest.raises(PersistenceError):
        migrated(tmp_path / "target.sqlite3", session, registry, operations=records)
    assert not (tmp_path / "target.sqlite3").exists()


def test_conflicting_historical_artifact_rejected(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    historical = pins(session)
    assert isinstance(historical, list) and isinstance(historical[0], dict)
    historical[0]["script_sha256"] = "0" * 64
    with pytest.raises(PersistenceError, match="historical controller artifact"):
        migrated(tmp_path / "target.sqlite3", session, registry, historical_pins=historical)


def test_origin_continuity_and_provenance_are_hash_bound(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "target.sqlite3"
    migrated(path, session, registry).close()
    with sqlite3.connect(path) as database:
        payload = json.loads(database.execute("SELECT payload FROM checkpoints").fetchone()[0])
        payload["continuity"]["operations"] = []
        database.execute(
            "UPDATE checkpoints SET payload=?,hash=?", (canonical(payload), digest(payload))
        )
    with pytest.raises(PersistenceError, match="initial checkpoint hash"):
        Store.open(path, registry)


@pytest.mark.parametrize(
    "change", ["fresh-with-receipts", "wrong-boundary-revision", "changed-snapshot", "missing-pin"]
)
def test_rehashed_origin_still_requires_valid_migration_semantics(
    tmp_path: Path, change: str
) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "target.sqlite3"
    migrated(path, session, registry).close()
    with sqlite3.connect(path) as database:
        config = json.loads(database.execute("SELECT config FROM metadata").fetchone()[0])
        initial = json.loads(database.execute("SELECT payload FROM checkpoints").fetchone()[0])
        if change == "fresh-with-receipts":
            config["migration"] = None
            config["origin_revision"] = initial["revision"] = 0
        elif change == "wrong-boundary-revision":
            config["origin_revision"] = initial["revision"] = 9
        elif change == "changed-snapshot":
            config["migration"]["source"]["snapshot_hash"] = "0" * 64
        else:
            initial["continuity"]["artifacts"] = []
        checksum = digest(initial)
        root = digest({"version": 1, "config": config, "checkpoint_hash": checksum})
        database.execute(
            "UPDATE checkpoints SET revision=?,payload=?,hash=?",
            (initial["revision"], canonical(initial), checksum),
        )
        database.execute(
            "UPDATE metadata SET config=?,origin_hash=?,head_hash=?,head_revision=?",
            (canonical(config), root, root, initial["revision"]),
        )
    before = path.read_bytes()
    with pytest.raises(PersistenceError):
        Store.open(path, registry)
    assert path.read_bytes() == before


def test_inherited_operation_id_cannot_be_reintroduced_by_target_journal(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "target.sqlite3"
    with migrated(path, session, registry) as store:
        store.manage("new-install", "{}", (), "{}")
    with sqlite3.connect(path) as database:
        payload = json.loads(database.execute("SELECT payload FROM journal").fetchone()[0])
        payload["operation"]["id"] = "old-install"
        checksum = digest(payload)
        database.execute("UPDATE journal SET payload=?,hash=?", (canonical(payload), checksum))
        database.execute("UPDATE metadata SET head_hash=?", (checksum,))
    with pytest.raises(PersistenceError, match="more than once"):
        Store.open(path, registry)


def test_incomplete_destination_rejected_even_via_database_symlink(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    destination = tmp_path / "destination"
    destination.mkdir()
    path = destination / "world.sqlite3"
    marker = destination / ".upgrade-incomplete"
    marker.touch()
    migrated(path, session, registry).close()
    alias = tmp_path / "alias.sqlite3"
    alias.symlink_to(path)
    for candidate in (path, alias):
        with pytest.raises(PersistenceError, match="incomplete migration"):
            Store.open(candidate, registry)
    with Store.open(path, registry, _allow_incomplete=True) as store:
        assert store.session == session
    marker.unlink()
    with Store.open(path, registry) as store:
        assert store.session == session


def test_existing_destination_and_legacy_schema_rejected_without_mutation(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "target.sqlite3"
    migrated(path, session, registry).close()
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        migrated(path, session, registry)
    assert path.read_bytes() == before
    with sqlite3.connect(path) as database:
        database.execute("PRAGMA user_version=2")
    before = path.read_bytes()
    with pytest.raises(PersistenceError, match="schema version"):
        Store.open(path, registry)
    assert path.read_bytes() == before


def test_fresh_process_recovery_is_strict_and_controller_free(tmp_path: Path) -> None:
    session, registry = make_session(tmp_path)
    path = tmp_path / "target.sqlite3"
    migrated(path, session, registry).close()
    code = """import subprocess, sys
from axium_persistence import Store
from axium_rules.radio import make_registry

def forbidden(*args, **kwargs):
    raise AssertionError('controller executed')
subprocess.Popen = forbidden
with Store.open(sys.argv[1], make_registry()) as store:
    assert store.revision == 8
    assert store.operation('old-install', '{"install":1}').revision == 2
    assert store.committed_events() == ()
    assert store.replay() == store.session.snapshot
"""
    subprocess.run([sys.executable, "-c", code, str(path)], check=True, timeout=30)
    with sqlite3.connect(path) as database:
        config = json.loads(database.execute("SELECT config FROM metadata").fetchone()[0])
        config["implementation"]["python"] = "another interpreter"
        database.execute("UPDATE metadata SET config=?", (canonical(config),))
    with pytest.raises(PersistenceError, match="implementation identity changed"):
        Store.open(path, registry)
