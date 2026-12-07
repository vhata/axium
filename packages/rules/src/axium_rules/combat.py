"""Narrow combat-v1 rules: admitted operations, then simultaneous hardware damage.

This module owns combat policy, not a general phase framework. Component
condition is immutable rules state; the generic simulation kernel is unchanged.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from random import Random

from axium_engine import Event, Transition, WorldState
from axium_protocol import MAX_SAFE_INTEGER
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    Component,
    ComponentType,
    Entity,
    PreparedTick,
    Rejection,
    RulesWorld,
    ValidatedAction,
)
from axium_rules.radio import RADIO, RadioRegistry, _radio_conflicts
from axium_rules.radio import make_registry as make_radio_registry
from axium_rules.resources import (
    BATTERY,
    CARGO,
    DEPOSIT,
    STORAGE,
    Cargo,
    Manufacture,
    Storage,
    _energy_available,
    _manufacture,
    _nearby_target,
    _quantity,
    _spend_energy,
)
from axium_rules.sensors import camera_view
from axium_rules.spatial import NONBLOCKING, POSITION, Nonblocking


@dataclass(frozen=True)
class Structure:
    """Optional load-bearing hardware; zero integrity destroys the composition."""


@dataclass(frozen=True)
class Weapon:
    range: int
    damage: int = 1
    energy_cost: int = 2

    def __post_init__(self) -> None:
        _quantity(self.range, "weapon range", 1)
        _quantity(self.damage, "weapon damage", 1)
        _quantity(self.energy_cost, "weapon energy cost", 1)


@dataclass(frozen=True)
class Protection:
    """Explicit immunity to attack, installed on the central base by default."""


@dataclass(frozen=True)
class Recovery:
    """Hardware transferring finite nearby wreckage matter into own cargo."""


@dataclass(frozen=True)
class Repair:
    """Stationary service restoring one integrity point for one stored matter."""


@dataclass(frozen=True)
class Wreckage:
    amount: int

    def __post_init__(self) -> None:
        _quantity(self.amount, "wreckage matter")


@dataclass(frozen=True)
class Attack:
    target: int
    component: str


@dataclass(frozen=True)
class Recover:
    target: int
    amount: int = 1


@dataclass(frozen=True)
class RepairComponent:
    target: int
    component: str


STRUCTURE = ComponentType("structure", Structure)
WEAPON = ComponentType("weapon", Weapon, ("combat.attack",))
PROTECTION = ComponentType("protection", Protection)
RECOVERY = ComponentType("recovery", Recovery, ("combat.recover",))
REPAIR = ComponentType("repair", Repair, ("combat.repair",))
WRECKAGE = ComponentType("wreckage", Wreckage)
TARGETABLE_COMPONENTS = ("camera", "radio", "structure", "walking", "weapon")


def targetable_components(entity: Entity) -> tuple[Component, ...]:
    """Only explicitly inspectable hardware can be selected as an attack target."""
    return tuple(item for item in entity.components if item.key in TARGETABLE_COMPONENTS)


def _component(entity: Entity, key: str) -> Component | None:
    return next((item for item in entity.components if item.key == key), None)


def _validate_attack(world: RulesWorld, actor: Entity, args: Attack) -> Rejection | None:
    if type(args.target) is not int or not 1 <= args.target <= MAX_SAFE_INTEGER:
        return Rejection("invalid_arguments")
    if type(args.component) is not str:
        return Rejection("invalid_arguments")
    weapon = actor.get_operational_component(WEAPON)
    origin = actor.get_component(POSITION)
    if weapon is None or origin is None:
        return Rejection("unavailable")
    energy = _energy_available(actor, weapon.energy_cost)
    if energy is not None:
        return energy
    # Check observation before consulting the target composition. A guessed ID,
    # hidden component, absent component and unobservable entity all refuse alike.
    view = camera_view(world, actor.id)
    if view is None or not any(item["entity_id"] == args.target for item in view["entities"]):
        return Rejection("unavailable")
    target = world.get_entity(args.target)
    assert target is not None
    position = target.get_component(POSITION)
    assert position is not None
    component = _component(target, args.component)
    if (
        args.component not in TARGETABLE_COMPONENTS
        or component is None
        or not component.operational
        or target.get_operational_component(PROTECTION) is not None
        or max(abs(origin.x - position.x), abs(origin.y - position.y)) > weapon.range
    ):
        return Rejection("unavailable")
    return None


def _attack(world: RulesWorld, actor: Entity, args: Attack, rng: Random) -> ActionEffect:
    weapon = actor.get_operational_component(WEAPON)
    assert weapon is not None
    # Damage is accumulated from accepted attacks only after all operations.
    return _spend_energy(world, actor, weapon.energy_cost, "attack")


def _validate_recover(world: RulesWorld, actor: Entity, args: Recover) -> Rejection | None:
    if type(args.amount) is not int or not 1 <= args.amount <= MAX_SAFE_INTEGER:
        return Rejection("invalid_arguments")
    target = _nearby_target(world, actor, args.target)
    if isinstance(target, Rejection):
        return target
    wreckage = target.get_operational_component(WRECKAGE)
    if wreckage is None or wreckage.amount < args.amount:
        return Rejection("unavailable")
    cargo = actor.get_operational_component(CARGO)
    if cargo is None or cargo.capacity - cargo.amount < args.amount:
        return Rejection("unavailable")
    return None


def _recover(world: RulesWorld, actor: Entity, args: Recover, rng: Random) -> ActionEffect:
    target = world.get_entity(args.target)
    assert target is not None
    wreckage, cargo = target.get_component(WRECKAGE), actor.get_component(CARGO)
    assert wreckage is not None and cargo is not None
    world = world.replace_component(
        target.id, WRECKAGE.make(Wreckage(wreckage.amount - args.amount))
    )
    world = world.replace_component(
        actor.id, CARGO.make(Cargo(cargo.amount + args.amount, cargo.capacity))
    )
    return ActionEffect(
        world,
        (
            Event(
                "recovered", (("actor", actor.id), ("target", target.id), ("amount", args.amount))
            ),
        ),
    )


def _repair_target(world: RulesWorld, actor: Entity, target_id: int) -> Entity | Rejection:
    if target_id == actor.id and type(target_id) is int:
        return actor
    return _nearby_target(world, actor, target_id)


def _validate_repair(world: RulesWorld, actor: Entity, args: RepairComponent) -> Rejection | None:
    if type(args.component) is not str:
        return Rejection("invalid_arguments")
    target = _repair_target(world, actor, args.target)
    if isinstance(target, Rejection):
        return target
    # Repair interaction grants inspection of the same public hardware set.
    component = _component(target, args.component)
    storage = actor.get_operational_component(STORAGE)
    if (
        args.component not in TARGETABLE_COMPONENTS
        or component is None
        or component.integrity == component.max_integrity
        or storage is None
        or storage.amount < 1
    ):
        return Rejection("unavailable")
    return None


def _repair(world: RulesWorld, actor: Entity, args: RepairComponent, rng: Random) -> ActionEffect:
    target = world.get_entity(args.target)
    assert target is not None
    component = _component(target, args.component)
    storage = actor.get_component(STORAGE)
    assert component is not None and storage is not None
    world = world.replace_component(
        actor.id, STORAGE.make(Storage(storage.amount - 1, storage.capacity))
    )
    world = world.set_integrity(target.id, args.component, component.integrity + 1)
    return ActionEffect(
        world,
        (
            Event(
                "repaired",
                (
                    ("actor", actor.id),
                    ("target", target.id),
                    ("component", args.component),
                    ("matter", 1),
                ),
            ),
        ),
    )


def _manufacture_structured(
    world: RulesWorld, actor: Entity, args: Manufacture, rng: Random
) -> ActionEffect:
    result = _manufacture(world, actor, args, rng)
    newborn_id = world.next_entity_id
    return ActionEffect(
        result.world.attach_component(
            newborn_id, STRUCTURE.make(Structure(), integrity=3, max_integrity=3)
        ),
        result.events,
    )


def _combat_conflicts(
    world: RulesWorld, candidates: tuple[ValidatedAction, ...]
) -> tuple[tuple[int, Rejection], ...]:
    rejections = dict(_radio_conflicts(world, candidates))
    recoveries: dict[int, list[tuple[int, int]]] = defaultdict(list)
    repairs: dict[tuple[int, str], list[int]] = defaultdict(list)
    for entry in candidates:
        if entry.index in rejections:
            continue
        args = entry.intent.arguments
        if entry.intent.action == "recover":
            assert isinstance(args, Recover)
            recoveries[args.target].append((entry.index, args.amount))
        elif entry.intent.action == "repair":
            assert isinstance(args, RepairComponent)
            repairs[(args.target, args.component)].append(entry.index)
    for target_id, requests in recoveries.items():
        target = world.get_entity(target_id)
        assert target is not None
        wreckage = target.get_component(WRECKAGE)
        assert wreckage is not None
        if sum(amount for _, amount in requests) > wreckage.amount:
            rejections.update((index, Rejection("resource_conflict")) for index, _ in requests)
    for (target_id, key), indices in repairs.items():
        target = world.get_entity(target_id)
        assert target is not None
        component = _component(target, key)
        assert component is not None
        if len(indices) > component.max_integrity - component.integrity:
            rejections.update((index, Rejection("resource_conflict")) for index in indices)
    return tuple(sorted(rejections.items()))


def _matter(entity: Entity) -> int:
    cargo, storage, deposit = (
        entity.get_component(CARGO),
        entity.get_component(STORAGE),
        entity.get_component(DEPOSIT),
    )
    return (
        (0 if cargo is None else cargo.amount)
        + (0 if storage is None else storage.amount)
        + (0 if deposit is None else deposit.amount)
    )


def _validate_world(world: RulesWorld) -> None:
    make_radio_registry().validate_world(world)
    for entity in world.entities:
        if entity.get_component(STRUCTURE) is not None:
            if entity.get_component(POSITION) is None:
                raise ValueError("structural hardware requires a position for physical remains")
            if entity.get_operational_component(STRUCTURE) is None:
                raise ValueError("failed structure must have become wreckage")
            # All balances can become one bounded contact value on destruction.
            cargo, storage, deposit = (
                entity.get_component(CARGO),
                entity.get_component(STORAGE),
                entity.get_component(DEPOSIT),
            )
            capacity = (
                (0 if cargo is None else cargo.capacity)
                + (0 if storage is None else storage.capacity)
                + (0 if deposit is None else deposit.amount)
            )
            if capacity > MAX_SAFE_INTEGER:
                raise ValueError("combined recoverable matter capacity exceeds interoperable range")
        if entity.get_component(REPAIR) is not None and (
            entity.get_component(STORAGE) is None
            or entity.get_component(POSITION) is None
            or entity.get_component(NONBLOCKING) is None
        ):
            raise ValueError("repair service requires stationary storage and position")
        if entity.get_component(WRECKAGE) is not None and (
            tuple(component.key for component in entity.components)
            != ("nonblocking", "position", "wreckage")
            or any(not component.operational for component in entity.components)
        ):
            raise ValueError("wreckage contains only functioning position, nonblocking and matter")


def _receiver_survives(world: RulesWorld, recipient: int) -> bool:
    entity = world.get_entity(recipient)
    return (
        entity is not None
        and entity.get_component(POSITION) is not None
        and entity.get_operational_component(RADIO) is not None
    )


class CombatRegistry(RadioRegistry):
    """Operations retain tick-start eligibility; summed damage commits last."""

    def transition(
        self, world: WorldState[RulesWorld], inputs: tuple[PreparedTick, ...], rng: Random
    ) -> Transition[RulesWorld]:
        # Attack and repair geometry use the original world even if a target moves
        # while other operations resolve. Existing movement/resource validators
        # keep their established current-state checks and starting reservations.
        def attack_at_start(current: RulesWorld, actor: Entity, args: Attack) -> Rejection | None:
            original = world.data.get_entity(actor.id)
            assert original is not None
            return _validate_attack(world.data, original, args)

        def repair_at_start(
            current: RulesWorld, actor: Entity, args: RepairComponent
        ) -> Rejection | None:
            original = world.data.get_entity(actor.id)
            assert original is not None
            return _validate_repair(world.data, original, args)

        actions = tuple(
            replace(action, validate=attack_at_start)
            if action.key == "attack"
            else replace(action, validate=repair_at_start)
            if action.key == "repair"
            else action
            for action in self.actions
        )
        operations = RadioRegistry(
            self.version,
            self.components,
            actions,
            validate_world=self.validate_world,
            validate_batch=self.validate_batch,
        )
        resolved = operations.transition(world, inputs, rng)
        applied = {
            dict(event.fields)["input_index"]
            for event in resolved.events
            if event.kind == "action_outcome" and dict(event.fields).get("status") == "applied"
        }
        damage: dict[tuple[int, str], int] = defaultdict(int)
        for batch in inputs:
            for entry in batch.entries:
                if (
                    not isinstance(entry, ValidatedAction)
                    or entry.index not in applied
                    or entry.intent.action != "attack"
                ):
                    continue
                args = entry.intent.arguments
                assert isinstance(args, Attack)
                actor = world.data.get_entity(entry.intent.actor)
                assert actor is not None
                weapon = actor.get_operational_component(WEAPON)
                assert weapon is not None
                damage[(args.target, args.component)] += weapon.damage
        current = resolved.data
        events = [event for event in resolved.events if event.kind != "radio_delivered"]
        for (target_id, key), amount in sorted(damage.items()):
            target = current.get_entity(target_id)
            assert target is not None
            component = _component(target, key)
            assert component is not None
            remaining = max(0, component.integrity - amount)
            current = current.set_integrity(target_id, key, remaining)
            events.append(
                Event(
                    "hardware_damaged",
                    (
                        ("entity", target_id),
                        ("component", key),
                        ("damage", min(amount, component.integrity)),
                        ("integrity", remaining),
                    ),
                )
            )
        for entity in current.entities:
            if (
                entity.get_component(STRUCTURE) is None
                or entity.get_operational_component(STRUCTURE) is not None
            ):
                continue
            position, battery = entity.get_component(POSITION), entity.get_component(BATTERY)
            assert position is not None
            matter = _matter(entity)
            remains = Entity(
                entity.id,
                (
                    NONBLOCKING.make(Nonblocking()),
                    POSITION.make(position),
                    WRECKAGE.make(Wreckage(matter)),
                ),
            )
            current = replace(
                current,
                entities=tuple(
                    remains if item.id == entity.id else item for item in current.entities
                ),
            )
            events.append(
                Event(
                    "entity_destroyed",
                    (
                        ("entity", entity.id),
                        ("matter", matter),
                        ("energy_dissipated", 0 if battery is None else battery.charge),
                    ),
                )
            )
        delivered = tuple(
            message
            for message in current.received_messages
            if _receiver_survives(current, message.recipient)
        )
        current = replace(current, received_messages=delivered)
        events.extend(
            Event(
                "radio_delivered",
                (
                    ("sender", message.sender),
                    ("recipient", message.recipient),
                    ("sent_tick", message.sent_tick),
                ),
            )
            for message in delivered
        )
        self.check_world(current)
        return Transition(current, tuple(events))


def make_registry() -> CombatRegistry:
    radio = make_radio_registry()
    actions = tuple(
        replace(action, apply=_manufacture_structured) if action.key == "manufacture" else action
        for action in radio.actions
    )
    return CombatRegistry(
        "combat-v1",
        (*radio.components, STRUCTURE, WEAPON, PROTECTION, RECOVERY, REPAIR, WRECKAGE),
        (
            *actions,
            ActionDefinition("attack", Attack, _attack, ("combat.attack",), _validate_attack),
            ActionDefinition("recover", Recover, _recover, ("combat.recover",), _validate_recover),
            ActionDefinition(
                "repair", RepairComponent, _repair, ("combat.repair",), _validate_repair
            ),
        ),
        validate_world=_validate_world,
        validate_batch=_combat_conflicts,
    )
