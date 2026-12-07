"""Transactional storage and retained-history contracts."""

import sys
from pathlib import Path

import pytest

from axium_engine import Simulation
from axium_persistence import RecoveryRequired, Session, Store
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
