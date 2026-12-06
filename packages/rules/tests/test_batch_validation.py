"""Whole-world invariants and batch refusals preserve the existing contracts."""

from dataclasses import replace
from random import Random

import pytest

from axium_engine import Simulation
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    ActionOutcome,
    Entity,
    Rejection,
    RulesWorld,
    ValidatedAction,
)
from axium_rules.illustrative import COUNTER, Counter, Rename, make_registry


def test_batch_validation_sees_only_valid_candidates_at_the_same_start() -> None:
    world, actor = RulesWorld().create_entity()
    starts = []

    def refuse(
        data: RulesWorld, candidates: tuple[ValidatedAction, ...]
    ) -> tuple[tuple[int, Rejection], ...]:
        starts.append(data)
        assert tuple(entry.index for entry in candidates) == (1, 3)
        # Return in reverse order: outcomes still follow the submitted inputs.
        return ((3, Rejection("conflict")), (1, Rejection("conflict")))

    def idle(data: RulesWorld, entity: Entity, args: None, rng: Random) -> ActionEffect:
        pytest.fail("batch-rejected actions must not run")

    registry = replace(
        make_registry(),
        actions=(ActionDefinition("idle", type(None), idle),),
        validate_batch=refuse,
    )
    simulation = Simulation(
        world, seed=42, ruleset_version=registry.version, transition=registry.transition
    )
    before = simulation.snapshot()
    batch = registry.prepare(
        simulation.world,
        (
            ActionIntent(actor, "unknown"),
            ActionIntent(actor, "idle"),
            ActionIntent(99, "idle"),
            ActionIntent(actor, "idle"),
        ),
    )
    assert starts == [world]
    assert simulation.snapshot() == before
    assert batch.entries == (
        ActionOutcome(0, actor, "unknown", "rejected", "unknown_action"),
        ActionOutcome(1, actor, "idle", "rejected", "conflict"),
        ActionOutcome(2, 99, "idle", "rejected", "unknown_entity"),
        ActionOutcome(3, actor, "idle", "rejected", "conflict"),
    )
    result = simulation.step((batch,))
    assert result.world.data == world
    assert tuple(event.event for event in result.events) == tuple(
        entry.as_event() for entry in batch.entries if isinstance(entry, ActionOutcome)
    )
    assert simulation.snapshot().random_state == before.random_state


@pytest.mark.parametrize("indices", [(0, 0), (-1,), (2,), (True,), (1,)])
def test_invalid_batch_rejection_indices_are_programming_errors(
    indices: tuple[int, ...],
) -> None:
    def refuse(
        world: RulesWorld, candidates: tuple[ValidatedAction, ...]
    ) -> tuple[tuple[int, Rejection], ...]:
        return tuple((index, Rejection("conflict")) for index in indices)

    def idle(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        return ActionEffect(world)

    registry = replace(
        make_registry(),
        actions=(ActionDefinition("idle", type(None), idle),),
        validate_batch=refuse,
    )
    world, actor = RulesWorld().create_entity()
    simulation = Simulation(
        world, seed=0, ruleset_version=registry.version, transition=registry.transition
    )
    before = simulation.snapshot()
    with pytest.raises(ValueError, match="batch"):
        registry.prepare(
            simulation.world, (ActionIntent(actor, "idle"), ActionIntent(actor, "unknown"))
        )
    assert simulation.snapshot() == before


def test_world_invariants_cover_preparation_empty_ticks_and_effects() -> None:
    def valid_world(world: RulesWorld) -> None:
        for entity in world.entities:
            counter = entity.get_component(COUNTER)
            if counter is not None and counter.value < 0:
                raise ValueError("negative counter in trusted state")

    def corrupt(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        rng.random()
        return ActionEffect(world.replace_component(actor.id, COUNTER.make(Counter(-1))))

    registry = replace(
        make_registry(),
        actions=(ActionDefinition("corrupt", type(None), corrupt),),
        validate_world=valid_world,
    )
    world, actor = RulesWorld().create_entity((COUNTER.make(Counter()),))
    simulation = Simulation(
        world, seed=0, ruleset_version=registry.version, transition=registry.transition
    )
    before = simulation.snapshot()
    with pytest.raises(ValueError, match="negative counter"):
        simulation.step((registry.prepare(simulation.world, (ActionIntent(actor, "corrupt"),)),))
    assert simulation.snapshot() == before

    invalid = Simulation(
        world.replace_component(actor, COUNTER.make(Counter(-1))),
        seed=0,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    before = invalid.snapshot()
    with pytest.raises(ValueError, match="negative counter"):
        registry.prepare(invalid.world, (ActionIntent(actor, "rename", Rename("bad")),))
    with pytest.raises(ValueError, match="negative counter"):
        invalid.step()
    assert invalid.snapshot() == before
