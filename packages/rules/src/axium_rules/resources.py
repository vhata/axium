"""The first finite-matter loop with tick-start resource and occupancy admission.

All quantities and actions are trusted rules data. Player code uses the
explicit protocol adapter, never these components or world queries.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from random import Random

from axium_engine import Event
from axium_protocol import MAX_SAFE_INTEGER
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    Component,
    ComponentType,
    Entity,
    Registry,
    Rejection,
    RulesWorld,
    ValidatedAction,
)
from axium_rules.spatial import (
    CAMERA,
    NONBLOCKING,
    POSITION,
    WALKING,
    Camera,
    Move,
    Position,
    Walking,
)
from axium_rules.spatial import _move as _spatial_move
from axium_rules.spatial import _validate_move as _validate_spatial_move
from axium_rules.spatial import _validate_world as _validate_spatial_world

MOVE_ENERGY = 1
EXTRACT_ENERGY = 2
MANUFACTURE_COST = 6
UNIT_BATTERY_CAPACITY = 24
UNIT_CARGO_CAPACITY = 4
UNIT_CAMERA_RANGE = 2


def _quantity(value: int, name: str, minimum: int = 0) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    if not minimum <= value <= MAX_SAFE_INTEGER:
        raise ValueError(f"{name} must be in [{minimum}, {MAX_SAFE_INTEGER}]")


def _balance(amount: int, capacity: int) -> None:
    _quantity(amount, "amount")
    _quantity(capacity, "capacity", 1)
    if amount > capacity:
        raise ValueError("amount must not exceed capacity")


@dataclass(frozen=True)
class Battery:
    charge: int
    capacity: int

    def __post_init__(self) -> None:
        _balance(self.charge, self.capacity)


@dataclass(frozen=True)
class Cargo:
    amount: int
    capacity: int

    def __post_init__(self) -> None:
        _balance(self.amount, self.capacity)


@dataclass(frozen=True)
class Extractor:
    """Hardware extracting one unit of matter per successful action."""


@dataclass(frozen=True)
class Deposit:
    amount: int

    def __post_init__(self) -> None:
        _quantity(self.amount, "deposit amount")


@dataclass(frozen=True)
class Storage:
    amount: int
    capacity: int

    def __post_init__(self) -> None:
        _balance(self.amount, self.capacity)


@dataclass(frozen=True)
class Charger:
    """Stationary external power source with a per-client, per-action rate."""

    rate: int

    def __post_init__(self) -> None:
        _quantity(self.rate, "charger rate", 1)


@dataclass(frozen=True)
class Fabricator:
    """Hardware building one fixed component configuration from stored matter."""


@dataclass(frozen=True)
class Extract:
    target: int


@dataclass(frozen=True)
class Deliver:
    target: int
    amount: int


@dataclass(frozen=True)
class Charge:
    target: int


@dataclass(frozen=True)
class Manufacture:
    dx: int
    dy: int


BATTERY = ComponentType("battery", Battery, ("resource.charge",))
CARGO = ComponentType("cargo", Cargo, ("resource.deliver",))
EXTRACTOR = ComponentType("extractor", Extractor, ("resource.extract",))
DEPOSIT = ComponentType("deposit", Deposit)
STORAGE = ComponentType("storage", Storage)
CHARGER = ComponentType("charger", Charger)
FABRICATOR = ComponentType("fabricator", Fabricator, ("resource.manufacture",))


def worker_components(position: Position, charge: int = 0) -> tuple[Component, ...]:
    """A scenario/recipe configuration, not an entity class or player API."""
    return (
        POSITION.make(position),
        WALKING.make(Walking()),
        CAMERA.make(Camera(UNIT_CAMERA_RANGE)),
        BATTERY.make(Battery(charge, UNIT_BATTERY_CAPACITY)),
        CARGO.make(Cargo(0, UNIT_CARGO_CAPACITY)),
        EXTRACTOR.make(Extractor()),
    )


def _validate_world(world: RulesWorld) -> None:
    _validate_spatial_world(world)
    services = {DEPOSIT.key, STORAGE.key, CHARGER.key, FABRICATOR.key}
    for entity in world.entities:
        if any(component.key in services for component in entity.components) and (
            entity.get_component(POSITION) is None or entity.get_component(NONBLOCKING) is None
        ):
            raise ValueError("resource services require a stationary nonblocking position")


def _nearby_target(world: RulesWorld, actor: Entity, target_id: int) -> Entity | Rejection:
    if type(target_id) is not int or not 1 <= target_id <= MAX_SAFE_INTEGER:
        return Rejection("invalid_arguments")
    position = actor.get_component(POSITION)
    if position is None:
        return Rejection("missing_position")
    target = world.get_entity(target_id)
    if target is None or target.id == actor.id:
        return Rejection("invalid_target")
    other = target.get_component(POSITION)
    if other is None or abs(position.x - other.x) + abs(position.y - other.y) > 1:
        return Rejection("invalid_target")
    return target


def _energy_available(actor: Entity, cost: int) -> Rejection | None:
    battery = actor.get_operational_component(BATTERY)
    if battery is None:
        return Rejection("missing_battery")
    if battery.charge < cost:
        return Rejection("insufficient_energy")
    return None


def _spend_energy(world: RulesWorld, actor: Entity, cost: int, action: str) -> ActionEffect:
    battery = actor.get_component(BATTERY)
    assert battery is not None
    return ActionEffect(
        world.replace_component(
            actor.id, BATTERY.make(Battery(battery.charge - cost, battery.capacity))
        ),
        (Event("energy_spent", (("actor", actor.id), ("amount", cost), ("action", action))),),
    )


def _validate_move(world: RulesWorld, actor: Entity, args: Move) -> Rejection | None:
    return _validate_spatial_move(world, actor, args) or _energy_available(actor, MOVE_ENERGY)


def _move(world: RulesWorld, actor: Entity, args: Move, rng: Random) -> ActionEffect:
    moved = _spatial_move(world, actor, args, rng)
    spent = _spend_energy(moved.world, actor, MOVE_ENERGY, "move")
    return ActionEffect(spent.world, (*moved.events, *spent.events))


def _validate_extract(world: RulesWorld, actor: Entity, args: Extract) -> Rejection | None:
    target = _nearby_target(world, actor, args.target)
    if isinstance(target, Rejection):
        return target
    deposit = target.get_operational_component(DEPOSIT)
    if deposit is None:
        return Rejection("invalid_target")
    cargo = actor.get_operational_component(CARGO)
    if cargo is None:
        return Rejection("missing_cargo")
    if cargo.amount == cargo.capacity:
        return Rejection("cargo_full")
    if deposit.amount == 0:
        return Rejection("deposit_empty")
    return _energy_available(actor, EXTRACT_ENERGY)


def _extract(world: RulesWorld, actor: Entity, args: Extract, rng: Random) -> ActionEffect:
    target = world.get_entity(args.target)
    assert target is not None
    deposit, cargo = target.get_component(DEPOSIT), actor.get_component(CARGO)
    assert deposit is not None and cargo is not None
    world = world.replace_component(target.id, DEPOSIT.make(Deposit(deposit.amount - 1)))
    world = world.replace_component(actor.id, CARGO.make(Cargo(cargo.amount + 1, cargo.capacity)))
    spent = _spend_energy(world, actor, EXTRACT_ENERGY, "extract")
    return ActionEffect(
        spent.world,
        (
            Event("extracted", (("actor", actor.id), ("target", target.id), ("amount", 1))),
            *spent.events,
        ),
    )


def _validate_deliver(world: RulesWorld, actor: Entity, args: Deliver) -> Rejection | None:
    if type(args.amount) is not int or not 1 <= args.amount <= MAX_SAFE_INTEGER:
        return Rejection("invalid_arguments")
    target = _nearby_target(world, actor, args.target)
    if isinstance(target, Rejection):
        return target
    storage, cargo = (
        target.get_operational_component(STORAGE),
        actor.get_operational_component(CARGO),
    )
    if storage is None:
        return Rejection("invalid_target")
    if cargo is None:
        return Rejection("missing_cargo")
    if cargo.amount < args.amount:
        return Rejection("insufficient_cargo")
    if storage.capacity - storage.amount < args.amount:
        return Rejection("storage_full")
    return None


def _deliver(world: RulesWorld, actor: Entity, args: Deliver, rng: Random) -> ActionEffect:
    target = world.get_entity(args.target)
    assert target is not None
    storage, cargo = target.get_component(STORAGE), actor.get_component(CARGO)
    assert storage is not None and cargo is not None
    world = world.replace_component(
        target.id, STORAGE.make(Storage(storage.amount + args.amount, storage.capacity))
    )
    world = world.replace_component(
        actor.id, CARGO.make(Cargo(cargo.amount - args.amount, cargo.capacity))
    )
    return ActionEffect(
        world,
        (
            Event(
                "delivered", (("actor", actor.id), ("target", target.id), ("amount", args.amount))
            ),
        ),
    )


def _validate_charge(world: RulesWorld, actor: Entity, args: Charge) -> Rejection | None:
    target = _nearby_target(world, actor, args.target)
    if isinstance(target, Rejection):
        return target
    if target.get_operational_component(CHARGER) is None:
        return Rejection("invalid_target")
    battery = actor.get_operational_component(BATTERY)
    if battery is None:
        return Rejection("missing_battery")
    if battery.charge == battery.capacity:
        return Rejection("battery_full")
    return None


def _charge(world: RulesWorld, actor: Entity, args: Charge, rng: Random) -> ActionEffect:
    target = world.get_entity(args.target)
    assert target is not None
    charger, battery = target.get_component(CHARGER), actor.get_component(BATTERY)
    assert charger is not None and battery is not None
    amount = min(charger.rate, battery.capacity - battery.charge)
    return ActionEffect(
        world.replace_component(
            actor.id, BATTERY.make(Battery(battery.charge + amount, battery.capacity))
        ),
        (Event("charged", (("actor", actor.id), ("target", target.id), ("amount", amount))),),
    )


def _validate_manufacture(world: RulesWorld, actor: Entity, args: Manufacture) -> Rejection | None:
    # The same terrain/bounds/tick-start blocking rules govern move and spawn.
    rejection = _validate_spatial_move(world, actor, Move(args.dx, args.dy))
    if rejection is not None:
        return rejection
    storage = actor.get_operational_component(STORAGE)
    if storage is None:
        return Rejection("missing_storage")
    if storage.amount < MANUFACTURE_COST:
        return Rejection("insufficient_matter")
    if world.next_entity_id > MAX_SAFE_INTEGER:
        return Rejection("identity_exhausted")
    return None


def _manufacture(world: RulesWorld, actor: Entity, args: Manufacture, rng: Random) -> ActionEffect:
    storage, position = actor.get_component(STORAGE), actor.get_component(POSITION)
    assert storage is not None and position is not None
    world = world.replace_component(
        actor.id, STORAGE.make(Storage(storage.amount - MANUFACTURE_COST, storage.capacity))
    )
    world, created = world.create_entity(
        worker_components(Position(position.x + args.dx, position.y + args.dy))
    )
    return ActionEffect(
        world,
        (
            Event(
                "manufactured",
                (("base", actor.id), ("entity", created), ("matter", MANUFACTURE_COST)),
            ),
        ),
    )


def _resource_conflicts(
    world: RulesWorld, candidates: tuple[ValidatedAction, ...]
) -> tuple[tuple[int, Rejection], ...]:
    """Reject oversubscription without assigning an ID/order-based winner."""
    counts = Counter(entry.intent.actor for entry in candidates)
    rejections = {
        entry.index: Rejection("multiple_actions")
        for entry in candidates
        if counts[entry.intent.actor] != 1
    }
    destinations: dict[Position, list[int]] = defaultdict(list)
    extractions: dict[int, list[int]] = defaultdict(list)
    deliveries: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for entry in candidates:
        if entry.index in rejections:
            continue
        args = entry.intent.arguments
        if entry.intent.action in ("move", "manufacture"):
            assert isinstance(args, Move | Manufacture)
            actor = world.get_entity(entry.intent.actor)
            assert actor is not None
            position = actor.get_component(POSITION)
            assert position is not None
            destinations[Position(position.x + args.dx, position.y + args.dy)].append(entry.index)
        elif entry.intent.action == "extract":
            assert isinstance(args, Extract)
            extractions[args.target].append(entry.index)
        elif entry.intent.action == "deliver":
            assert isinstance(args, Deliver)
            deliveries[args.target].append((entry.index, args.amount))
    for indices in destinations.values():
        if len(indices) > 1:
            rejections.update((index, Rejection("destination_conflict")) for index in indices)
    manufacturers = [
        entry.index
        for entry in candidates
        if entry.intent.action == "manufacture" and entry.index not in rejections
    ]
    if len(manufacturers) > MAX_SAFE_INTEGER - world.next_entity_id + 1:
        rejections.update((index, Rejection("resource_conflict")) for index in manufacturers)
    for target_id, indices in extractions.items():
        target = world.get_entity(target_id)
        assert target is not None
        deposit = target.get_component(DEPOSIT)
        assert deposit is not None
        if len(indices) > deposit.amount:
            rejections.update((index, Rejection("resource_conflict")) for index in indices)
    for target_id, transfers in deliveries.items():
        target = world.get_entity(target_id)
        assert target is not None
        storage = target.get_component(STORAGE)
        assert storage is not None
        if sum(amount for _, amount in transfers) > storage.capacity - storage.amount:
            rejections.update((index, Rejection("resource_conflict")) for index, _ in transfers)
    return tuple(sorted(rejections.items()))


def make_registry() -> Registry:
    """Fixed resource rules with explicit admission before ordered independent effects."""
    return Registry(
        "resource-v1",
        (
            POSITION,
            WALKING,
            CAMERA,
            NONBLOCKING,
            BATTERY,
            CARGO,
            EXTRACTOR,
            DEPOSIT,
            STORAGE,
            CHARGER,
            FABRICATOR,
        ),
        (
            ActionDefinition("move", Move, _move, ("grid.move",), _validate_move),
            ActionDefinition(
                "extract", Extract, _extract, ("resource.extract",), _validate_extract
            ),
            ActionDefinition(
                "deliver", Deliver, _deliver, ("resource.deliver",), _validate_deliver
            ),
            ActionDefinition("charge", Charge, _charge, ("resource.charge",), _validate_charge),
            ActionDefinition(
                "manufacture",
                Manufacture,
                _manufacture,
                ("resource.manufacture",),
                _validate_manufacture,
            ),
        ),
        validate_world=_validate_world,
        validate_batch=_resource_conflicts,
    )
