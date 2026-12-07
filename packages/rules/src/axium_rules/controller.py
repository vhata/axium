"""Trusted grid-to-protocol conversion; registration alone never grants access.

These functions run in the authority, never inside a controller. Movement and
the initial resource actions have explicit wire conversions. New rules need
conversions and observation policy before this adapter can expose them.
"""

from typing import Literal

from axium_engine import TickEvent, WorldState
from axium_protocol import (
    OWN_COMPONENT_KEYS,
    VISIBLE_COMPONENT_KEYS,
    Action,
    ComponentCondition,
    NearbyEntity,
    Observation,
    Outcome,
    ProtocolError,
    decode_json,
    encode_radio_payload,
)
from axium_rules import ActionIntent, Entity, Registry, RulesWorld
from axium_rules.combat import (
    RECOVERY,
    REPAIR,
    WEAPON,
    WRECKAGE,
    Attack,
    Recover,
    RepairComponent,
)
from axium_rules.radio import RADIO, Transmit
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    EXTRACTOR,
    FABRICATOR,
    STORAGE,
    Charge,
    Deliver,
    Extract,
    Manufacture,
)
from axium_rules.sensors import camera_view
from axium_rules.spatial import CAMERA, POSITION, WALKING, Move


def controller_capabilities(entity: Entity) -> tuple[str, ...]:
    """Explicit public capabilities; arbitrary registry metadata stays trusted."""
    capabilities = []
    if entity.get_operational_component(WEAPON) is not None:
        capabilities.append("combat.attack")
    if entity.get_operational_component(RECOVERY) is not None:
        capabilities.append("combat.recover")
    if entity.get_operational_component(REPAIR) is not None:
        capabilities.append("combat.repair")
    if entity.get_operational_component(CAMERA) is not None:
        capabilities.append("grid.camera")
    if entity.get_operational_component(WALKING) is not None:
        capabilities.append("grid.move")
    if entity.get_operational_component(RADIO) is not None:
        capabilities.append("radio.transmit")
    if entity.get_operational_component(BATTERY) is not None:
        capabilities.append("resource.charge")
    if entity.get_operational_component(CARGO) is not None:
        capabilities.append("resource.deliver")
    if entity.get_operational_component(EXTRACTOR) is not None:
        capabilities.append("resource.extract")
    if entity.get_operational_component(FABRICATOR) is not None:
        capabilities.append("resource.manufacture")
    return tuple(capabilities)


def check_controller_registry(registry: Registry) -> None:
    definitions = tuple((action.key, action.arguments_type) for action in registry.actions)
    if definitions not in (
        (("move", Move),),
        (
            ("charge", Charge),
            ("deliver", Deliver),
            ("extract", Extract),
            ("manufacture", Manufacture),
            ("move", Move),
        ),
        (
            ("charge", Charge),
            ("deliver", Deliver),
            ("extract", Extract),
            ("manufacture", Manufacture),
            ("move", Move),
            ("transmit", Transmit),
        ),
        (
            ("attack", Attack),
            ("charge", Charge),
            ("deliver", Deliver),
            ("extract", Extract),
            ("manufacture", Manufacture),
            ("move", Move),
            ("recover", Recover),
            ("repair", RepairComponent),
            ("transmit", Transmit),
        ),
    ):
        raise ValueError(
            "the controller adapter requires a movement-only, resource, radio or combat registry "
            "with explicit payload types"
        )


def _hardware(entity: Entity, *, visible: bool = False) -> list[ComponentCondition]:
    allowed = VISIBLE_COMPONENT_KEYS if visible else OWN_COMPONENT_KEYS
    return [
        {
            "component": component.key,
            "integrity": component.integrity,
            "maximum": component.max_integrity,
            "functional": component.integrity > 0,
        }
        for component in entity.components
        if component.key in allowed
    ]


def _observe_resources(world: RulesWorld, entity: Entity, observation: Observation) -> None:
    battery = entity.get_operational_component(BATTERY)
    cargo = entity.get_operational_component(CARGO)
    storage = entity.get_operational_component(STORAGE)
    extractor = entity.get_operational_component(EXTRACTOR)
    recovery = entity.get_operational_component(RECOVERY)
    repair = entity.get_operational_component(REPAIR)
    if battery is not None:
        observation["battery"] = {"charge": battery.charge, "capacity": battery.capacity}
    if cargo is not None:
        observation["cargo"] = {"amount": cargo.amount, "capacity": cargo.capacity}
    if storage is not None:
        observation["storage"] = {"amount": storage.amount, "capacity": storage.capacity}
    origin = entity.get_component(POSITION)
    if origin is None:
        return
    nearby: list[NearbyEntity] = []
    for target in world.entities:
        position = target.get_component(POSITION)
        if (
            target.id == entity.id
            or position is None
            or abs(position.x - origin.x) + abs(position.y - origin.y) > 1
        ):
            continue
        contact: NearbyEntity = {
            "entity_id": target.id,
            "position": {"x": position.x, "y": position.y},
        }
        deposit = target.get_operational_component(DEPOSIT)
        target_storage = target.get_operational_component(STORAGE)
        charger = target.get_operational_component(CHARGER)
        if extractor is not None and deposit is not None:
            contact["deposit"] = {"amount": deposit.amount}
        if cargo is not None and target_storage is not None:
            contact["storage"] = {
                "amount": target_storage.amount,
                "capacity": target_storage.capacity,
            }
        if battery is not None and charger is not None:
            contact["charger"] = {"rate": charger.rate}
        wreckage = target.get_operational_component(WRECKAGE)
        if recovery is not None and cargo is not None and wreckage is not None:
            contact["recovery"] = {"amount": wreckage.amount}
        hardware = _hardware(target, visible=True)
        if repair is not None and storage is not None and hardware:
            contact["repair"] = {"hardware": hardware}
        if len(contact) > 2:
            nearby.append(contact)
    if nearby:
        observation["nearby"] = nearby


def observe(
    world: WorldState[RulesWorld],
    entity_id: int,
    previous_events: tuple[TickEvent, ...] = (),
) -> Observation:
    """Project own state and component-granted vision into fresh JSON values.

    Environmental refusals deliberately conceal whether terrain, occupancy or
    competing proposals caused failure. Indices are local to this controller;
    neither global event nor global action ordinals cross the boundary.
    """
    entity = world.data.get_entity(entity_id)
    if entity is None:
        raise ValueError("deployment entity does not exist")
    position = entity.get_component(POSITION)
    outcomes: list[Outcome] = []
    for event in previous_events:
        if event.tick != world.tick or event.event.kind != "action_outcome":
            continue
        fields = dict(event.event.fields)
        if fields.get("actor") != entity_id:
            continue
        action, status = fields["action"], fields["status"]
        if not isinstance(action, str) or not action or status not in ("applied", "rejected"):
            raise ValueError("invalid trusted action outcome")
        if status == "applied":
            outcomes.append(
                {"index": len(outcomes), "action": action, "status": "applied", "reason": None}
            )
            continue
        raw_reason = fields.get("reason")
        public_reason: Literal["blocked", "invalid_action", "unavailable"]
        if raw_reason in (
            "out_of_bounds",
            "impassable_terrain",
            "occupied",
            "destination_conflict",
        ):
            public_reason = "blocked"
        elif raw_reason in (
            "unknown_action",
            "invalid_arguments",
            "multiple_moves",
            "multiple_actions",
            "multiple_transmissions",
        ):
            public_reason = "invalid_action"
        else:
            public_reason = "unavailable"
        outcomes.append(
            {
                "index": len(outcomes),
                "action": action,
                "status": "rejected",
                "reason": public_reason,
            }
        )
    observation: Observation = {
        "position": None if position is None else {"x": position.x, "y": position.y},
        "previous_outcomes": outcomes,
    }
    hardware = _hardware(entity)
    if hardware:
        observation["hardware"] = hardware
    weapon = entity.get_operational_component(WEAPON)
    if weapon is not None:
        observation["weapon"] = {
            "range": weapon.range,
            "damage": weapon.damage,
            "energy_cost": weapon.energy_cost,
        }
    camera = camera_view(world.data, entity_id)
    if camera is not None:
        for visible in camera["entities"]:
            target = world.data.get_entity(visible["entity_id"])
            assert target is not None
            public_hardware = _hardware(target, visible=True)
            if public_hardware:
                visible["hardware"] = public_hardware
            services = visible.get("services", [])
            if target.get_operational_component(WRECKAGE) is not None:
                services.append("recovery")
            if target.get_operational_component(REPAIR) is not None:
                services.append("repair")
            if services:
                visible["services"] = sorted(services)
        observation["camera"] = camera
    _observe_resources(world.data, entity, observation)
    radio = entity.get_operational_component(RADIO)
    if radio is not None and position is not None:
        observation["radio"] = {
            "range": radio.range,
            "messages": [
                {
                    "sender": message.sender,
                    "sent_tick": message.sent_tick,
                    "payload": decode_json(message.payload_json),
                }
                for message in world.data.received_messages
                if message.recipient == entity_id and message.delivery_tick == world.tick
            ],
        }
    return observation


def bind_actions(
    registry: Registry, entity_id: int, proposals: tuple[Action, ...]
) -> tuple[ActionIntent, ...]:
    """Bind validated protocol proposals to their deployment's authoritative ID.

    Structurally valid but unknown actions or invalid action arguments remain
    proposals: the existing rules pipeline produces their rejected outcomes.
    The explicit action-set guard prevents unknown names from calling a future
    trusted action with None arguments.
    """
    check_controller_registry(registry)
    intents = []
    for proposal in proposals:
        arguments = proposal["arguments"]
        converted: (
            Move
            | Extract
            | Deliver
            | Charge
            | Manufacture
            | Transmit
            | Attack
            | Recover
            | RepairComponent
            | None
        ) = None
        name = proposal["action"]
        if name in ("move", "manufacture") and arguments.keys() == {"dx", "dy"}:
            dx, dy = arguments["dx"], arguments["dy"]
            if type(dx) is int and type(dy) is int:
                converted = Move(dx, dy) if name == "move" else Manufacture(dx, dy)
        elif name in ("extract", "charge") and arguments.keys() == {"target"}:
            target = arguments["target"]
            if type(target) is int:
                converted = Extract(target) if name == "extract" else Charge(target)
        elif name == "deliver" and arguments.keys() == {"target", "amount"}:
            target, amount = arguments["target"], arguments["amount"]
            if type(target) is int and type(amount) is int:
                converted = Deliver(target, amount)
        elif name == "transmit" and arguments.keys() == {"recipient", "payload"}:
            recipient = arguments["recipient"]
            if type(recipient) is int:
                try:
                    converted = Transmit(recipient, encode_radio_payload(arguments["payload"]))
                except ProtocolError:
                    pass
        elif name in ("attack", "repair") and arguments.keys() == {"target", "component"}:
            target, component = arguments["target"], arguments["component"]
            if type(target) is int and type(component) is str:
                converted = (
                    Attack(target, component)
                    if name == "attack"
                    else RepairComponent(target, component)
                )
        elif name == "recover" and arguments.keys() == {"target", "amount"}:
            target, amount = arguments["target"], arguments["amount"]
            if type(target) is int and type(amount) is int:
                converted = Recover(target, amount)
        intents.append(ActionIntent(entity_id, name, converted))
    return tuple(intents)
