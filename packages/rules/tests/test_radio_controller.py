"""Radio authority conversion cannot grant sender spoofing or remote queries."""

from dataclasses import replace
from random import Random
from typing import cast

import pytest

from axium_engine import Simulation, WorldState
from axium_protocol import (
    MAX_SAFE_INTEGER,
    PROTOCOL_VERSION,
    Action,
    JsonValue,
    Request,
    decode_request,
    encode_json,
    encode_request,
)
from axium_rules import ActionDefinition, ActionEffect, Entity, PreparedTick, RulesWorld
from axium_rules.controller import (
    bind_actions,
    check_controller_registry,
    controller_capabilities,
    observe,
)
from axium_rules.radio import RADIO, Radio, make_registry
from axium_rules.spatial import CAMERA, POSITION, Camera, Position
from axium_rules.terrain import GridTerrain


def scenario() -> RulesWorld:
    world = RulesWorld(terrain=GridTerrain(7, (True,) * 49))
    for position in (Position(0, 0), Position(1, 1), Position(2, 0), Position(6, 6)):
        world, _ = world.create_entity((POSITION.make(position), RADIO.make(Radio(2))))
    world, _ = world.create_entity((POSITION.make(Position(1, 0)),))
    make_registry().check_world(world)
    return world


def request(world: WorldState[RulesWorld], actor: int) -> Request:
    entity = world.data.get_entity(actor)
    assert entity is not None
    return {
        "protocol_version": PROTOCOL_VERSION,
        "tick": world.tick,
        "entity_id": actor,
        "observation": observe(world, actor),
        "capabilities": list(controller_capabilities(entity)),
        "memory": None,
    }


def simulation(world: RulesWorld) -> Simulation[RulesWorld, PreparedTick]:
    registry = make_registry()
    return Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )


def send(recipient: int, payload: JsonValue = None) -> Action:
    return {"action": "transmit", "arguments": {"recipient": recipient, "payload": payload}}


def test_only_own_radio_hardware_and_received_messages_are_projected() -> None:
    registry = make_registry()
    sim = simulation(scenario())
    for actor in range(1, 5):
        incoming = request(sim.world, actor)
        assert incoming["observation"]["radio"] == {"range": 2, "messages": []}
        assert incoming["capabilities"] == ["radio.transmit"]
        assert decode_request(encode_request(incoming)) == incoming
    assert "radio" not in request(sim.world, 5)["observation"]
    intents = (
        *bind_actions(registry, 3, (send(2, "first"),)),
        *bind_actions(registry, 1, (send(2, {"sender": 4}),)),
    )
    first = sim.step((registry.prepare(sim.world, intents),))
    assert first.world.data.pending_messages
    assert all(
        request(sim.world, actor)["observation"]["radio"]["messages"] == [] for actor in range(1, 5)
    )
    sim.step(())
    expected = [
        {"sender": 3, "sent_tick": 0, "payload": "first"},
        {"sender": 1, "sent_tick": 0, "payload": {"sender": 4}},
    ]
    received = request(sim.world, 2)
    assert received["observation"]["radio"]["messages"] == expected
    assert decode_request(encode_request(received)) == received
    for actor in (1, 3, 4):
        assert request(sim.world, actor)["observation"]["radio"]["messages"] == []
    # Message payload is fresh JSON, never an alias into a snapshot or another view.
    cast(dict[str, JsonValue], received["observation"]["radio"]["messages"][1]["payload"])[
        "sender"
    ] = 99
    assert request(sim.world, 2)["observation"]["radio"]["messages"] == expected
    sim.step(())
    assert request(sim.world, 2)["observation"]["radio"]["messages"] == []


def test_sender_views_do_not_distinguish_remote_existence_hardware_or_reception() -> None:
    registry = make_registry()
    world = scenario()
    variants = (
        world,
        world.remove_component(2, RADIO.key),
        world.replace_component(2, POSITION.make(Position(5, 5))),
        replace(world, entities=tuple(entity for entity in world.entities if entity.id != 2)),
    )
    outputs = []
    for variant in variants:
        sim = simulation(variant)
        bound = bind_actions(registry, 1, (send(2, "probe"),))
        result = sim.step((registry.prepare(sim.world, bound),))
        incoming = request(result.world, 1)
        incoming["observation"] = observe(result.world, 1, result.events)
        outputs.append(encode_request(incoming))
        assert incoming["observation"]["previous_outcomes"] == [
            {"index": 0, "action": "transmit", "status": "applied", "reason": None}
        ]
    assert len(set(outputs)) == 1
    # Duplicate local sends cannot disclose whether either addressed recipient exists.
    for target in (1, 2, 4, 5, 999):
        sim = simulation(world)
        result = sim.step(
            (registry.prepare(sim.world, bind_actions(registry, 1, (send(target), send(3)))),)
        )
        assert observe(result.world, 1, result.events)["previous_outcomes"] == [
            {"index": index, "action": "transmit", "status": "rejected", "reason": "invalid_action"}
            for index in range(2)
        ]
        assert not result.world.data.pending_messages


@pytest.mark.parametrize("recipient", [1, 4, 5, 999])
def test_self_remote_missing_and_unsuitable_receivers_are_silent_drops(recipient: int) -> None:
    registry = make_registry()
    sim = simulation(scenario())
    result = sim.step((registry.prepare(sim.world, bind_actions(registry, 1, (send(recipient),))),))
    assert observe(result.world, 1, result.events)["previous_outcomes"] == [
        {"index": 0, "action": "transmit", "status": "applied", "reason": None}
    ]
    assert not result.world.data.pending_messages


@pytest.mark.parametrize(
    "arguments",
    [
        {"recipient": 2, "payload": None, "sender": 4},
        {"recipient": 2, "payload": None, "actor": 4},
        {"recipient": 2, "payload": None, "entity_id": 4},
        {"recipient": True, "payload": None},
        {"recipient": 2.0, "payload": None},
        {"recipient": 0, "payload": None},
        {"recipient": MAX_SAFE_INTEGER + 1, "payload": None},
        {"recipient": 2},
        {"payload": None},
        {"recipient": 2, "payload": "x" * 1023},
        {"recipient": 2, "payload": [[[[[[[[[None]]]]]]]]]},
    ],
)
def test_malformed_transmissions_cannot_spoof_sender_or_consume_valid_allowance(
    arguments: dict[str, JsonValue],
) -> None:
    registry = make_registry()
    sim = simulation(scenario())
    proposals: tuple[Action, ...] = (
        {"action": "transmit", "arguments": arguments},
        send(2, "good"),
    )
    bound = bind_actions(registry, 1, proposals)
    assert all(intent.actor == 1 for intent in bound)
    result = sim.step((registry.prepare(sim.world, bound),))
    assert observe(result.world, 1, result.events)["previous_outcomes"] == [
        {"index": 0, "action": "transmit", "status": "rejected", "reason": "invalid_action"},
        {"index": 1, "action": "transmit", "status": "applied", "reason": None},
    ]
    sim.step(())
    assert request(sim.world, 2)["observation"]["radio"]["messages"] == [
        {"sender": 1, "sent_tick": 0, "payload": "good"}
    ]


def test_missing_local_hardware_or_position_cannot_transmit_and_hides_radio_view() -> None:
    registry = make_registry()
    for component in (RADIO, POSITION):
        world = scenario().remove_component(1, component.key)
        incoming = request(WorldState(0, world), 1)
        assert "radio" not in incoming["observation"]
        assert ("radio.transmit" in incoming["capabilities"]) == (component != RADIO)
        encode_request(incoming)
        sim = simulation(world)
        result = sim.step((registry.prepare(sim.world, bind_actions(registry, 1, (send(2),))),))
        assert observe(result.world, 1, result.events)["previous_outcomes"] == [
            {"index": 0, "action": "transmit", "status": "rejected", "reason": "unavailable"}
        ]
        assert not result.world.data.pending_messages


def test_camera_identifies_radio_condition_without_advertising_range() -> None:
    world = scenario().attach_component(1, CAMERA.make(Camera(2)))
    before = encode_request(request(WorldState(0, world), 1))
    changed = world.replace_component(3, RADIO.make(Radio(999)))
    assert encode_request(request(WorldState(0, changed), 1)) == before
    visible = request(WorldState(0, world), 1)["observation"]["camera"]["entities"]
    assert visible[0]["hardware"] == [
        {"component": "radio", "integrity": 1, "maximum": 1, "functional": True},
    ]
    removed = world.remove_component(2, RADIO.key)
    assert (
        "hardware" not in request(WorldState(0, removed), 1)["observation"]["camera"]["entities"][0]
    )


def test_registry_membership_cannot_expose_an_arbitrary_action() -> None:
    def admin(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        raise AssertionError("must not be called")

    registry = make_registry()
    with pytest.raises(ValueError, match="explicit payload types"):
        check_controller_registry(
            replace(
                registry, actions=(*registry.actions, ActionDefinition("admin", type(None), admin))
            )
        )
    # Protocol observations contain no serialized authoritative queues.
    assert "pending_messages" not in encode_json(request(WorldState(0, scenario()), 1))
