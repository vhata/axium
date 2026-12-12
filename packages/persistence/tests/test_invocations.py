"""Controller proposals at the nesting limits of the protocol and journal."""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

from axium_engine import Simulation
from axium_persistence import Session, Store
from axium_protocol import ProtocolError, decode_response
from axium_rules import PreparedTick, RulesWorld
from axium_rules.spatial import POSITION, Position, make_registry
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software


@pytest.mark.parametrize(
    "depth,failure",
    [(58, None), (59, "proposal_limit"), (60, "proposal_limit"), (61, "malformed_output")],
)
def test_deep_proposals_are_isolated_before_resolving_the_tick(
    tmp_path: Path, depth: int, failure: str | None
) -> None:
    # The leaf sits at depth 4 + depth in the response, 6 + depth in the record.
    response = json.dumps(
        {
            "protocol_version": 5,
            "memory": 42,
            "actions": [
                {
                    "action": "unknown",
                    "arguments": {"x": json.loads("[" * depth + "0" + "]" * depth)},
                }
            ],
        }
    )
    if failure == "malformed_output":
        with pytest.raises(ProtocolError, match="nesting"):
            decode_response(response)
    else:
        decode_response(response)

    script = tmp_path / "controller.py"
    script.write_text(
        "import json, sys\n"
        "request = json.load(sys.stdin)\n"
        f"if request['entity_id'] == 1: print({response!r})\n"
        "else: print(json.dumps({'protocol_version': 5, 'actions': [], "
        "'memory': request['memory'] + 1}))\n"
    )
    software = Software("test", "1", (sys.executable, "-I", "-S", str(script)))
    world = RulesWorld(terrain=GridTerrain(2, (True,) * 4))
    for x in range(2):
        world, _ = world.create_entity((POSITION.make(Position(x, 0)),))
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    session = Session(
        simulation.snapshot(), (Deployment(1, software, "0"), Deployment(2, software, "0"))
    )
    path = tmp_path / "session.sqlite"
    with Store.create(path, session, registry, checkpoint_interval=1) as store:
        turn = store.advance()
        (_, invocation), (_, other) = turn.invocations
        assert other.succeeded and other.replacement.memory_json == "1"
        if failure:
            assert not invocation.succeeded and invocation.replacement == session.deployments[0]
            assert not invocation.actions and not turn.inputs.entries
            assert invocation.diagnostics[0].code == failure
        else:
            assert invocation.succeeded and invocation.replacement.memory_json == "42"
            assert len(invocation.actions) == len(turn.inputs.entries) == 1
    with sqlite3.connect(path) as database:
        record = json.loads(database.execute("SELECT payload FROM journal").fetchone()[0])
        saved = record["invocations"][0]
        assert saved["succeeded"] is invocation.succeeded
        assert saved["actions"] == list(invocation.actions)
        if failure:
            assert saved["diagnostics"][0]["code"] == failure
    with Store.open(path, registry) as store:
        assert store.session == turn.session
        store.advance()
        assert store.session.snapshot.world.tick == 2
        assert store.session.deployments[1].memory_json == "2"
        assert store.replay() == store.session.snapshot
