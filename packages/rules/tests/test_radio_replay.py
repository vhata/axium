"""Radio state participates in accepted-input replay and whole-tick rollback."""

import os
import subprocess
import sys
from dataclasses import replace
from random import Random

import pytest

from axium_engine import Event, Simulation, TickResult, WorldState
from axium_protocol import encode_radio_payload
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    Entity,
    PreparedTick,
    RulesWorld,
)
from axium_rules.messages import RadioMessage
from axium_rules.radio import RADIO, Radio, Transmit, make_registry
from axium_rules.resources import worker_components
from axium_rules.spatial import POSITION, Move, Position
from axium_rules.terrain import GridTerrain


def connected_world() -> RulesWorld:
    world = RulesWorld(terrain=GridTerrain(9, (True,) * 81))
    for position in (Position(1, 1), Position(4, 1)):
        world, _ = world.create_entity(
            (*worker_components(position, charge=24), RADIO.make(Radio(3)))
        )
    return world


def simulation(world: RulesWorld) -> Simulation[RulesWorld, PreparedTick]:
    registry = make_registry()
    return Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )


def send(sender: int, recipient: int, payload: object = "hello") -> ActionIntent:
    return ActionIntent(sender, "transmit", Transmit(recipient, encode_radio_payload(payload)))


def step(
    sim: Simulation[RulesWorld, PreparedTick], *intents: ActionIntent
) -> TickResult[RulesWorld]:
    return sim.step((make_registry().prepare(sim.world, intents),))


TRACE = (
    (send(1, 2, {"report": "first"}), ActionIntent(1, "move", Move(0, 1))),
    (send(2, 1, {"ack": "first"}),),
    (send(1, 2, {"report": "second"}), ActionIntent(2, "move", Move(1, 0))),
    (send(1, 2, {"report": "out of range"}),),
    (),
    (),
)


@pytest.mark.parametrize("seed", [0, 11, -17])
def test_accepted_trace_replays_pending_delivery_expiry_movement_events_and_rng(seed: int) -> None:
    registry = make_registry()
    original = Simulation(
        connected_world(),
        seed=seed,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    initial = original.snapshot()
    batches, results = [], []
    for intents in TRACE:
        batch = registry.prepare(original.world, intents)
        batches.append(batch)
        results.append(original.step((batch,)))
    replay = Simulation.from_snapshot(
        initial, ruleset_version=registry.version, transition=registry.transition
    )
    assert [replay.step((batch,)) for batch in batches] == results
    assert replay.snapshot() == original.snapshot()
    assert original.snapshot().random_state == initial.random_state
    assert [len(result.world.data.pending_messages) for result in results] == [1, 1, 1, 0, 0, 0]
    assert [len(result.world.data.received_messages) for result in results] == [0, 1, 1, 1, 0, 0]
    assert [
        message.payload_json
        for result in results
        for message in result.world.data.received_messages
    ] == ['{"report":"first"}', '{"ack":"first"}', '{"report":"second"}']


@pytest.mark.parametrize("checkpoint_tick", [1, 2, 3, 4])
def test_snapshot_continuation_retains_pending_and_received_envelopes(checkpoint_tick: int) -> None:
    registry = make_registry()
    original = simulation(connected_world())
    for intents in TRACE[:checkpoint_tick]:
        step(original, *intents)
    saved = original.snapshot()
    restored = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork = Simulation.from_snapshot(
        saved, ruleset_version=registry.version, transition=registry.transition
    )
    fork.step()
    assert saved.world.data.received_messages != fork.world.data.received_messages
    for intents in TRACE[checkpoint_tick:]:
        batch = registry.prepare(original.world, intents)
        assert original.step((batch,)) == restored.step((batch,))
    assert original.snapshot() == restored.snapshot()
    assert saved.world.tick == checkpoint_tick
    assert saved.world.data.received_messages or saved.world.data.pending_messages


def test_prepared_inputs_include_mailboxes_and_reject_a_different_starting_cohort() -> None:
    registry = make_registry()
    sim = simulation(connected_world())
    step(sim, send(1, 2))
    before = sim.snapshot()
    prepared = registry.prepare(sim.world, ())
    other_world = replace(before.world.data, pending_messages=())
    fork = Simulation.from_snapshot(
        replace(before, world=WorldState(before.world.tick, other_world)),
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    with pytest.raises(ValueError, match="starting world"):
        fork.step((prepared,))
    assert fork.world.data.pending_messages == ()
    assert sim.snapshot() == before


@pytest.mark.parametrize("failure", ["effect", "transport_invariant"])
def test_failed_tick_rolls_back_message_delivery_expiry_new_sends_physical_effects_and_rng(
    failure: str,
) -> None:
    def probe(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        return ActionEffect(world, (Event("probe", (("sample", rng.randrange(1000)),)),))

    def fail(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        assert world.entities[0].get_component(POSITION) == Position(1, 2)
        assert world.pending_messages[0].sent_tick == 1
        assert world.received_messages[0].sent_tick == 0
        rng.randrange(1000)
        raise RuntimeError("failed trusted effect")

    radios = make_registry()

    def check_transport(world: RulesWorld) -> None:
        radios.validate_world(world)
        if world.received_messages and world.received_messages[0].sent_tick == 1:
            assert world.entities[0].get_component(POSITION) == Position(1, 2)
            assert world.pending_messages[0].sent_tick == 2
            raise RuntimeError("failed final transport invariant")

    registry = replace(
        radios,
        actions=(
            *radios.actions,
            ActionDefinition("probe", type(None), probe),
            ActionDefinition("fail", type(None), fail),
        ),
    )
    world = connected_world()
    world, _ = world.create_entity()
    world, _ = world.create_entity()
    original = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    for startup_intents in ((send(1, 2),), (send(2, 1),)):
        original.step((registry.prepare(original.world, startup_intents),))
    before = original.snapshot()
    broken = registry if failure == "effect" else replace(registry, validate_world=check_transport)
    failing = Simulation.from_snapshot(
        before, ruleset_version=broken.version, transition=broken.transition
    )
    prefix = (ActionIntent(1, "move", Move(0, 1)), send(1, 2), ActionIntent(3, "probe"))
    intents = (*prefix, ActionIntent(4, "fail")) if failure == "effect" else prefix
    prepared = broken.prepare(failing.world, intents)
    with pytest.raises(RuntimeError, match="failed"):
        failing.step((prepared,))
    assert failing.snapshot() == before
    repaired = Simulation.from_snapshot(
        failing.snapshot(), ruleset_version=registry.version, transition=registry.transition
    )
    retry = registry.prepare(original.world, prefix)
    assert repaired.step((retry,)) == original.step((retry,))
    assert repaired.snapshot() == original.snapshot()
    assert repaired.snapshot().random_state != before.random_state
    assert repaired.world.data.pending_messages[0].sent_tick == 2
    assert repaired.world.data.received_messages[0].sent_tick == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"sender": True},
        {"sender": 0},
        {"recipient": 1},
        {"recipient": 0},
        {"sent_tick": -1},
        {"sent_tick": True},
        {"delivery_tick": 1},
        {"delivery_tick": 3.0},
        {"payload_json": "not JSON"},
        {"payload_json": " null "},
        {"payload_json": None},
    ],
)
def test_envelope_invariants(changes: dict[str, object]) -> None:
    envelope = RadioMessage(1, 2, 0, 2, "null")
    with pytest.raises((TypeError, ValueError)):
        replace(envelope, **changes)  # type: ignore[arg-type]


def test_world_mailboxes_require_immutable_unique_single_tick_cohorts() -> None:
    message = RadioMessage(1, 2, 0, 2, "null")
    world = connected_world()
    with pytest.raises(TypeError, match="tuple"):
        replace(world, pending_messages=[message])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="RadioMessage"):
        replace(world, received_messages=(None,))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="duplicate"):
        replace(world, pending_messages=(message, message))
    with pytest.raises(ValueError, match="one delivery cohort"):
        replace(world, pending_messages=(message, RadioMessage(2, 1, 1, 3, "null")))
    with pytest.raises(ValueError, match="follow"):
        replace(world, pending_messages=(message,), received_messages=(message,))


@pytest.mark.parametrize("field", ["pending_messages", "received_messages"])
def test_mailbox_timestamps_are_checked_before_prepare_and_resolution(field: str) -> None:
    registry = make_registry()
    messages = (RadioMessage(1, 2, 0, 2, "null"),)
    world = (
        replace(connected_world(), pending_messages=messages)
        if field == "pending_messages"
        else replace(connected_world(), received_messages=messages)
    )
    sim = simulation(world)
    before = sim.snapshot()
    with pytest.raises(ValueError, match="messages must"):
        registry.prepare(sim.world, ())
    with pytest.raises(ValueError, match="messages must"):
        sim.step()
    assert sim.snapshot() == before


def test_radio_trace_is_stable_across_process_hash_and_registration_orders() -> None:
    script = """
from dataclasses import replace
from axium_engine import Simulation
from axium_rules import ActionIntent, RulesWorld
from axium_rules.radio import RADIO, Radio, Transmit, make_registry
from axium_rules.resources import worker_components
from axium_rules.spatial import Move, Position
from axium_rules.terrain import GridTerrain
registry = make_registry()
registry = replace(registry, components=tuple(set(registry.components)),
                   actions=tuple(set(registry.actions)))
world = RulesWorld(terrain=GridTerrain(7, (True,) * 49))
for position in (Position(1, 1), Position(4, 1)):
    components = (*worker_components(position, charge=24), RADIO.make(Radio(3)))
    world, _ = world.create_entity(tuple(set(components)))
sim = Simulation(world, seed=11, ruleset_version=registry.version, transition=registry.transition)
for intents in (
    (ActionIntent(1, 'transmit', Transmit(2, '"hello"')), ActionIntent(1, 'move', Move(0, 1))),
    (ActionIntent(2, 'transmit', Transmit(1, '"reply"')),),
    (),
    (),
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
