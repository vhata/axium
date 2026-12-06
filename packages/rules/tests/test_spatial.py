from dataclasses import FrozenInstanceError
from itertools import permutations

import pytest

from axium_engine import Simulation, TickResult
from axium_rules import ActionIntent, PreparedTick, RulesWorld
from axium_rules.spatial import POSITION, WALKING, Move, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain


def world_at(*positions: tuple[int, int]) -> RulesWorld:
    world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
    for x, y in positions:
        world, _ = world.create_entity((POSITION.make(Position(x, y)), WALKING.make(Walking())))
    return world


def run(world: RulesWorld, *intents: ActionIntent) -> TickResult[RulesWorld]:
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=7, ruleset_version=registry.version, transition=registry.transition
    )
    return simulation.step((registry.prepare(simulation.world, intents),))


def outcomes(result: TickResult[RulesWorld]) -> list[dict[str, object]]:
    return [
        dict(event.event.fields) for event in result.events if event.event.kind == "action_outcome"
    ]


@pytest.mark.parametrize("delta", [(0, -1), (1, 0), (0, 1), (-1, 0)])
def test_four_directions_move_exactly_one_cell_and_emit_ordered_events(
    delta: tuple[int, int],
) -> None:
    world = world_at((2, 2))
    result = run(world, ActionIntent(1, "move", Move(*delta)))
    assert result.world.data.entities[0].get_component(POSITION) == Position(
        2 + delta[0], 2 + delta[1]
    )
    assert world.entities[0].get_component(POSITION) == Position(2, 2)
    assert result.world.data.terrain is world.terrain
    assert [event.event.kind for event in result.events] == ["action_outcome", "moved"]
    assert [(event.tick, event.index) for event in result.events] == [(1, 0), (1, 1)]
    assert dict(result.events[1].event.fields) == {
        "entity": 1,
        "from_x": 2,
        "from_y": 2,
        "to_x": 2 + delta[0],
        "to_y": 2 + delta[1],
    }


@pytest.mark.parametrize(
    "args",
    [
        Move(0, 0),
        Move(1, 1),
        Move(2, 0),
        Move(True, 0),
        Move(1.0, 0),  # type: ignore[arg-type]
        Move("east", 0),  # type: ignore[arg-type]
        Move([], 0),  # type: ignore[arg-type]
        (1, 0),
    ],
)
def test_bad_movement_arguments_are_outcomes_and_do_not_block_valid_moves(args: object) -> None:
    result = run(
        world_at((0, 0), (4, 4)),
        ActionIntent(1, "move", args),
        ActionIntent(2, "move", Move(-1, 0)),
    )
    assert [(entry["status"], entry["reason"]) for entry in outcomes(result)] == [
        ("rejected", "invalid_arguments"),
        ("applied", None),
    ]
    assert result.world.data.entities[0].get_component(POSITION) == Position(0, 0)
    assert result.world.data.entities[1].get_component(POSITION) == Position(3, 4)


@pytest.mark.parametrize(
    ("start", "delta"),
    [((0, 2), (-1, 0)), ((4, 2), (1, 0)), ((2, 0), (0, -1)), ((2, 4), (0, 1))],
)
def test_each_boundary_rejects_without_wrapping(
    start: tuple[int, int], delta: tuple[int, int]
) -> None:
    world = world_at(start)
    result = run(world, ActionIntent(1, "move", Move(*delta)))
    assert result.world.data == world
    assert outcomes(result)[0]["reason"] == "out_of_bounds"


def test_terrain_capabilities_position_and_stationary_occupancy() -> None:
    terrain = GridTerrain(2, (True, False, True, True))
    world, actor = RulesWorld(terrain=terrain).create_entity(
        (POSITION.make(Position(0, 0)), WALKING.make(Walking()))
    )
    assert outcomes(run(world, ActionIntent(actor, "move", Move(1, 0))))[0]["reason"] == (
        "impassable_terrain"
    )
    stationary, _ = world.create_entity((POSITION.make(Position(0, 1)),))
    assert outcomes(run(stationary, ActionIntent(actor, "move", Move(0, 1))))[0]["reason"] == (
        "occupied"
    )
    no_hardware = world.remove_component(actor, WALKING.key)
    assert outcomes(run(no_hardware, ActionIntent(actor, "move", Move(0, 1))))[0]["reason"] == (
        "missing_capability"
    )
    no_position = world.remove_component(actor, POSITION.key)
    assert outcomes(run(no_position, ActionIntent(actor, "move", Move(0, 1))))[0]["reason"] == (
        "missing_position"
    )
    restored = no_hardware.attach_component(actor, WALKING.make(Walking()))
    assert outcomes(run(restored, ActionIntent(actor, "move", Move(0, 1))))[0]["status"] == (
        "applied"
    )
    assert world.terrain is stationary.terrain is no_hardware.terrain is restored.terrain


def test_all_destination_contenders_lose_regardless_of_input_order() -> None:
    world = world_at((0, 1), (2, 1), (1, 2), (4, 4))
    intents = (
        ActionIntent(1, "move", Move(1, 0)),
        ActionIntent(2, "move", Move(-1, 0)),
        ActionIntent(3, "move", Move(0, -1)),
        ActionIntent(4, "move", Move(-1, 0)),
    )
    for ordered in permutations(intents):
        result = run(world, *ordered)
        assert result.world.data == world.replace_component(4, POSITION.make(Position(3, 4)))
        assert [entry["actor"] for entry in outcomes(result)] == [entry.actor for entry in ordered]
        assert {entry["actor"]: entry["reason"] for entry in outcomes(result)} == {
            1: "destination_conflict",
            2: "destination_conflict",
            3: "destination_conflict",
            4: None,
        }


def test_swaps_and_rotations_are_blocked_by_starting_occupancy() -> None:
    scenarios = (
        (world_at((1, 1), (2, 1)), (Move(1, 0), Move(-1, 0))),
        (
            world_at((1, 1), (2, 1), (2, 2), (1, 2)),
            (Move(1, 0), Move(0, 1), Move(-1, 0), Move(0, -1)),
        ),
    )
    for world, moves in scenarios:
        intents = tuple(ActionIntent(index + 1, "move", move) for index, move in enumerate(moves))
        for ordered in permutations(intents):
            result = run(world, *ordered)
            assert result.world.data == world
            assert all(entry["reason"] == "occupied" for entry in outcomes(result))


def test_vacated_cell_becomes_available_only_on_the_following_tick() -> None:
    world = world_at((0, 1), (1, 1))
    intents = (ActionIntent(1, "move", Move(1, 0)), ActionIntent(2, "move", Move(1, 0)))
    for ordered in permutations(intents):
        result = run(world, *ordered)
        assert {entry["actor"]: entry["reason"] for entry in outcomes(result)} == {
            1: "occupied",
            2: None,
        }
        assert result.world.data.entities[0].get_component(POSITION) == Position(0, 1)
        following = run(result.world.data, intents[0])
        assert outcomes(following)[0]["status"] == "applied"
        assert following.world.data.entities[0].get_component(POSITION) == Position(1, 1)


def test_multiple_valid_moves_cannot_grant_speed_or_reserve_destinations() -> None:
    world = world_at((1, 1), (3, 1))
    intents = (
        ActionIntent(1, "move", Move(1, 0)),
        ActionIntent(1, "move", Move(0, 1)),
        ActionIntent(2, "move", Move(-1, 0)),
    )
    for ordered in permutations(intents):
        result = run(world, *ordered)
        assert result.world.data == world.replace_component(2, POSITION.make(Position(2, 1)))
        assert {entry["actor"]: entry["reason"] for entry in outcomes(result)} == {
            1: "multiple_moves",
            2: None,
        }
    identical = run(world, intents[0], intents[0])
    assert identical.world.data == world
    assert all(entry["reason"] == "multiple_moves" for entry in outcomes(identical))
    malformed = run(world, ActionIntent(1, "move", Move(2, 0)), intents[0])
    assert [entry["reason"] for entry in outcomes(malformed)] == ["invalid_arguments", None]


def test_invalid_trusted_spatial_state_raises_instead_of_becoming_an_action_rejection() -> None:
    registry = make_registry()
    with pytest.raises(ValueError, match="requires terrain"):
        registry.check_world(RulesWorld())
    with pytest.raises(TypeError, match="GridTerrain"):
        RulesWorld(terrain=[])  # type: ignore[arg-type]
    for position in (Position(-1, 0), Position(5, 0)):
        with pytest.raises(ValueError, match="outside"):
            registry.check_world(world_at((position.x, position.y)))
    with pytest.raises(ValueError, match="same cell"):
        registry.check_world(world_at((1, 1), (1, 1)))
    blocked, _ = RulesWorld(terrain=GridTerrain(1, (False,))).create_entity(
        (POSITION.make(Position(0, 0)),)
    )
    with pytest.raises(ValueError, match="impassable"):
        registry.check_world(blocked)
    with pytest.raises(TypeError, match="integers"):
        Position(True, 0)
    with pytest.raises(TypeError, match="integers"):
        Position(0, 1.0)  # type: ignore[arg-type]
    position = Position(0, 0)
    with pytest.raises(FrozenInstanceError):
        position.x = 1  # type: ignore[misc]
