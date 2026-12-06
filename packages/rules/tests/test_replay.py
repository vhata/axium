"""New trusted definitions exercise the unchanged engine through the rules seam."""

import os
import subprocess
import sys
from dataclasses import dataclass
from random import Random

import pytest

from axium_engine import Event, Simulation
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    ComponentType,
    Entity,
    PreparedTick,
    Registry,
    Rejection,
    RulesWorld,
)


@dataclass(frozen=True)
class Probe:
    sample: int = 0


PROBE = ComponentType("probe", Probe, ("probe.spawn",))


def spawn(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
    updated, child = world.create_entity((PROBE.make(Probe(rng.randrange(10_000))),))
    return ActionEffect(updated, (Event("spawned", (("parent", actor.id), ("child", child))),))


SPAWN = ActionDefinition("spawn", type(None), spawn, ("probe.spawn",))
REGISTRY = Registry("replay-probe-v1", (PROBE,), (SPAWN,))
TRACE: tuple[tuple[ActionIntent, ...], ...] = (
    (ActionIntent(1, "spawn"), ActionIntent(99, "spawn"), ActionIntent(1, "unknown")),
    (ActionIntent(2, "spawn"), ActionIntent(1, "spawn")),
    (),
    (ActionIntent(3, "spawn"),),
)


def simulation(
    seed: int = 42, registry: Registry = REGISTRY
) -> Simulation[RulesWorld, PreparedTick]:
    world, _ = RulesWorld().create_entity((PROBE.make(Probe()),))
    return Simulation(
        world, seed=seed, ruleset_version=registry.version, transition=registry.transition
    )


@pytest.mark.parametrize("seed", [0, 1, 42, -1])
def test_recorded_prepared_inputs_replay_state_events_ids_and_rng(seed: int) -> None:
    original = simulation(seed)
    batches = []
    results = []
    for intents in TRACE:
        batch = REGISTRY.prepare(original.world, intents)
        batches.append(batch)
        results.append(original.step((batch,)))

    replay = simulation(seed)
    assert [replay.step((batch,)) for batch in batches] == results
    assert replay.snapshot() == original.snapshot()
    assert replay.world.data.next_entity_id == 6
    assert tuple(entity.id for entity in replay.world.data.entities) == (1, 2, 3, 4, 5)


def test_snapshot_continuation_preserves_allocator_randomness_and_fork_isolation() -> None:
    original = simulation()
    for intents in TRACE[:2]:
        original.step((REGISTRY.prepare(original.world, intents),))
    saved = original.snapshot()
    restored = Simulation.from_snapshot(
        saved, ruleset_version=REGISTRY.version, transition=REGISTRY.transition
    )
    fork = Simulation.from_snapshot(
        saved, ruleset_version=REGISTRY.version, transition=REGISTRY.transition
    )
    fork.step((REGISTRY.prepare(fork.world, (ActionIntent(1, "spawn"),) * 5),))

    for intents in TRACE[2:]:
        expected = original.step((REGISTRY.prepare(original.world, intents),))
        assert restored.step((REGISTRY.prepare(restored.world, intents),)) == expected
    assert restored.snapshot() == original.snapshot()
    assert saved.world.data.next_entity_id == 5
    assert fork.world.data.next_entity_id == 10


def test_accelerated_empty_ticks_match_manual_execution_without_rng_use() -> None:
    accelerated, manual = simulation(), simulation()
    before = accelerated.snapshot()
    assert list(accelerated.run(25)) == [manual.step() for _ in range(25)]
    assert accelerated.snapshot() == manual.snapshot()
    assert accelerated.world.data == before.world.data
    assert accelerated.snapshot().random_state == before.random_state


def test_alternative_components_can_grant_the_same_action_capability() -> None:
    alternative = ComponentType("alternative", str, ("probe.spawn",))
    registry = Registry("alternative-v1", (PROBE, alternative), (SPAWN,))
    world, actor = RulesWorld().create_entity((alternative.make("ready"), PROBE.make(Probe())))
    world = world.remove_component(actor, "probe")
    sim = Simulation(
        world, seed=0, ruleset_version=registry.version, transition=registry.transition
    )
    result = sim.step((registry.prepare(sim.world, (ActionIntent(actor, "spawn"),)),))
    assert len(result.world.data.entities) == 2
    assert dict(result.events[0].event.fields)["status"] == "applied"


@pytest.mark.parametrize("failure_phase", ["validator", "handler"])
def test_late_rule_errors_roll_back_allocations_rng_and_earlier_successes(
    failure_phase: str,
) -> None:
    def validate(world: RulesWorld, actor: Entity, args: None) -> Rejection | None:
        if failure_phase == "validator" and len(world.entities) > 1:
            raise RuntimeError("broken validator")
        return None

    def fail(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        rng.random()
        raise RuntimeError("broken handler")

    registry = Registry(
        "failure-replay-v1",
        (PROBE,),
        (SPAWN, ActionDefinition("fail", type(None), fail, validate=validate)),
    )
    sim = simulation(registry=registry)
    before = sim.snapshot()
    batch = registry.prepare(sim.world, (ActionIntent(1, "spawn"), ActionIntent(1, "fail")))
    with pytest.raises(RuntimeError, match=f"broken {failure_phase}"):
        sim.step((batch,))
    assert sim.snapshot() == before

    control = simulation(registry=registry)
    retry = registry.prepare(sim.world, (ActionIntent(1, "spawn"),))
    assert sim.step((retry,)) == control.step((retry,))
    assert sim.snapshot() == control.snapshot()


def test_rules_replay_across_processes_and_registration_orders() -> None:
    script = """
from dataclasses import dataclass
from axium_engine import Simulation
from axium_rules import (
    ActionDefinition, ActionEffect, ActionIntent, ComponentType, Registry, RulesWorld,
)

@dataclass(frozen=True)
class Probe:
    sample: int = 0

probe = ComponentType('probe', Probe, ('spawn',))
tag = ComponentType('tag', str)
def spawn(world, actor, args, rng):
    updated, child = world.create_entity((probe.make(Probe(rng.randrange(1000))),))
    return ActionEffect(updated)
def idle(world, actor, args, rng):
    return ActionEffect(world)

actions = {ActionDefinition('spawn', type(None), spawn, ('spawn',)),
           ActionDefinition('idle', type(None), idle)}
registry = Registry('process-rules-v1', tuple({probe, tag}), tuple(actions))
world, actor = RulesWorld().create_entity(tuple({probe.make(Probe()), tag.make('initial')}))
sim = Simulation(world, seed=42, ruleset_version=registry.version, transition=registry.transition)
for _ in range(4):
    batch = registry.prepare(sim.world, (ActionIntent(actor, 'spawn'), ActionIntent(actor, 'idle')))
    print(sim.step((batch,)))
print(sim.snapshot())
"""
    outputs = [
        subprocess.check_output(
            [sys.executable, "-c", script],
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            text=True,
            timeout=10,
        )
        for hash_seed in ("1", "2", "random")
    ]
    assert outputs[0] == outputs[1] == outputs[2]
