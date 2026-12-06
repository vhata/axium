"""Spatial state uses the existing kernel's replay and atomic failure seam."""

import os
import subprocess
import sys
from dataclasses import replace
from random import Random

import pytest

from axium_engine import Event, Simulation
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    Entity,
    PreparedTick,
    Registry,
    RulesWorld,
)
from axium_rules.spatial import POSITION, WALKING, Move, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain, generate_terrain

TRACE: tuple[tuple[ActionIntent, ...], ...] = (
    (
        ActionIntent(1, "move", Move(1, 0)),
        ActionIntent(2, "move", Move(0, -1)),
        ActionIntent(3, "move", Move(1, 0)),
    ),
    (
        ActionIntent(1, "move", Move(0, 1)),
        ActionIntent(2, "move", Move(0, -1)),
        ActionIntent(3, "move", Move(0, -1)),
    ),
    (ActionIntent(1, "move", Move(1, 0)), ActionIntent(2, "move", Move(0, 1))),
    (
        ActionIntent(1, "move", Move(-1, 0)),
        ActionIntent(2, "move", Move(-1, 0)),
        ActionIntent(3, "move", Move(1, 0)),
        ActionIntent(99, "move", Move(1, 0)),
    ),
    (),
)


def simulation(registry: Registry, seed: int = 42) -> Simulation[RulesWorld, PreparedTick]:
    world = RulesWorld(terrain=generate_terrain(7, seed=7, obstacle_percent=25))
    for position in (Position(1, 1), Position(2, 2), Position(4, 3)):
        world, _ = world.create_entity((POSITION.make(position), WALKING.make(Walking())))
    return Simulation(
        world, seed=seed, ruleset_version=registry.version, transition=registry.transition
    )


@pytest.mark.parametrize("seed", [0, 42, -17])
def test_seeded_spatial_trace_replays_prepared_conflicts_state_events_and_rng(seed: int) -> None:
    registry = make_registry()
    original = simulation(registry, seed)
    before = original.snapshot()
    batches = []
    results = []
    for intents in TRACE:
        batch = registry.prepare(original.world, intents)
        batches.append(batch)
        results.append(original.step((batch,)))
    replay = simulation(registry, seed)
    assert [replay.step((batch,)) for batch in batches] == results
    assert replay.snapshot() == original.snapshot()
    assert original.snapshot().random_state == before.random_state
    assert original.world.data.terrain is before.world.data.terrain
    assert tuple(entity.get_component(POSITION) for entity in original.world.data.entities) == (
        Position(1, 2),
        Position(1, 1),
        Position(6, 3),
    )
    first_reasons = [
        dict(event.event.fields)["reason"]
        for event in results[0].events
        if event.event.kind == "action_outcome"
    ]
    assert first_reasons == ["destination_conflict", "destination_conflict", None]


def probe(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
    """Test-only effect changes allocator/RNG without occupying another cell."""
    world, child = world.create_entity()
    return ActionEffect(
        world, (Event("probe", (("child", child), ("sample", rng.randrange(1000)))),)
    )


PROBE = ActionDefinition("probe", type(None), probe)


def test_snapshot_continuation_keeps_terrain_allocator_rng_and_forks_independent() -> None:
    grid = make_registry()
    registry = replace(grid, version="grid-probe-test-v1", actions=(*grid.actions, PROBE))
    original = simulation(registry)
    for intents in (*TRACE[:2], (ActionIntent(1, "probe"),)):
        original.step((registry.prepare(original.world, intents),))
    saved = original.snapshot()
    restored = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork_intents = (
        ActionIntent(3, "move", Move(1, 0)),
        ActionIntent(1, "probe"),
        ActionIntent(1, "probe"),
    )
    fork.step((registry.prepare(fork.world, fork_intents),))
    for intents in (*TRACE[2:], (ActionIntent(1, "probe"),)):
        expected = original.step((registry.prepare(original.world, intents),))
        assert restored.step((registry.prepare(restored.world, intents),)) == expected
    assert restored.snapshot() == original.snapshot()
    assert saved.world.data.next_entity_id == 5
    assert original.world.data.next_entity_id == 6
    assert fork.world.data.next_entity_id == 7
    assert saved.world.data.entities[2].get_component(POSITION) == Position(5, 3)
    assert original.world.data.terrain is restored.world.data.terrain is fork.world.data.terrain
    assert fork.world.data.terrain is saved.world.data.terrain
    assert saved.random_state != original.snapshot().random_state


def test_prepared_batch_cannot_be_used_with_different_terrain_at_the_same_tick() -> None:
    registry = make_registry()
    original = simulation(registry)
    batch = registry.prepare(original.world, TRACE[0])
    terrain = original.world.data.terrain
    assert terrain is not None
    changed = GridTerrain(terrain.size, (*terrain.traversable[:-1], True))
    assert changed != terrain
    other = Simulation(
        replace(original.world.data, terrain=changed),
        seed=42,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    before = other.snapshot()
    with pytest.raises(ValueError, match="starting world"):
        other.step((batch,))
    assert other.snapshot() == before


def test_accelerated_empty_ticks_preserve_the_spatial_state_and_randomness() -> None:
    registry = make_registry()
    accelerated, manual = simulation(registry), simulation(registry)
    before = accelerated.snapshot()
    assert list(accelerated.run(20)) == [manual.step() for _ in range(20)]
    assert accelerated.snapshot() == manual.snapshot()
    assert accelerated.world.data is before.world.data
    assert accelerated.snapshot().random_state == before.random_state


@pytest.mark.parametrize("failure", ["exception", "invariant"])
def test_late_failure_rolls_back_movement_terrain_allocation_events_and_randomness(
    failure: str,
) -> None:
    def change(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        # A synthetic trusted effect, not an advertised mixed-action policy.
        assert actor.get_component(POSITION) == Position(1, 2)
        terrain = world.terrain
        assert terrain is not None
        changed = GridTerrain(terrain.size, (*terrain.traversable[:-1], True))
        return probe(replace(world, terrain=changed), actor, args, rng)

    def fail(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        assert world.next_entity_id == 5
        assert actor.get_component(POSITION) == Position(1, 2)
        assert world.terrain is not None and world.terrain.is_traversable(6, 6)
        rng.randrange(1000)
        if failure == "exception":
            raise RuntimeError("broken trusted effect")
        return ActionEffect(world.replace_component(actor.id, POSITION.make(Position(1, 0))))

    grid = make_registry()
    registry = replace(
        grid,
        version="grid-failure-test-v1",
        actions=(
            *grid.actions,
            ActionDefinition("change", type(None), change),
            ActionDefinition("fail", type(None), fail),
        ),
    )
    original, control = simulation(registry), simulation(registry)
    before = original.snapshot()
    prefix = (ActionIntent(1, "move", Move(0, 1)), ActionIntent(1, "change"))
    batch = registry.prepare(original.world, (*prefix, ActionIntent(1, "fail")))
    expected_error = RuntimeError if failure == "exception" else ValueError
    message = "broken trusted effect" if failure == "exception" else "impassable"
    with pytest.raises(expected_error, match=message):
        original.step((batch,))
    assert original.snapshot() == before
    assert original.world.data.terrain is before.world.data.terrain
    retry = registry.prepare(original.world, prefix)
    result = original.step((retry,))
    assert result == control.step((retry,))
    assert original.snapshot() == control.snapshot()
    assert [event.event.kind for event in result.events] == [
        "action_outcome",
        "moved",
        "action_outcome",
        "probe",
    ]
    assert [(event.tick, event.index) for event in result.events] == [(1, i) for i in range(4)]


def test_spatial_replay_is_stable_across_process_hash_and_registration_orders() -> None:
    script = """
from dataclasses import replace
from axium_engine import Simulation
from axium_rules import ActionDefinition, ActionEffect, ActionIntent, RulesWorld
from axium_rules.spatial import POSITION, WALKING, Move, Position, Walking, make_registry
from axium_rules.terrain import generate_terrain

def idle(world, actor, args, rng):
    return ActionEffect(world)

grid = make_registry()
definitions = {action.key: action for action in (*grid.actions,
               ActionDefinition('idle', type(None), idle))}
registry = replace(grid, components=tuple({POSITION, WALKING}),
                   actions=tuple(definitions[key] for key in set(definitions)))
world = RulesWorld(terrain=generate_terrain(7, seed=7, obstacle_percent=25))
for position in (Position(1, 1), Position(2, 2), Position(4, 3)):
    world, _ = world.create_entity(tuple({POSITION.make(position), WALKING.make(Walking())}))
sim = Simulation(world, seed=42, ruleset_version=registry.version, transition=registry.transition)
for intents in (
    (ActionIntent(1, 'move', Move(1, 0)), ActionIntent(2, 'move', Move(0, -1))),
    (ActionIntent(3, 'move', Move(1, 0)), ActionIntent(1, 'idle')),
    (ActionIntent(1, 'move', Move(0, 1)), ActionIntent(2, 'move', Move(-1, 0))),
):
    print(sim.step((registry.prepare(sim.world, intents),)))
print(sim.snapshot())
"""
    outputs = [
        subprocess.check_output(
            [sys.executable, "-c", script],
            text=True,
            timeout=10,
            env={**os.environ, "PYTHONHASHSEED": seed},
        )
        for seed in ("1", "29", "random")
    ]
    assert outputs[0] == outputs[1] == outputs[2]
