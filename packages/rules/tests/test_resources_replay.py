"""Resource traces preserve replay, allocator continuation and atomic tick failure."""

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
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    FABRICATOR,
    STORAGE,
    Battery,
    Cargo,
    Charge,
    Charger,
    Deliver,
    Deposit,
    Extract,
    Fabricator,
    Manufacture,
    Storage,
    make_registry,
    worker_components,
)
from axium_rules.spatial import NONBLOCKING, POSITION, Move, Nonblocking, Position
from axium_rules.terrain import GridTerrain

TRACE: tuple[tuple[ActionIntent, ...], ...] = (
    (ActionIntent(3, "extract", Extract(2)),),
    (ActionIntent(3, "extract", Extract(2)),),
    (ActionIntent(3, "deliver", Deliver(1, 2)),),
    (ActionIntent(1, "manufacture", Manufacture(0, 1)), ActionIntent(3, "charge", Charge(1))),
    (ActionIntent(3, "move", Move(1, 0)), ActionIntent(4, "charge", Charge(1))),
    (ActionIntent(4, "move", Move(1, 0)), ActionIntent(3, "move", Move(-1, 0))),
    (ActionIntent(4, "extract", Extract(2)), ActionIntent(3, "extract", Extract(2))),
    (
        ActionIntent(3, "deliver", Deliver(1, 1)),
        ActionIntent(4, "charge", Charge(1)),
        ActionIntent(1, "manufacture", Manufacture(0, 1)),
    ),
    (),
)


def initial_world() -> RulesWorld:
    world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
    world, _ = world.create_entity(
        (
            POSITION.make(Position(1, 1)),
            NONBLOCKING.make(Nonblocking()),
            STORAGE.make(Storage(4, 20)),
            CHARGER.make(Charger(8)),
            FABRICATOR.make(Fabricator()),
        )
    )
    world, _ = world.create_entity(
        (POSITION.make(Position(2, 2)), NONBLOCKING.make(Nonblocking()), DEPOSIT.make(Deposit(6)))
    )
    world, _ = world.create_entity(worker_components(Position(2, 1), charge=24))
    return world


def simulation(registry: Registry, seed: int = 42) -> Simulation[RulesWorld, PreparedTick]:
    return Simulation(
        initial_world(), seed=seed, ruleset_version=registry.version, transition=registry.transition
    )


@pytest.mark.parametrize("seed", [0, 42, -17])
def test_resource_accepted_inputs_replay_balances_spawns_outcomes_events_and_rng(seed: int) -> None:
    registry = make_registry()
    original = simulation(registry, seed)
    before = original.snapshot()
    batches, results = [], []
    for intents in TRACE:
        batch = registry.prepare(original.world, intents)
        batches.append(batch)
        results.append(original.step((batch,)))
    replay = simulation(registry, seed)
    assert [replay.step((batch,)) for batch in batches] == results
    assert replay.snapshot() == original.snapshot()
    assert original.snapshot().random_state == before.random_state
    world = original.world.data
    assert world.next_entity_id == 5
    base, deposit, original_worker, newborn = world.entities
    assert base.get_component(STORAGE) == Storage(1, 20)
    assert deposit.get_component(DEPOSIT) == Deposit(2)
    assert original_worker.get_component(CARGO) == Cargo(0, 4)
    assert original_worker.get_component(BATTERY) == Battery(20, 24)
    assert newborn.get_component(CARGO) == Cargo(1, 4)
    assert newborn.get_component(BATTERY) == Battery(5, 24)
    assert world.terrain is before.world.data.terrain


def test_resource_snapshot_continuation_and_fork_keep_balances_and_allocator_independent() -> None:
    registry = make_registry()
    original = simulation(registry)
    for intents in TRACE[:4]:
        original.step((registry.prepare(original.world, intents),))
    saved = original.snapshot()
    restored = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork.step((registry.prepare(fork.world, (ActionIntent(4, "charge", Charge(1)),)),))
    fork.step((registry.prepare(fork.world, (ActionIntent(4, "extract", Extract(2)),)),))
    for intents in TRACE[4:]:
        result = original.step((registry.prepare(original.world, intents),))
        assert restored.step((registry.prepare(restored.world, intents),)) == result
    assert restored.snapshot() == original.snapshot()
    assert original.world.data != fork.world.data
    assert saved.world.data.entities[3].get_component(BATTERY) == Battery(0, 24)
    assert fork.world.data.entities[3].get_component(BATTERY) == Battery(6, 24)
    assert saved.world.data.entities[1].get_component(DEPOSIT) == Deposit(4)
    assert fork.world.data.entities[1].get_component(DEPOSIT) == Deposit(3)
    assert original.world.data.next_entity_id == fork.world.data.next_entity_id == 5
    assert original.world.data.terrain is fork.world.data.terrain is saved.world.data.terrain


def test_snapshot_before_manufacture_allocates_same_identity_on_independent_continuations() -> None:
    registry = make_registry()
    original = simulation(registry)
    for intents in TRACE[:3]:
        original.step((registry.prepare(original.world, intents),))
    saved = original.snapshot()
    restored = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork.step(
        (registry.prepare(fork.world, (ActionIntent(1, "manufacture", Manufacture(-1, 0)),)),)
    )
    result = original.step((registry.prepare(original.world, TRACE[3]),))
    assert restored.step((registry.prepare(restored.world, TRACE[3]),)) == result
    assert original.snapshot() == restored.snapshot()
    assert saved.world.data.next_entity_id == 4
    assert original.world.data.next_entity_id == fork.world.data.next_entity_id == 5
    assert original.world.data.entities[-1].get_component(POSITION) == Position(1, 2)
    assert fork.world.data.entities[-1].get_component(POSITION) == Position(0, 1)


@pytest.mark.parametrize("failure", ["exception", "invariant"])
def test_late_failure_rolls_back_resource_transfers_energy_manufacture_allocator_and_rng(
    failure: str,
) -> None:
    def probe(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        world, child = world.create_entity()
        return ActionEffect(
            world, (Event("probe", (("child", child), ("sample", rng.randrange(1000)))),)
        )

    def fail(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        assert world.next_entity_id == 8
        assert world.entities[0].get_component(STORAGE) == Storage(0, 20)
        assert world.entities[1].get_component(DEPOSIT) == Deposit(5)
        assert world.entities[2].get_component(CARGO) == Cargo(1, 4)
        assert world.entities[2].get_component(BATTERY) == Battery(22, 24)
        rng.randrange(1000)
        if failure == "exception":
            raise RuntimeError("broken trusted resource effect")
        # The resulting duplicate blocking position violates the rules world.
        return ActionEffect(world.attach_component(actor.id, POSITION.make(Position(2, 1))))

    resources = make_registry()
    registry = replace(
        resources,
        version="resource-rollback-test-v1",
        actions=(
            *resources.actions,
            ActionDefinition("probe", type(None), probe),
            ActionDefinition("fail", type(None), fail),
        ),
    )
    world = initial_world().replace_component(1, STORAGE.make(Storage(6, 20)))
    world, _ = world.create_entity()
    world, _ = world.create_entity()
    original = Simulation(
        world, seed=42, ruleset_version=registry.version, transition=registry.transition
    )
    control = Simulation(
        world, seed=42, ruleset_version=registry.version, transition=registry.transition
    )
    before = original.snapshot()
    prefix = (
        ActionIntent(3, "extract", Extract(2)),
        ActionIntent(1, "manufacture", Manufacture(0, 1)),
        ActionIntent(4, "probe"),
    )
    batch = registry.prepare(original.world, (*prefix, ActionIntent(5, "fail")))
    error = RuntimeError if failure == "exception" else ValueError
    message = "broken trusted resource effect" if failure == "exception" else "same cell"
    with pytest.raises(error, match=message):
        original.step((batch,))
    assert original.snapshot() == before
    retry = registry.prepare(original.world, prefix)
    result = original.step((retry,))
    assert result == control.step((retry,))
    assert original.snapshot() == control.snapshot()
    assert original.world.data.next_entity_id == 8
    assert original.snapshot().random_state != before.random_state
    assert [(event.tick, event.index) for event in result.events] == [
        (1, index) for index in range(len(result.events))
    ]


def test_resource_trace_is_stable_across_process_hash_and_registration_orders() -> None:
    script = """
from dataclasses import replace
from axium_engine import Simulation
from axium_rules import ActionIntent, RulesWorld
from axium_rules.resources import (
    CHARGER, DEPOSIT, FABRICATOR, STORAGE, Charge, Charger, Deliver,
    Deposit, Extract, Fabricator, Manufacture, Storage, make_registry,
    worker_components,
)
from axium_rules.spatial import NONBLOCKING, POSITION, Nonblocking, Position
from axium_rules.terrain import GridTerrain
registry = make_registry()
registry = replace(registry, components=tuple(set(registry.components)),
                   actions=tuple(set(registry.actions)))
world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
for components in (
    (POSITION.make(Position(1, 1)), NONBLOCKING.make(Nonblocking()),
     STORAGE.make(Storage(4, 20)), CHARGER.make(Charger(8)), FABRICATOR.make(Fabricator())),
    (POSITION.make(Position(2, 2)), NONBLOCKING.make(Nonblocking()), DEPOSIT.make(Deposit(6))),
    worker_components(Position(2, 1), charge=24),
):
    world, _ = world.create_entity(tuple(set(components)))
sim = Simulation(world, seed=42, ruleset_version=registry.version, transition=registry.transition)
for intents in (
    (ActionIntent(3, 'extract', Extract(2)),),
    (ActionIntent(3, 'extract', Extract(2)),),
    (ActionIntent(3, 'deliver', Deliver(1, 2)),),
    (ActionIntent(1, 'manufacture', Manufacture(0, 1)), ActionIntent(3, 'charge', Charge(1))),
    (ActionIntent(4, 'charge', Charge(1)),),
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
