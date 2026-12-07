"""End-to-end sensor authority, instance memory and matched demo acceptance."""

import sys
from dataclasses import replace
from typing import cast

import pytest

from axium_engine import Simulation, TickEvent, WorldState
from axium_protocol import JsonValue, Observation, decode_json
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.controller import observe
from axium_rules.spatial import CAMERA, POSITION, WALKING, Camera, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from examples import controller_grid
from examples.controller_grid import Session, advance
from examples.exploration_grid import make_session, remembered_cells, run_trial

PROBE = Software(
    "camera-probe",
    "1",
    (
        sys.executable,
        "-I",
        "-S",
        "-c",
        """
import json, sys
request = json.load(sys.stdin)
request.pop('memory')
json.dump({'protocol_version': 5,
           'actions': [{'action': 'move', 'arguments': {'dx': 1, 'dy': 0}}],
           'memory': request, 'diagnostics': [json.dumps(request, sort_keys=True)]}, sys.stdout)
""",
    ),
)


def session(world: RulesWorld, actors: tuple[int, ...]) -> tuple[Session, Registry]:
    registry = make_registry()
    registry.check_world(world)
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    return Session(
        simulation.snapshot(), tuple(Deployment(actor, PROBE) for actor in actors)
    ), registry


def stored_view(deployment: Deployment) -> dict[str, JsonValue]:
    memory = decode_json(deployment.memory_json)
    assert isinstance(memory, dict)
    view = memory["observation"]
    assert isinstance(view, dict)
    return view


def test_all_cameras_see_same_starting_tick_before_any_movement() -> None:
    world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
    for x in (0, 2):
        world, _ = world.create_entity(
            (POSITION.make(Position(x, 0)), WALKING.make(Walking()), CAMERA.make(Camera(3)))
        )
    start, registry = session(world, (1, 2))
    turn = advance(start, registry)
    for deployment, other, x in (
        (turn.session.deployments[0], 2, 2),
        (turn.session.deployments[1], 1, 0),
    ):
        camera = stored_view(deployment)["camera"]
        assert isinstance(camera, dict)
        assert camera["entities"] == [
            {
                "entity_id": other,
                "position": {"x": x, "y": 0},
                "hardware": [
                    {"component": "camera", "integrity": 1, "maximum": 1, "functional": True},
                    {"component": "walking", "integrity": 1, "maximum": 1, "functional": True},
                ],
            }
        ]
    assert turn.result.world.data.entities[0].get_component(POSITION) == Position(1, 0)
    assert turn.result.world.data.entities[1].get_component(POSITION) == Position(3, 0)


def test_hidden_world_changes_do_not_leak_through_outcomes_memory_or_diagnostics() -> None:
    terrain = GridTerrain(5, tuple(x != 1 for y in range(5) for x in range(5)))
    world, _ = RulesWorld(terrain=terrain).create_entity(
        (
            POSITION.make(Position(0, 0)),
            WALKING.make(Walking()),
            CAMERA.make(Camera(4)),
        )
    )
    world, _ = world.create_entity((POSITION.make(Position(3, 3)),))
    other = world.replace_component(2, POSITION.make(Position(4, 4)))
    other = other.attach_component(2, CAMERA.make(Camera(999)))
    changed_cells = list(terrain.traversable)
    changed_cells[3 * 5 + 2] = False
    other = replace(other, terrain=GridTerrain(5, tuple(changed_cells)))
    one, registry = session(world, (1,))
    two, _ = session(other, (1,))
    for _ in range(2):
        a, b = advance(one, registry), advance(two, registry)
        assert a.session.deployments == b.session.deployments
        assert a.diagnostics == b.diagnostics
        assert observe(a.result.world, 1, a.result.events) == observe(
            b.result.world, 1, b.result.events
        )
        assert observe(a.result.world, 1, a.result.events)["previous_outcomes"] == [
            {"index": 0, "action": "move", "status": "rejected", "reason": "blocked"}
        ]
        one, two = a.session, b.session


def test_camera_removal_retains_own_map_without_global_refresh() -> None:
    start, registry = make_session(0, "explore", camera=True)
    first = advance(start, registry).session
    before = decode_json(first.deployments[0].memory_json)
    assert isinstance(before, dict)
    # Trusted scenario surgery between ticks models absence, not a damage action.
    world = first.snapshot.world.data.remove_component(1, CAMERA.key)
    current = world.entities[0].get_component(POSITION)
    assert current is not None and world.terrain is not None
    old_cells = cast(list[dict[str, JsonValue]], before["cells"])
    remembered = next(
        cell for cell in old_cells if cell["position"] != {"x": current.x, "y": current.y}
    )
    cell = cast(dict[str, int], remembered["position"])
    cells = list(world.terrain.traversable)
    cells[cell["y"] * world.terrain.size + cell["x"]] = not bool(remembered["traversable"])
    world = replace(world, terrain=GridTerrain(world.terrain.size, tuple(cells)))
    blind = replace(
        first, snapshot=replace(first.snapshot, world=replace(first.snapshot.world, data=world))
    )
    result = advance(blind, registry)
    assert "camera" not in observe(result.result.world, 1)
    after = decode_json(result.session.deployments[0].memory_json)
    assert isinstance(after, dict) and after["cells"] == before["cells"]
    assert result.result.world.data == world  # waits despite remembered floor
    assert start.deployments[0].memory_json == "null"
    assert first.snapshot.world.data != world


def test_camera_projection_failure_keeps_world_rng_memory_and_outcomes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start, registry = make_session(0, "explore", camera=True)
    before = start

    def broken(
        world: WorldState[RulesWorld], actor: int, events: tuple[TickEvent, ...] = ()
    ) -> Observation:
        view = observe(world, actor, events)
        assert "camera" in view
        if world.tick == 1:
            raise RuntimeError("camera projection failed")
        return view

    monkeypatch.setattr(controller_grid, "observe", broken)
    with pytest.raises(RuntimeError, match="camera projection"):
        advance(start, registry)
    assert start == before and start.snapshot.world.tick == 0
    assert start.deployments[0].memory_json == "null" and not start.previous_events


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_matched_sensor_exploration_on_declared_seeds(seed: int) -> None:
    blind = run_trial(seed, "wander", camera=False)
    informed = run_trial(seed, "explore", camera=True)
    assert informed.reachable == blind.reachable
    if informed.reachable == 1:
        # Seed 2 spawns in an isolated cell: preserve it, do not cherry-pick.
        assert len(informed.visited) == len(blind.visited) == 1
    else:
        assert len(informed.visited) > len(blind.visited)
    assert informed.failed_moves == 0 < blind.failed_moves
    assert informed.observed_cells > blind.observed_cells == 0
    assert len(remembered_cells(informed)) == informed.observed_cells


def test_same_software_without_camera_waits_and_trace_is_reproducible() -> None:
    blind = run_trial(0, "explore", camera=False, ticks=8)
    assert len(blind.visited) == 1 and blind.failed_moves == blind.observed_cells == 0
    assert remembered_cells(blind) == []
    one = run_trial(0, "explore", camera=True, ticks=12)
    two = run_trial(0, "explore", camera=True, ticks=12)
    assert one == two  # world/RNG, own memory, views and host metrics
