"""Combat projections reveal permitted hardware, never hidden target state."""

from dataclasses import replace

import pytest

from axium_engine import Simulation, WorldState
from axium_protocol import (
    PROTOCOL_VERSION,
    Action,
    JsonValue,
    Request,
    decode_request,
    encode_request,
)
from axium_rules import Component, PreparedTick, RulesWorld
from axium_rules.combat import (
    RECOVERY,
    REPAIR,
    STRUCTURE,
    WEAPON,
    WRECKAGE,
    Recovery,
    Repair,
    Structure,
    Weapon,
    Wreckage,
    make_registry,
)
from axium_rules.controller import bind_actions, controller_capabilities, observe
from axium_rules.radio import RADIO, Radio
from axium_rules.resources import BATTERY, CARGO, STORAGE, Battery, Cargo, Storage
from axium_rules.spatial import (
    CAMERA,
    NONBLOCKING,
    POSITION,
    WALKING,
    Camera,
    Nonblocking,
    Position,
    Walking,
)
from axium_rules.terrain import GridTerrain


def scenario() -> RulesWorld:
    world = RulesWorld(terrain=GridTerrain(7, (True,) * 49))
    for position in (Position(1, 1), Position(2, 1)):
        world, _ = world.create_entity(
            (
                POSITION.make(position),
                WALKING.make(Walking()),
                CAMERA.make(Camera(2)),
                RADIO.make(Radio(5)),
                BATTERY.make(Battery(20, 20)),
                CARGO.make(Cargo(2, 8)),
                WEAPON.make(Weapon(2)),
                STRUCTURE.make(Structure(), integrity=3, max_integrity=3),
                RECOVERY.make(Recovery()),
            )
        )
    return world


def request(world: WorldState[RulesWorld], actor: int = 1) -> Request:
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
        world, seed=17, ruleset_version=registry.version, transition=registry.transition
    )


@pytest.mark.parametrize(
    ("key", "capability", "field"),
    [
        ("walking", "grid.move", None),
        ("camera", "grid.camera", "camera"),
        ("radio", "radio.transmit", "radio"),
        ("weapon", "combat.attack", "weapon"),
        ("battery", "resource.charge", "battery"),
        ("cargo", "resource.deliver", "cargo"),
    ],
)
def test_failed_hardware_remains_installed_but_loses_capability_and_view(
    key: str,
    capability: str,
    field: str | None,
) -> None:
    world = scenario().set_integrity(1, key, 0)
    incoming = request(WorldState(0, world))
    assert capability not in incoming["capabilities"]
    condition = next(
        item for item in incoming["observation"]["hardware"] if item["component"] == key
    )
    assert condition == {"component": key, "integrity": 0, "maximum": 1, "functional": False}
    if field is not None:
        assert field not in incoming["observation"]
    assert decode_request(encode_request(incoming)) == incoming


def test_camera_reports_only_the_fixed_identifiable_hardware_set() -> None:
    world = scenario().attach_component(2, Component("private", "secret"))
    incoming = request(WorldState(0, world))
    target = incoming["observation"]["camera"]["entities"][0]
    assert {item["component"] for item in target["hardware"]} == {
        "camera",
        "radio",
        "structure",
        "walking",
        "weapon",
    }
    assert "secret" not in str(incoming)
    assert "cargo" not in target and "battery" not in target
    assert decode_request(encode_request(incoming)) == incoming


def test_hidden_target_conditions_and_existence_cannot_be_probed() -> None:
    world = scenario().replace_component(2, POSITION.make(Position(6, 6)))
    variants = (
        world,
        world.set_integrity(2, "weapon", 0),
        world.remove_component(2, "weapon"),
        replace(world, entities=(world.entities[0],)),
    )
    registry = make_registry()
    records = []
    for variant in variants:
        sim = simulation(variant)
        proposals: tuple[Action, ...] = (
            {"action": "attack", "arguments": {"target": 2, "component": "weapon"}},
            {"action": "move", "arguments": {"dx": 0, "dy": 1}},
        )
        result = sim.step((registry.prepare(sim.world, bind_actions(registry, 1, proposals)),))
        incoming = request(result.world)
        incoming["observation"] = observe(result.world, 1, result.events)
        records.append(encode_request(incoming))
        assert incoming["observation"]["previous_outcomes"] == [
            {"index": 0, "action": "attack", "status": "rejected", "reason": "unavailable"},
            {"index": 1, "action": "move", "status": "applied", "reason": None},
        ]
    assert all(record == records[0] for record in records)


@pytest.mark.parametrize("component", ["private", "cargo", "battery", "software", "memory"])
def test_guessing_nonpublic_target_components_gives_no_detailed_result(component: str) -> None:
    registry = make_registry()
    sim = simulation(scenario())
    proposal: Action = {"action": "attack", "arguments": {"target": 2, "component": component}}
    result = sim.step((registry.prepare(sim.world, bind_actions(registry, 1, (proposal,))),))
    outcomes = observe(result.world, 1, result.events)["previous_outcomes"]
    assert outcomes == [
        {"index": 0, "action": "attack", "status": "rejected", "reason": "unavailable"}
    ]
    assert result.world.data == sim.world.data == scenario()


def test_attack_damage_is_visible_as_condition_not_a_private_diagnostic_feed() -> None:
    registry = make_registry()
    sim = simulation(scenario())
    proposal: Action = {"action": "attack", "arguments": {"target": 2, "component": "radio"}}
    result = sim.step((registry.prepare(sim.world, bind_actions(registry, 1, (proposal,))),))
    incoming = request(result.world)
    incoming["observation"] = observe(result.world, 1, result.events)
    assert incoming["observation"]["previous_outcomes"] == [
        {"index": 0, "action": "attack", "status": "applied", "reason": None},
    ]
    target = incoming["observation"]["camera"]["entities"][0]
    radio = next(item for item in target["hardware"] if item["component"] == "radio")
    assert not radio["functional"]
    assert "radio" not in request(result.world, 2)["observation"]
    assert decode_request(encode_request(incoming)) == incoming


def service_scenario() -> RulesWorld:
    world, _ = scenario().create_entity(
        (
            POSITION.make(Position(1, 0)),
            NONBLOCKING.make(Nonblocking()),
            STORAGE.make(Storage(3, 10)),
            REPAIR.make(Repair()),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(1, 2)),
            NONBLOCKING.make(Nonblocking()),
            WRECKAGE.make(Wreckage(7)),
        )
    )
    return world


def test_wire_repair_and_recovery_apply_to_the_named_targets() -> None:
    registry = make_registry()
    sim = simulation(service_scenario().set_integrity(1, RADIO.key, 0))
    repair: Action = {"action": "repair", "arguments": {"target": 1, "component": "radio"}}
    recover: Action = {"action": "recover", "arguments": {"target": 4, "amount": 3}}
    intents = bind_actions(registry, 3, (repair,)) + bind_actions(registry, 1, (recover,))
    result = sim.step((registry.prepare(sim.world, intents),))
    worker, _, base, wreck = result.world.data.entities
    assert worker.get_operational_component(RADIO) == Radio(5)
    assert base.get_component(STORAGE) == Storage(2, 10)
    assert worker.get_component(CARGO) == Cargo(5, 8)
    assert wreck.get_component(WRECKAGE) == Wreckage(4)


@pytest.mark.parametrize(
    ("actor", "action", "arguments", "reason"),
    [
        (1, "attack", {"target": 1, "component": "radio"}, "unavailable"),
        (3, "repair", {"target": 1, "component": "radio"}, "unavailable"),
        (3, "repair", {"target": 2, "component": "radio"}, "unavailable"),
        (1, "attack", {"target": 0, "component": "radio"}, "invalid_action"),
        (1, "attack", {"target": 2, "component": 0}, "invalid_action"),
        (3, "repair", {"target": True, "component": "radio"}, "invalid_action"),
        (3, "repair", {"target": 1, "component": 0}, "invalid_action"),
        (1, "recover", {"target": 4, "amount": 0}, "invalid_action"),
        (1, "recover", {"target": 4, "amount": True}, "invalid_action"),
        (1, "recover", {"target": 4}, "invalid_action"),
        (1, "recover", {"target": 4, "amount": 1, "actor": 2}, "invalid_action"),
    ],
)
def test_wire_combat_refusals_leave_the_world_unchanged(
    actor: int, action: str, arguments: dict[str, JsonValue], reason: str
) -> None:
    proposal: Action = {"action": action, "arguments": arguments}
    # Radio 1 is at maximum within reach of base 3. Radio 2 needs repair but is diagonal.
    initial = service_scenario().set_integrity(2, RADIO.key, 0)
    registry = make_registry()
    sim = simulation(initial)
    intents = bind_actions(registry, actor, (proposal,))
    assert intents[0].actor == actor
    result = sim.step((registry.prepare(sim.world, intents),))
    assert result.world.data == initial
    assert observe(result.world, actor, result.events)["previous_outcomes"] == [
        {"index": 0, "action": action, "status": "rejected", "reason": reason}
    ]


def test_recovery_contacts_require_operational_hardware_and_local_reach() -> None:
    world = scenario()
    world, wreck = world.create_entity(
        (
            POSITION.make(Position(1, 2)),
            NONBLOCKING.make(Nonblocking()),
            WRECKAGE.make(Wreckage(7)),
        )
    )
    incoming = request(WorldState(0, world))
    contact = next(item for item in incoming["observation"]["nearby"] if item["entity_id"] == wreck)
    assert contact["recovery"] == {"amount": 7}
    assert decode_request(encode_request(incoming)) == incoming
    for variant in (
        world.set_integrity(1, "recovery", 0),
        world.set_integrity(1, "cargo", 0),
        world.replace_component(wreck, POSITION.make(Position(1, 3))),
    ):
        assert all(
            "recovery" not in item
            for item in request(WorldState(0, variant))["observation"].get("nearby", [])
        )
    visible = next(
        item for item in incoming["observation"]["camera"]["entities"] if item["entity_id"] == wreck
    )
    assert visible["services"] == ["recovery"]
    assert "amount" not in visible


def test_base_repair_contacts_are_local_and_disclose_only_public_hardware() -> None:
    world = scenario()
    world, base = world.create_entity(
        (
            POSITION.make(Position(1, 0)),
            NONBLOCKING.make(Nonblocking()),
            STORAGE.make(Storage(3, 10)),
            REPAIR.make(Repair()),
        )
    )
    incoming = request(WorldState(0, world), base)
    assert "camera" not in incoming["observation"]
    contacts = incoming["observation"]["nearby"]
    assert [item["entity_id"] for item in contacts] == [1]
    assert {item["component"] for item in contacts[0]["repair"]["hardware"]} == {
        "camera",
        "radio",
        "structure",
        "walking",
        "weapon",
    }
    assert decode_request(encode_request(incoming)) == incoming
    assert (
        "nearby"
        not in request(WorldState(0, world.set_integrity(base, "repair", 0)), base)["observation"]
    )
