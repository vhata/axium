"""Explicit authority projections and proposals for the resource loop."""

from dataclasses import replace
from random import Random

import pytest

from axium_engine import Simulation, WorldState
from axium_protocol import (
    PROTOCOL_VERSION,
    Action,
    Observation,
    Request,
    decode_request,
    encode_request,
)
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionOutcome,
    ComponentType,
    Entity,
    PreparedTick,
    RulesWorld,
)
from axium_rules.controller import (
    bind_actions,
    check_controller_registry,
    controller_capabilities,
    observe,
)
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    EXTRACTOR,
    FABRICATOR,
    STORAGE,
    Battery,
    Cargo,
    Charger,
    Deposit,
    Extractor,
    Fabricator,
    Storage,
    make_registry,
)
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
    world, _ = world.create_entity(
        (
            POSITION.make(Position(0, 0)),
            NONBLOCKING.make(Nonblocking()),
            STORAGE.make(Storage(8, 20)),
            CHARGER.make(Charger(8)),
            FABRICATOR.make(Fabricator()),
            CAMERA.make(Camera(6)),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(0, 0)),
            WALKING.make(Walking()),
            CAMERA.make(Camera(6)),
            BATTERY.make(Battery(12, 24)),
            CARGO.make(Cargo(2, 4)),
            EXTRACTOR.make(Extractor()),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(1, 0)),
            NONBLOCKING.make(Nonblocking()),
            DEPOSIT.make(Deposit(5)),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(4, 0)),
            NONBLOCKING.make(Nonblocking()),
            STORAGE.make(Storage(17, 20)),
            CHARGER.make(Charger(99)),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(4, 1)),
            NONBLOCKING.make(Nonblocking()),
            DEPOSIT.make(Deposit(9)),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(4, 4)),
            BATTERY.make(Battery(99, 100)),
            CARGO.make(Cargo(19, 20)),
        )
    )
    make_registry().check_world(world)
    return world


def request(world: WorldState[RulesWorld], actor: int = 2) -> Request:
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


def test_camera_services_are_public_but_quantities_require_local_hardware() -> None:
    world = scenario()
    incoming = request(WorldState(0, world))
    observation = incoming["observation"]
    assert observation["battery"] == {"charge": 12, "capacity": 24}
    assert observation["cargo"] == {"amount": 2, "capacity": 4}
    assert "storage" not in observation
    assert observation["nearby"] == [
        {
            "entity_id": 1,
            "position": {"x": 0, "y": 0},
            "storage": {"amount": 8, "capacity": 20},
            "charger": {"rate": 8},
        },
        {"entity_id": 3, "position": {"x": 1, "y": 0}, "deposit": {"amount": 5}},
    ]
    assert observation["camera"]["entities"] == [
        {
            "entity_id": 1,
            "position": {"x": 0, "y": 0},
            "blocking": False,
            "services": ["charging", "manufacturing", "storage"],
            "hardware": [
                {"component": "camera", "integrity": 1, "maximum": 1, "functional": True},
            ],
        },
        {"entity_id": 3, "position": {"x": 1, "y": 0}, "blocking": False, "services": ["deposit"]},
        {
            "entity_id": 4,
            "position": {"x": 4, "y": 0},
            "blocking": False,
            "services": ["charging", "storage"],
        },
        {"entity_id": 5, "position": {"x": 4, "y": 1}, "blocking": False, "services": ["deposit"]},
        {"entity_id": 6, "position": {"x": 4, "y": 4}},
    ]
    assert decode_request(encode_request(incoming)) == incoming
    base_view = request(WorldState(0, world), 1)["observation"]
    assert base_view["storage"] == {"amount": 8, "capacity": 20}
    assert "nearby" not in base_view and "cargo" not in base_view and "battery" not in base_view


def test_remote_balances_and_other_own_state_never_change_complete_wire_view() -> None:
    world = scenario()
    before = encode_request(request(WorldState(0, world)))
    changed = world.replace_component(4, STORAGE.make(Storage(0, 900)))
    changed = changed.replace_component(4, CHARGER.make(Charger(1)))
    changed = changed.replace_component(5, DEPOSIT.make(Deposit(0)))
    changed = changed.replace_component(6, BATTERY.make(Battery(0, 1)))
    changed = changed.replace_component(6, CARGO.make(Cargo(0, 1)))
    assert encode_request(request(WorldState(0, changed))) == before
    hidden = ComponentType("private", str, ("admin.inspect",))
    changed = changed.attach_component(2, hidden.make("secret instance detail"))
    assert encode_request(request(WorldState(0, changed))) == before


def test_concealed_service_fixtures_do_not_change_the_observation() -> None:
    world = replace(
        scenario(),
        terrain=GridTerrain(7, tuple(x != 2 for _ in range(7) for x in range(7))),
    )
    before = encode_request(request(WorldState(0, world)))
    assert [
        entity["entity_id"] for entity in observe(WorldState(0, world), 2)["camera"]["entities"]
    ] == [1, 3]
    changed = replace(world, entities=tuple(entity for entity in world.entities if entity.id < 4))
    assert encode_request(request(WorldState(0, changed))) == before


@pytest.mark.parametrize(("name", "target"), [("extract", 5), ("deliver", 4), ("charge", 4)])
def test_remote_resource_mutations_do_not_change_rejected_outcomes(name: str, target: int) -> None:
    registry = make_registry()
    world = scenario()
    changed = world.replace_component(4, STORAGE.make(Storage(0, 1)))
    changed = changed.replace_component(4, CHARGER.make(Charger(1)))
    changed = changed.replace_component(5, DEPOSIT.make(Deposit(0)))
    outputs = []
    for state in (world, changed):
        simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
            state, seed=11, ruleset_version=registry.version, transition=registry.transition
        )
        proposal: Action = {"action": name, "arguments": {"target": target}}
        if name == "deliver":
            proposal["arguments"]["amount"] = 1
        bound = bind_actions(registry, 2, (proposal,))
        result = simulation.step((registry.prepare(simulation.world, bound),))
        assert result.world.data == state
        outgoing = request(result.world)
        outgoing["observation"] = observe(result.world, 2, result.events)
        outputs.append(encode_request(outgoing))
    assert outputs[0] == outputs[1]


def test_no_camera_has_only_permitted_local_interactions_and_hardware_removal_hides_them() -> None:
    world = scenario().remove_component(2, CAMERA.key)
    view = request(WorldState(0, world))["observation"]
    assert "camera" not in view and [entry["entity_id"] for entry in view["nearby"]] == [1, 3]
    world = world.remove_component(2, EXTRACTOR.key).remove_component(2, CARGO.key)
    incoming = request(WorldState(0, world))
    assert incoming["capabilities"] == ["grid.move", "resource.charge"]
    assert incoming["observation"]["nearby"] == [
        {"entity_id": 1, "position": {"x": 0, "y": 0}, "charger": {"rate": 8}}
    ]
    world = world.remove_component(2, BATTERY.key)
    incoming = request(WorldState(0, world))
    own_state: Observation = {
        "position": {"x": 0, "y": 0},
        "previous_outcomes": [],
        "hardware": [
            {"component": "position", "integrity": 1, "maximum": 1, "functional": True},
            {"component": "walking", "integrity": 1, "maximum": 1, "functional": True},
        ],
    }
    assert incoming["observation"] == own_state
    assert decode_request(encode_request(incoming)) == incoming


def test_projection_has_no_mutable_resource_aliases_and_needs_position_for_contacts() -> None:
    world = scenario()
    before = encode_request(request(WorldState(0, world)))
    view = request(WorldState(0, world))["observation"]
    view["battery"]["charge"] = 999
    view["cargo"]["amount"] = 999
    view["nearby"][0]["storage"]["amount"] = 999
    view["camera"]["entities"][0]["services"].clear()
    assert encode_request(request(WorldState(0, world))) == before
    world = world.remove_component(2, POSITION.key)
    incoming = request(WorldState(0, world))
    assert "nearby" not in incoming["observation"] and "camera" not in incoming["observation"]
    assert incoming["observation"]["battery"]["charge"] == 12
    encode_request(incoming)


@pytest.mark.parametrize("name", ["extract", "deliver", "charge"])
def test_remote_absent_self_and_wrong_type_targets_have_identical_public_outcomes(
    name: str,
) -> None:
    registry = make_registry()
    outputs = []
    targets = (4, 5, 6, 999, 2, 1 if name == "extract" else 3)
    for target in targets:
        world = scenario()
        simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
            world, seed=11, ruleset_version=registry.version, transition=registry.transition
        )
        proposal: Action = {"action": name, "arguments": {"target": target}}
        if name == "deliver":
            proposal["arguments"]["amount"] = 1
        bound = bind_actions(registry, 2, (proposal,))
        assert bound[0].actor == 2
        result = simulation.step((registry.prepare(simulation.world, bound),))
        assert result.world.data == world
        outgoing = request(result.world)
        outgoing["observation"] = observe(result.world, 2, result.events)
        outputs.append(encode_request(outgoing))
        assert outgoing["observation"]["previous_outcomes"] == [
            {"index": 0, "action": name, "status": "rejected", "reason": "unavailable"}
        ]
    assert all(output == outputs[0] for output in outputs)


@pytest.mark.parametrize(
    "proposal",
    [
        {"action": "extract", "arguments": {"target": 3, "actor": 1}},
        {"action": "extract", "arguments": {"target": True}},
        {"action": "extract", "arguments": {"target": 3.0}},
        {"action": "deliver", "arguments": {"target": 1, "amount": 1, "entity_id": 1}},
        {"action": "deliver", "arguments": {"target": 1, "amount": True}},
        {"action": "charge", "arguments": {"target": 1, "amount": 99}},
        {"action": "manufacture", "arguments": {"dx": 1, "dy": 0, "recipe": "admin"}},
    ],
)
def test_resource_argument_conversion_is_explicit_and_cannot_redirect_actor(
    proposal: Action,
) -> None:
    registry = make_registry()
    start = WorldState(0, scenario())
    bound = bind_actions(registry, 2, (proposal,))
    assert bound[0].actor == 2 and bound[0].arguments is None
    batch = registry.prepare(start, bound)
    assert isinstance(batch.entries[0], ActionOutcome)
    assert batch.entries[0].reason == "invalid_arguments"


def test_empty_battery_keeps_charging_capability_and_manufacturing_stays_authorized() -> None:
    registry = make_registry()
    world = scenario().replace_component(2, BATTERY.make(Battery(0, 24)))
    incoming = request(WorldState(0, world))
    assert "resource.charge" in incoming["capabilities"]
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    actions: tuple[Action, ...] = ({"action": "charge", "arguments": {"target": 1}},)
    result = simulation.step(
        (registry.prepare(simulation.world, bind_actions(registry, 2, actions)),)
    )
    assert observe(result.world, 2)["battery"] == {"charge": 8, "capacity": 24}
    manufacture: tuple[Action, ...] = ({"action": "manufacture", "arguments": {"dx": 0, "dy": 1}},)
    batch = registry.prepare(simulation.world, bind_actions(registry, 2, manufacture))
    assert isinstance(batch.entries[0], ActionOutcome)
    assert batch.entries[0].reason == "missing_capability"
    before_allocator = simulation.world.data.next_entity_id
    result = simulation.step((batch,))
    assert result.world.data.next_entity_id == before_allocator


def test_resource_registry_membership_does_not_grant_new_wire_actions() -> None:
    def admin(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        raise AssertionError("must not be called")

    registry = make_registry()
    for changed in (
        replace(
            registry, actions=(*registry.actions, ActionDefinition("admin", type(None), admin))
        ),
        replace(
            registry, actions=tuple(action for action in registry.actions if action.key != "charge")
        ),
        replace(
            registry,
            actions=tuple(
                replace(action, arguments_type=type(None)) if action.key == "extract" else action
                for action in registry.actions
            ),
        ),
    ):
        with pytest.raises(ValueError, match="explicit payload types"):
            check_controller_registry(changed)
        with pytest.raises(ValueError, match="explicit payload types"):
            bind_actions(changed, 2, ({"action": "admin", "arguments": {}},))
