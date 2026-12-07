"""Exercise the authority boundary with real local subprocess controllers."""

import json
import sys
from dataclasses import replace
from random import Random

import pytest

from axium_engine import Simulation, TickEvent, WorldState
from axium_protocol import Observation, decode_json
from axium_rules import ActionEffect, ActionIntent, Entity, PreparedTick, Registry, RulesWorld
from axium_rules.controller import bind_actions
from axium_rules.controller import observe as real_observe
from axium_rules.spatial import POSITION, WALKING, Move, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, ExecutionLimits, Invocation, Software, execute
from examples import controller_grid
from examples.controller_grid import Session, advance, replay

PROBE = Software(
    "request-probe",
    "1",
    (
        sys.executable,
        "-I",
        "-c",
        """
import json, sys
request = json.load(sys.stdin)
memory = request['memory'] or {'dx': 1, 'dy': 0, 'runs': 0}
memory['runs'] += 1
memory['seen'] = {key: value for key, value in request.items() if key != 'memory'}
json.dump({'protocol_version': 5,
           'actions': [{'action': 'move', 'arguments': {'dx': memory['dx'], 'dy': memory['dy']}}],
           'memory': memory}, sys.stdout)
""",
    ),
)


def session(
    positions: tuple[Position, ...] = (Position(0, 0), Position(0, 2)),
) -> tuple[Session, Registry]:
    registry = make_registry()
    world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
    for position in positions:
        world, _ = world.create_entity((POSITION.make(position), WALKING.make(Walking())))
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=91, ruleset_version=registry.version, transition=registry.transition
    )
    return Session(
        simulation.snapshot(), tuple(Deployment(e.id, PROBE) for e in world.entities)
    ), registry


def memory(deployment: Deployment) -> dict[str, object]:
    value = decode_json(deployment.memory_json)
    assert isinstance(value, dict)
    return dict(value)


def test_same_software_has_independent_memory_and_one_starting_view_for_all_controllers() -> None:
    start, registry = session((Position(0, 0), Position(2, 0)))
    first, second = start.deployments
    start = replace(
        start,
        deployments=(
            replace(second, memory_json='{"dx":-1,"dy":0,"runs":10}'),
            first,
        ),
    )
    turn = advance(start, registry)
    assert turn.session.snapshot.world.tick == 1
    assert turn.session.snapshot.world.data == start.snapshot.world.data  # competition
    one, two = turn.session.deployments
    assert (one.entity_id, two.entity_id) == (1, 2)
    assert (memory(one)["runs"], memory(two)["runs"]) == (1, 11)
    for deployment, position in ((one, {"x": 0, "y": 0}), (two, {"x": 2, "y": 0})):
        assert memory(deployment)["seen"] == {
            "protocol_version": 5,
            "tick": 0,
            "entity_id": deployment.entity_id,
            "capabilities": ["grid.move"],
            "observation": {
                "position": position,
                "previous_outcomes": [],
                "hardware": [
                    {"component": "position", "integrity": 1, "maximum": 1, "functional": True},
                    {"component": "walking", "integrity": 1, "maximum": 1, "functional": True},
                ],
            },
        }
    again = advance(turn.session, registry)
    for deployment in again.session.deployments:
        seen = memory(deployment)["seen"]
        assert isinstance(seen, dict)
        observation = seen["observation"]
        assert observation["previous_outcomes"] == [
            {"index": 0, "action": "move", "status": "rejected", "reason": "blocked"}
        ]
    assert start.deployments[1].memory_json == "null"


@pytest.mark.parametrize(
    "stdout",
    [
        "not JSON",
        '{"protocol_version":5,"entity_id":2,"actions":[],"memory":"stolen"}',
        '{"protocol_version":5,"actions":[{"actor":2,"action":"move","arguments":{}}],"memory":1}',
    ],
)
def test_failed_controller_keeps_memory_and_does_not_abort_other_actions(stdout: str) -> None:
    start, registry = session()
    broken = Software("broken", "1", (sys.executable, "-I", "-c", f"print({stdout!r})"))
    failed = Deployment(1, broken, '{"saved":true}')
    start = replace(start, deployments=(failed, start.deployments[1]))
    turn = advance(start, registry)
    assert turn.session.snapshot.world.tick == 1
    assert turn.session.deployments[0] is failed
    assert memory(turn.session.deployments[1])["runs"] == 1
    assert turn.result.world.data.entities[0].get_component(POSITION) == Position(0, 0)
    assert turn.result.world.data.entities[1].get_component(POSITION) == Position(1, 2)
    assert [(entity, diagnostic.code) for entity, diagnostic in turn.diagnostics] == [
        (1, "malformed_output")
    ]


def test_structurally_valid_bad_action_is_rejected_but_its_memory_commits() -> None:
    start, registry = session((Position(0, 0),))
    response = json.dumps(
        {
            "protocol_version": 5,
            "actions": [{"action": "admin", "arguments": {}}],
            "memory": "remember rejection",
        }
    )
    software = Software("unknown-action", "1", (sys.executable, "-I", "-c", f"print({response!r})"))
    start = replace(start, deployments=(Deployment(1, software),))
    turn = advance(start, registry)
    assert turn.session.deployments[0].memory_json == '"remember rejection"'
    assert turn.result.world.data == start.snapshot.world.data
    assert dict(turn.result.events[0].event.fields)["reason"] == "unknown_action"
    assert turn.diagnostics == ()


@pytest.mark.parametrize("other_dx", [-1, 1])
def test_swaps_and_moves_into_vacated_cells_keep_tick_start_occupancy(other_dx: int) -> None:
    start, registry = session((Position(0, 0), Position(1, 0)))
    start = replace(
        start,
        deployments=(
            start.deployments[0],
            replace(
                start.deployments[1], memory_json=json.dumps({"dx": other_dx, "dy": 0, "runs": 0})
            ),
        ),
    )
    turn = advance(start, registry)
    assert turn.result.world.data.entities[0].get_component(POSITION) == Position(0, 0)
    expected_other = Position(1, 0) if other_dx == -1 else Position(2, 0)
    assert turn.result.world.data.entities[1].get_component(POSITION) == expected_other
    assert dict(turn.result.events[0].event.fields)["reason"] == "occupied"


def test_failed_rules_roll_back_world_rng_memories_and_previous_outcomes() -> None:
    start, registry = session()
    start = advance(start, registry).session
    before = start
    move = registry.actions[0]

    def fail_late(world: RulesWorld, actor: Entity, args: Move, rng: Random) -> ActionEffect:
        rng.randrange(1000)
        if actor.id == 2:
            assert world.entities[0].get_component(POSITION) == Position(2, 0)
            raise RuntimeError("broken trusted movement")
        result = move.apply(world, actor, args, rng)
        assert isinstance(result, ActionEffect)
        return result

    broken = replace(registry, actions=(replace(move, apply=fail_late),))
    with pytest.raises(RuntimeError, match="broken trusted movement"):
        advance(start, broken)
    assert start == before
    assert tuple(memory(d)["runs"] for d in start.deployments) == (1, 1)
    assert advance(start, registry) == advance(before, registry)


def test_projection_failure_after_resolution_does_not_publish_a_partial_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start, registry = session()
    # Fail only after both initial views have been built and the world resolved.
    calls = 0

    def observe(
        world: WorldState[RulesWorld], entity_id: int, previous_events: tuple[TickEvent, ...] = ()
    ) -> Observation:
        nonlocal calls
        calls += 1
        if calls > 2:
            raise RuntimeError("broken projection")
        return real_observe(world, entity_id, previous_events)

    monkeypatch.setattr(controller_grid, "observe", observe)
    with pytest.raises(RuntimeError, match="broken projection"):
        advance(start, registry)
    assert start.snapshot.world.tick == 0
    assert all(d.memory_json == "null" for d in start.deployments)


def test_accepted_input_replay_and_session_continuation_do_not_require_controller_reexecution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start, registry = session()
    current = start
    turns = []
    for _ in range(6):
        turn = advance(current, registry)
        turns.append(turn)
        current = turn.session
    continued = advance(turns[2].session, registry)
    assert continued == turns[3]

    def forbidden(*args: object, **kwargs: object) -> Invocation:
        raise AssertionError("accepted-input replay must not execute controllers")

    monkeypatch.setattr(controller_grid, "execute", forbidden)
    assert (
        replay(start.snapshot, registry, tuple((t.inputs, t.result) for t in turns))
        == current.snapshot
    )


def test_actual_controller_execution_order_grants_no_movement_priority() -> None:
    start, registry = session((Position(0, 0), Position(2, 0)))
    deployments = (
        start.deployments[0],
        replace(start.deployments[1], memory_json='{"dx":-1,"dy":0,"runs":0}'),
    )
    results = []
    for order in (deployments, tuple(reversed(deployments))):
        simulation = Simulation.from_snapshot(
            start.snapshot, ruleset_version=registry.version, transition=registry.transition
        )
        intents: list[ActionIntent] = []
        for deployment in order:
            invocation = execute(
                deployment,
                0,
                real_observe(start.snapshot.world, deployment.entity_id),
                ("grid.move",),
            )
            assert invocation.succeeded
            intents.extend(bind_actions(registry, deployment.entity_id, invocation.actions))
        result = simulation.step((registry.prepare(simulation.world, tuple(intents)),))
        outcomes = {
            dict(e.event.fields)["actor"]: dict(e.event.fields)["reason"]
            for e in result.events
            if e.event.kind == "action_outcome"
        }
        assert outcomes == {1: "destination_conflict", 2: "destination_conflict"}
        results.append(result.world)
    assert results[0] == results[1]


def test_executable_demo_continues_after_failure_and_replays_without_more_invocations(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = 0

    def counted(
        deployment: Deployment,
        tick: int,
        observation: Observation,
        capabilities: tuple[str, ...],
        limits: ExecutionLimits,
    ) -> Invocation:
        nonlocal calls
        calls += 1
        return execute(deployment, tick, observation, capabilities, limits)

    monkeypatch.setattr(controller_grid, "execute", counted)
    controller_grid.main()
    output = capsys.readouterr().out
    assert calls == 24  # Two instances per tick; replay starts no processes.
    assert "'status': 'applied'" in output and "'status': 'rejected'" in output
    assert "entity=1 crashed:" in output
    assert "Failed instance memory retained: True; world tick committed." in output
    assert "Tick 12" in output
    assert (
        "Replayed 12 ticks from recorded accepted inputs without executing controllers." in output
    )


@pytest.mark.parametrize("invalid", ["duplicate", "missing"])
def test_bad_deployments_fail_before_any_controller_is_invoked(
    invalid: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    start, registry = session()
    extra = start.deployments[0] if invalid == "duplicate" else Deployment(99, PROBE)
    start = replace(start, deployments=(*start.deployments, extra))

    def forbidden(*args: object, **kwargs: object) -> Invocation:
        raise AssertionError("configuration must be checked first")

    monkeypatch.setattr(controller_grid, "execute", forbidden)
    with pytest.raises(ValueError, match="deployment"):
        advance(start, registry, ExecutionLimits(timeout_seconds=0.5))
