"""Stationary fixtures share cells without weakening blocking-unit movement."""

import pytest

from axium_engine import Simulation
from axium_rules import ActionIntent, PreparedTick, RulesWorld
from axium_rules.spatial import (
    NONBLOCKING,
    POSITION,
    WALKING,
    Move,
    Nonblocking,
    Position,
    Walking,
    is_blocking,
    make_registry,
)
from axium_rules.terrain import GridTerrain


def test_nonblocking_objects_allow_colocation_but_only_one_blocker() -> None:
    world = RulesWorld(terrain=GridTerrain(3, (True,) * 9))
    for _ in range(2):
        world, _ = world.create_entity(
            (POSITION.make(Position(1, 1)), NONBLOCKING.make(Nonblocking()))
        )
    world, _ = world.create_entity((POSITION.make(Position(1, 1)),))
    world, _ = world.create_entity(())
    registry = make_registry()
    registry.check_world(world)
    assert [is_blocking(entity) for entity in world.entities] == [False, False, True, False]
    crowded, _ = world.create_entity((POSITION.make(Position(1, 1)),))
    with pytest.raises(ValueError, match="same cell"):
        registry.check_world(crowded)


def test_walking_enters_fixture_cell_and_conflicts_still_reject_every_contender() -> None:
    world = RulesWorld(terrain=GridTerrain(3, (True,) * 9))
    world, _ = world.create_entity((POSITION.make(Position(1, 1)), NONBLOCKING.make(Nonblocking())))
    for x in (0, 2):
        world, _ = world.create_entity((POSITION.make(Position(x, 1)), WALKING.make(Walking())))
    registry = make_registry()
    sim: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=0, ruleset_version=registry.version, transition=registry.transition
    )
    contenders = (ActionIntent(2, "move", Move(1, 0)), ActionIntent(3, "move", Move(-1, 0)))
    result = sim.step((registry.prepare(sim.world, contenders),))
    assert result.world.data == world
    assert [dict(event.event.fields)["reason"] for event in result.events] == [
        "destination_conflict",
        "destination_conflict",
    ]
    moved = sim.step((registry.prepare(sim.world, contenders[:1]),))
    assert moved.world.data.entities[1].get_component(POSITION) == Position(1, 1)
    assert moved.world.data.entities[0].get_component(POSITION) == Position(1, 1)


def test_nonblocking_fixtures_require_valid_terrain_and_cannot_walk() -> None:
    registry = make_registry()
    for position, message in ((Position(-1, 0), "outside"), (Position(1, 0), "impassable")):
        world, _ = RulesWorld(terrain=GridTerrain(2, (True, False, True, True))).create_entity(
            (POSITION.make(position), NONBLOCKING.make(Nonblocking()))
        )
        with pytest.raises(ValueError, match=message):
            registry.check_world(world)
    world, _ = RulesWorld(terrain=GridTerrain(1, (True,))).create_entity(
        (POSITION.make(Position(0, 0)), NONBLOCKING.make(Nonblocking()), WALKING.make(Walking()))
    )
    with pytest.raises(ValueError, match="cannot have walking"):
        registry.check_world(world)
