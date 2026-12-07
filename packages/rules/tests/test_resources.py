"""Conservative simultaneous resource admission and exact matter/energy accounting."""

from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace
from itertools import permutations
from typing import cast

import pytest

from axium_engine import Simulation, TickResult
from axium_protocol import MAX_SAFE_INTEGER
from axium_rules import ActionIntent, Component, PreparedTick, RulesWorld
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    EXTRACTOR,
    FABRICATOR,
    MANUFACTURE_COST,
    STORAGE,
    UNIT_BATTERY_CAPACITY,
    UNIT_CARGO_CAPACITY,
    Battery,
    Cargo,
    Charge,
    Charger,
    Deliver,
    Deposit,
    Extract,
    Extractor,
    Fabricator,
    Manufacture,
    Storage,
    make_registry,
    worker_components,
)
from axium_rules.spatial import (
    NONBLOCKING,
    POSITION,
    Move,
    Nonblocking,
    Position,
    is_blocking,
)
from axium_rules.terrain import GridTerrain


def empty_world() -> RulesWorld:
    return RulesWorld(terrain=GridTerrain(7, (True,) * 49))


def fixture(world: RulesWorld, x: int, y: int, *components: Component) -> tuple[RulesWorld, int]:
    return world.create_entity(
        (POSITION.make(Position(x, y)), NONBLOCKING.make(Nonblocking()), *components)
    )


def worker(
    world: RulesWorld, x: int, y: int, *, charge: int = 24, cargo: int = 0
) -> tuple[RulesWorld, int]:
    world, actor = world.create_entity(worker_components(Position(x, y), charge=charge))
    return world.replace_component(actor, CARGO.make(Cargo(cargo, UNIT_CARGO_CAPACITY))), actor


def run(world: RulesWorld, *intents: ActionIntent) -> TickResult[RulesWorld]:
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=7, ruleset_version=registry.version, transition=registry.transition
    )
    before = simulation.snapshot()
    result = simulation.step((registry.prepare(simulation.world, intents),))
    assert simulation.snapshot().random_state == before.random_state
    return result


def fields(result: TickResult[RulesWorld], kind: str) -> list[dict[str, object]]:
    return [dict(event.event.fields) for event in result.events if event.event.kind == kind]


def reasons(result: TickResult[RulesWorld]) -> list[object]:
    return [entry["reason"] for entry in fields(result, "action_outcome")]


def matter(world: RulesWorld) -> int:
    return sum(
        (value.amount if value is not None else 0)
        for entity in world.entities
        for value in (
            entity.get_component(CARGO),
            entity.get_component(DEPOSIT),
            entity.get_component(STORAGE),
        )
    )


def energy(world: RulesWorld) -> int:
    return sum(
        battery.charge
        for entity in world.entities
        if (battery := entity.get_component(BATTERY)) is not None
    )


def account(before: RulesWorld, result: TickResult[RulesWorld]) -> None:
    spent_matter = sum(cast(int, item["matter"]) for item in fields(result, "manufactured"))
    assert matter(before) == matter(result.world.data) + spent_matter
    charged = sum(cast(int, item["amount"]) for item in fields(result, "charged"))
    spent_energy = sum(cast(int, item["amount"]) for item in fields(result, "energy_spent"))
    assert energy(before) + charged == energy(result.world.data) + spent_energy
    make_registry().check_world(result.world.data)


@pytest.mark.parametrize(
    "constructor",
    [
        lambda value: Battery(value, 10),
        lambda value: Battery(0, value),
        lambda value: Cargo(value, 10),
        lambda value: Cargo(0, value),
        lambda value: Storage(value, 10),
        lambda value: Storage(0, value),
        lambda value: Deposit(value),
        lambda value: Charger(value),
    ],
)
@pytest.mark.parametrize("value", [True, False, 1.5, "1", None])
def test_component_fields_require_strict_integers(
    constructor: Callable[[int], object], value: object
) -> None:
    with pytest.raises(TypeError, match="integer"):
        constructor(cast(int, value))


@pytest.mark.parametrize(
    "constructor",
    [
        lambda value: Battery(value, 10),
        lambda value: Battery(0, value),
        lambda value: Cargo(value, 10),
        lambda value: Cargo(0, value),
        lambda value: Storage(value, 10),
        lambda value: Storage(0, value),
        lambda value: Deposit(value),
        lambda value: Charger(value),
    ],
)
@pytest.mark.parametrize("value", [-1, MAX_SAFE_INTEGER + 1])
def test_component_fields_reject_negative_and_noninteroperable_values(
    constructor: Callable[[int], object], value: int
) -> None:
    with pytest.raises(ValueError):
        constructor(value)


@pytest.mark.parametrize("component", [Battery, Cargo, Storage])
def test_bounded_balances_reject_zero_capacity_and_overflow(
    component: type[Battery] | type[Cargo] | type[Storage],
) -> None:
    with pytest.raises(ValueError):
        component(0, 0)
    with pytest.raises(ValueError, match="exceed"):
        component(2, 1)
    assert component(0, MAX_SAFE_INTEGER).capacity == MAX_SAFE_INTEGER
    assert component(MAX_SAFE_INTEGER, MAX_SAFE_INTEGER).capacity == MAX_SAFE_INTEGER
    battery = Battery(0, 1)
    with pytest.raises(FrozenInstanceError):
        battery.charge = 1  # type: ignore[misc]


def test_deposit_can_be_empty_but_charger_rate_must_be_positive() -> None:
    assert Deposit(0).amount == 0
    assert Deposit(MAX_SAFE_INTEGER).amount == MAX_SAFE_INTEGER
    with pytest.raises(ValueError):
        Charger(0)


@pytest.mark.parametrize(
    "component",
    [
        DEPOSIT.make(Deposit(1)),
        STORAGE.make(Storage(0, 10)),
        CHARGER.make(Charger(8)),
        FABRICATOR.make(Fabricator()),
    ],
)
def test_resource_services_are_stationary_positioned_nonblocking_components(
    component: Component,
) -> None:
    registry = make_registry()
    valid, actor = fixture(empty_world(), 1, 1, component)
    registry.check_world(valid)
    for missing in (POSITION.key, NONBLOCKING.key):
        invalid = valid.remove_component(actor, missing)
        with pytest.raises(ValueError, match="stationary nonblocking"):
            registry.check_world(invalid)
        sim: Simulation[RulesWorld, PreparedTick] = Simulation(
            invalid, seed=0, ruleset_version=registry.version, transition=registry.transition
        )
        with pytest.raises(ValueError, match="stationary nonblocking"):
            sim.step()


@pytest.mark.parametrize("unit_position", [(2, 2), (1, 2), (3, 2), (2, 1), (2, 3)])
def test_extract_transfers_one_matter_and_spends_two_energy(unit_position: tuple[int, int]) -> None:
    world, target = fixture(empty_world(), 2, 2, DEPOSIT.make(Deposit(3)))
    world, actor = worker(world, *unit_position)
    result = run(world, ActionIntent(actor, "extract", Extract(target)))
    account(world, result)
    assert reasons(result) == [None]
    assert matter(world) == matter(result.world.data) == 3
    assert energy(result.world.data) == 22
    assert result.world.data.entities[0].get_component(DEPOSIT) == Deposit(2)
    assert result.world.data.entities[1].get_component(CARGO) == Cargo(1, 4)
    assert fields(result, "extracted") == [{"actor": actor, "target": target, "amount": 1}]
    assert fields(result, "energy_spent") == [{"actor": actor, "amount": 2, "action": "extract"}]


@pytest.mark.parametrize(
    "case,reason",
    [
        ("empty", "deposit_empty"),
        ("full", "cargo_full"),
        ("no_energy", "insufficient_energy"),
        ("one_energy", "insufficient_energy"),
        ("no_cargo", "missing_cargo"),
        ("no_battery", "missing_battery"),
        ("no_extractor", "missing_capability"),
        ("no_position", "missing_position"),
        ("distant", "invalid_target"),
    ],
)
def test_failed_extraction_spends_nothing(case: str, reason: str) -> None:
    world, target = fixture(empty_world(), 2, 2, DEPOSIT.make(Deposit(0 if case == "empty" else 3)))
    world, actor = worker(
        world,
        4 if case == "distant" else 1,
        2,
        charge=0 if case == "no_energy" else 1 if case == "one_energy" else 24,
        cargo=4 if case == "full" else 0,
    )
    for name, key in (
        ("no_cargo", CARGO.key),
        ("no_battery", BATTERY.key),
        ("no_extractor", EXTRACTOR.key),
        ("no_position", POSITION.key),
    ):
        if case == name:
            world = world.remove_component(actor, key)
    result = run(world, ActionIntent(actor, "extract", Extract(target)))
    assert reasons(result) == [reason]
    assert result.world.data == world
    account(world, result)


@pytest.mark.parametrize("amount", [0, -1, True, 1.0, MAX_SAFE_INTEGER + 1])
def test_delivery_rejects_bad_amount_without_changes(amount: object) -> None:
    world, base = fixture(empty_world(), 1, 1, STORAGE.make(Storage(0, 10)))
    world, actor = worker(world, 1, 1, cargo=3, charge=0)
    result = run(world, ActionIntent(actor, "deliver", Deliver(base, cast(int, amount))))
    assert reasons(result) == ["invalid_arguments"]
    assert result.world.data == world


def test_delivery_at_zero_charge_preserves_matter_and_energy() -> None:
    world, base = fixture(empty_world(), 1, 1, STORAGE.make(Storage(2, 5)))
    world, actor = worker(world, 1, 1, cargo=3, charge=0)
    result = run(world, ActionIntent(actor, "deliver", Deliver(base, 3)))
    assert reasons(result) == [None]
    assert result.world.data.entities[0].get_component(STORAGE) == Storage(5, 5)
    assert result.world.data.entities[1].get_component(CARGO) == Cargo(0, 4)
    assert energy(result.world.data) == 0
    assert fields(result, "delivered") == [{"actor": actor, "target": base, "amount": 3}]
    account(world, result)
    full = run(world, ActionIntent(actor, "deliver", Deliver(base, 4)))
    assert reasons(full) == ["insufficient_cargo"] and full.world.data == world
    smaller = world.replace_component(base, STORAGE.make(Storage(4, 5)))
    refused = run(smaller, ActionIntent(actor, "deliver", Deliver(base, 2)))
    assert reasons(refused) == ["storage_full"] and refused.world.data == smaller


@pytest.mark.parametrize(
    "action,args",
    [
        ("extract", Extract(999)),
        ("deliver", Deliver(999, 1)),
        ("charge", Charge(999)),
        ("extract", Extract(True)),
        ("deliver", Deliver(False, 1)),
        ("charge", Charge(1.0)),  # type: ignore[arg-type]
    ],
)
def test_unknown_and_malformed_targets_never_mutate_world(action: str, args: object) -> None:
    world, actor = worker(empty_world(), 1, 1, charge=2, cargo=1)
    result = run(world, ActionIntent(actor, action, args))
    assert result.world.data == world
    assert reasons(result)[0] in ("invalid_target", "invalid_arguments")


@pytest.mark.parametrize(
    "action,make_args",
    [
        ("extract", lambda target: Extract(target)),
        ("deliver", lambda target: Deliver(target, 1)),
        ("charge", lambda target: Charge(target)),
    ],
)
def test_wrong_type_remote_and_self_targets_are_rejected(
    action: str, make_args: Callable[[int], object]
) -> None:
    world, actor = worker(empty_world(), 1, 1, charge=2, cargo=1)
    world, nearby = fixture(world, 1, 2)
    world, remote = fixture(
        world,
        5,
        5,
        DEPOSIT.make(Deposit(1)),
        STORAGE.make(Storage(0, 10)),
        CHARGER.make(Charger(8)),
    )
    for target in (actor, nearby, remote):
        result = run(world, ActionIntent(actor, action, make_args(target)))
        assert reasons(result) == ["invalid_target"] and result.world.data == world


@pytest.mark.parametrize("charge,expected,amount", [(0, 8, 8), (20, 24, 4), (23, 24, 1)])
def test_charging_adds_only_the_rate_or_deficit(charge: int, expected: int, amount: int) -> None:
    world, base = fixture(empty_world(), 1, 1, CHARGER.make(Charger(8)))
    world, actor = worker(world, 1, 1, charge=charge)
    result = run(world, ActionIntent(actor, "charge", Charge(base)))
    assert reasons(result) == [None]
    assert energy(result.world.data) == expected
    assert fields(result, "charged") == [{"actor": actor, "target": base, "amount": amount}]
    account(world, result)
    full = result.world.data.replace_component(actor, BATTERY.make(Battery(24, 24)))
    rejected = run(full, ActionIntent(actor, "charge", Charge(base)))
    assert reasons(rejected) == ["battery_full"] and rejected.world.data == full


def test_charger_rate_is_per_client_and_no_passive_energy_is_consumed() -> None:
    world, base = fixture(empty_world(), 2, 2, CHARGER.make(Charger(8)))
    world, first = worker(world, 1, 2, charge=0)
    world, second = worker(world, 3, 2, charge=0)
    result = run(
        world,
        ActionIntent(first, "charge", Charge(base)),
        ActionIntent(second, "charge", Charge(base)),
    )
    assert energy(result.world.data) == 16 and reasons(result) == [None, None]
    account(world, result)
    idle = run(result.world.data)
    assert idle.world.data == result.world.data and not idle.events


def test_successful_movement_spends_one_but_failure_does_not() -> None:
    world, actor = worker(empty_world(), 0, 0, charge=1)
    blocked = run(world, ActionIntent(actor, "move", Move(-1, 0)))
    assert reasons(blocked) == ["out_of_bounds"] and blocked.world.data == world
    moved = run(world, ActionIntent(actor, "move", Move(1, 0)))
    assert energy(moved.world.data) == 0
    account(world, moved)
    depleted = run(moved.world.data, ActionIntent(actor, "move", Move(1, 0)))
    assert reasons(depleted) == ["insufficient_energy"] and depleted.world.data == moved.world.data
    missing = world.remove_component(actor, BATTERY.key)
    rejected = run(missing, ActionIntent(actor, "move", Move(1, 0)))
    assert reasons(rejected) == ["missing_battery"] and rejected.world.data == missing


def test_multiple_valid_actions_reject_without_reserving_or_spending() -> None:
    world, base = fixture(empty_world(), 1, 1, CHARGER.make(Charger(8)), DEPOSIT.make(Deposit(1)))
    world, actor = worker(world, 1, 1, charge=3)
    world, other = worker(world, 3, 1)
    intents = (
        ActionIntent(actor, "move", Move(1, 0)),
        ActionIntent(actor, "extract", Extract(base)),
        ActionIntent(other, "move", Move(-1, 0)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert {item["actor"]: item["reason"] for item in fields(result, "action_outcome")} == {
            actor: "multiple_actions",
            other: None,
        }
        assert energy(world) - energy(result.world.data) == 1
        assert matter(result.world.data) == matter(world)
        account(world, result)
    empty = world.replace_component(actor, BATTERY.make(Battery(0, 24)))
    # Individually invalid movement cannot suppress an otherwise valid charge.
    charged = run(
        empty, ActionIntent(actor, "move", Move(1, 0)), ActionIntent(actor, "charge", Charge(base))
    )
    assert reasons(charged) == ["insufficient_energy", None]
    repeated = run(
        empty,
        ActionIntent(actor, "charge", Charge(base)),
        ActionIntent(actor, "charge", Charge(base)),
    )
    assert (
        reasons(repeated) == ["multiple_actions", "multiple_actions"]
        and repeated.world.data == empty
    )


@pytest.mark.parametrize("available", [1, 2])
def test_simultaneous_extraction_admits_all_or_none_without_order_winners(available: int) -> None:
    world, deposit = fixture(empty_world(), 2, 2, DEPOSIT.make(Deposit(available)))
    world, first = worker(world, 1, 2)
    world, second = worker(world, 3, 2)
    intents = (
        ActionIntent(first, "extract", Extract(deposit)),
        ActionIntent(second, "extract", Extract(deposit)),
    )
    results = [run(world, *trace) for trace in permutations(intents)]
    assert results[0].world.data == results[1].world.data
    for result in results:
        assert reasons(result) == (
            [None, None] if available == 2 else ["resource_conflict", "resource_conflict"]
        )
        assert energy(world) - energy(result.world.data) == (4 if available == 2 else 0)
        account(world, result)
    if available == 2:
        depleted = run(results[0].world.data, intents[0])
        assert (
            reasons(depleted) == ["deposit_empty"] and depleted.world.data == results[0].world.data
        )


@pytest.mark.parametrize("capacity", [3, 4])
def test_competing_deliveries_use_starting_free_capacity(capacity: int) -> None:
    world, base = fixture(empty_world(), 2, 2, STORAGE.make(Storage(0, capacity)))
    world, first = worker(world, 1, 2, cargo=2)
    world, second = worker(world, 3, 2, cargo=2)
    intents = (
        ActionIntent(first, "deliver", Deliver(base, 2)),
        ActionIntent(second, "deliver", Deliver(base, 2)),
    )
    results = [run(world, *trace) for trace in permutations(intents)]
    assert results[0].world.data == results[1].world.data
    for result in results:
        assert reasons(result) == (
            [None, None] if capacity == 4 else ["resource_conflict", "resource_conflict"]
        )
        account(world, result)


def test_manufacture_spends_matter_creates_empty_battery_and_can_share_fixture() -> None:
    world, base = fixture(
        empty_world(), 2, 2, STORAGE.make(Storage(6, 10)), FABRICATOR.make(Fabricator())
    )
    world, deposit = fixture(world, 3, 2, DEPOSIT.make(Deposit(2)))
    before_id = world.next_entity_id
    result = run(world, ActionIntent(base, "manufacture", Manufacture(1, 0)))
    assert reasons(result) == [None]
    assert result.world.data.next_entity_id == before_id + 1
    child = result.world.data.get_entity(before_id)
    assert child is not None and is_blocking(child)
    assert child.get_component(POSITION) == Position(3, 2)
    assert child.get_component(BATTERY) == Battery(0, UNIT_BATTERY_CAPACITY)
    assert child.get_component(CARGO) == Cargo(0, UNIT_CARGO_CAPACITY)
    assert child.get_component(EXTRACTOR) == Extractor()
    assert child.components == tuple(
        sorted(worker_components(Position(3, 2)), key=lambda component: component.key)
    )
    assert result.world.data.entities[0].get_component(STORAGE) == Storage(0, 10)
    assert fields(result, "manufactured") == [
        {"base": base, "entity": before_id, "matter": MANUFACTURE_COST}
    ]
    account(world, result)
    assert result.world.data.get_entity(deposit) == world.get_entity(deposit)


@pytest.mark.parametrize(
    "args",
    [
        Manufacture(0, 0),
        Manufacture(1, 1),
        Manufacture(2, 0),
        Manufacture(True, 0),
        Manufacture(1.0, 0),  # type: ignore[arg-type]
    ],
)
def test_malformed_manufacturing_spends_no_matter_or_identity(args: Manufacture) -> None:
    world, base = fixture(
        empty_world(), 2, 2, STORAGE.make(Storage(6, 10)), FABRICATOR.make(Fabricator())
    )
    result = run(world, ActionIntent(base, "manufacture", args))
    assert reasons(result) == ["invalid_arguments"] and result.world.data == world


def test_manufacturing_requires_actor_hardware_storage_and_matter() -> None:
    world, base = fixture(
        empty_world(), 2, 2, STORAGE.make(Storage(5, 10)), FABRICATOR.make(Fabricator())
    )
    intent = ActionIntent(base, "manufacture", Manufacture(1, 0))
    for missing, reason in (
        (None, "insufficient_matter"),
        (STORAGE.key, "missing_storage"),
        (FABRICATOR.key, "missing_capability"),
    ):
        before = world if missing is None else world.remove_component(base, missing)
        result = run(before, intent)
        assert reasons(result) == [reason] and result.world.data == before


def test_incoming_delivery_cannot_fund_same_tick_manufacture() -> None:
    world, base = fixture(
        empty_world(), 2, 2, STORAGE.make(Storage(5, 10)), FABRICATOR.make(Fabricator())
    )
    world, actor = worker(world, 2, 1, cargo=1)
    intents = (
        ActionIntent(base, "manufacture", Manufacture(1, 0)),
        ActionIntent(actor, "deliver", Deliver(base, 1)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert {item["actor"]: item["reason"] for item in fields(result, "action_outcome")} == {
            base: "insufficient_matter",
            actor: None,
        }
        assert result.world.data.next_entity_id == world.next_entity_id
        assert result.world.data.entities[0].get_component(STORAGE) == Storage(6, 10)
        account(world, result)


def test_manufacture_cannot_free_same_tick_delivery_capacity() -> None:
    world, base = fixture(
        empty_world(), 2, 2, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator())
    )
    world, actor = worker(world, 2, 1, cargo=1)
    intents = (
        ActionIntent(base, "manufacture", Manufacture(1, 0)),
        ActionIntent(actor, "deliver", Deliver(base, 1)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert {item["actor"]: item["reason"] for item in fields(result, "action_outcome")} == {
            base: None,
            actor: "storage_full",
        }
        assert result.world.data.entities[0].get_component(STORAGE) == Storage(0, 6)
        account(world, result)


def test_admitted_delivery_and_manufacture_commute_with_starting_reserves() -> None:
    world, base = fixture(
        empty_world(), 2, 2, STORAGE.make(Storage(6, 10)), FABRICATOR.make(Fabricator())
    )
    world, actor = worker(world, 2, 1, cargo=4)
    intents = (
        ActionIntent(base, "manufacture", Manufacture(1, 0)),
        ActionIntent(actor, "deliver", Deliver(base, 4)),
    )
    results = [run(world, *trace) for trace in permutations(intents)]
    assert results[0].world.data == results[1].world.data
    for result in results:
        assert reasons(result) == [None, None]
        assert result.world.data.entities[0].get_component(STORAGE) == Storage(4, 10)
        account(world, result)


def test_move_spawn_competition_rejects_all_without_costs() -> None:
    world, base = fixture(
        empty_world(), 1, 1, STORAGE.make(Storage(6, 10)), FABRICATOR.make(Fabricator())
    )
    world, actor = worker(world, 3, 1)
    intents = (
        ActionIntent(base, "manufacture", Manufacture(1, 0)),
        ActionIntent(actor, "move", Move(-1, 0)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert reasons(result) == ["destination_conflict", "destination_conflict"]
        assert result.world.data == world
        account(world, result)


def test_spawn_does_not_enter_tick_start_occupied_cell_even_when_vacated() -> None:
    world, base = fixture(
        empty_world(), 1, 1, STORAGE.make(Storage(6, 10)), FABRICATOR.make(Fabricator())
    )
    world, actor = worker(world, 2, 1)
    intents = (
        ActionIntent(base, "manufacture", Manufacture(1, 0)),
        ActionIntent(actor, "move", Move(1, 0)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert {item["actor"]: item["reason"] for item in fields(result, "action_outcome")} == {
            base: "occupied",
            actor: None,
        }
        assert result.world.data.next_entity_id == world.next_entity_id
        spawned = run(result.world.data, intents[0])
        assert reasons(spawned) == [None]
        account(result.world.data, spawned)


def test_competing_factories_reject_all_spawns() -> None:
    world, first = fixture(
        empty_world(), 1, 1, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator())
    )
    world, second = fixture(world, 3, 1, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator()))
    intents = (
        ActionIntent(first, "manufacture", Manufacture(1, 0)),
        ActionIntent(second, "manufacture", Manufacture(-1, 0)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert reasons(result) == ["destination_conflict", "destination_conflict"]
        assert result.world.data == world


def test_newborn_cannot_act_until_next_tick_even_with_predicted_identity() -> None:
    world, base = fixture(
        empty_world(),
        1,
        1,
        STORAGE.make(Storage(6, 6)),
        FABRICATOR.make(Fabricator()),
        CHARGER.make(Charger(8)),
    )
    child = world.next_entity_id
    intents = (
        ActionIntent(base, "manufacture", Manufacture(1, 0)),
        ActionIntent(child, "charge", Charge(base)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert {item["actor"]: item["reason"] for item in fields(result, "action_outcome")} == {
            base: None,
            child: "unknown_entity",
        }
        newborn = result.world.data.get_entity(child)
        assert newborn is not None and newborn.get_component(BATTERY) == Battery(0, 24)
        charged = run(result.world.data, intents[1])
        assert reasons(charged) == [None] and energy(charged.world.data) == 8
        account(world, result)
        account(result.world.data, charged)


def test_manufacture_requires_a_protocol_representable_identity() -> None:
    world, base = fixture(
        empty_world(), 1, 1, STORAGE.make(Storage(12, 12)), FABRICATOR.make(Fabricator())
    )
    world = replace(world, next_entity_id=MAX_SAFE_INTEGER)
    created = run(world, ActionIntent(base, "manufacture", Manufacture(1, 0)))
    assert reasons(created) == [None]
    assert created.world.data.get_entity(MAX_SAFE_INTEGER) is not None
    account(world, created)
    rejected = run(created.world.data, ActionIntent(base, "manufacture", Manufacture(0, 1)))
    assert reasons(rejected) == ["identity_exhausted"]
    assert rejected.world.data == created.world.data
    account(created.world.data, rejected)


def test_competing_factories_cannot_choose_a_winner_for_last_safe_identity() -> None:
    world, first = fixture(
        empty_world(), 1, 1, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator())
    )
    world, second = fixture(world, 3, 3, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator()))
    world = replace(world, next_entity_id=MAX_SAFE_INTEGER)
    intents = (
        ActionIntent(first, "manufacture", Manufacture(1, 0)),
        ActionIntent(second, "manufacture", Manufacture(1, 0)),
    )
    for trace in permutations(intents):
        rejected = run(world, *trace)
        assert reasons(rejected) == ["resource_conflict", "resource_conflict"]
        assert rejected.world.data == world


@pytest.mark.parametrize("obstacle", ["boundary", "wall"])
def test_manufacturing_requires_in_bounds_traversable_destination(obstacle: str) -> None:
    world, base = fixture(
        empty_world(), 0, 0, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator())
    )
    dx = -1
    if obstacle == "wall":
        dx = 1
        world = replace(world, terrain=GridTerrain(7, (True, False, *((True,) * 47))))
    result = run(world, ActionIntent(base, "manufacture", Manufacture(dx, 0)))
    assert reasons(result) == ["out_of_bounds" if obstacle == "boundary" else "impassable_terrain"]
    assert result.world.data == world
    account(world, result)


def test_independent_factories_allocate_safe_ids_in_declared_trace_order() -> None:
    world, first = fixture(
        empty_world(), 1, 1, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator())
    )
    world, second = fixture(world, 3, 3, STORAGE.make(Storage(6, 6)), FABRICATOR.make(Fabricator()))
    world = replace(world, next_entity_id=MAX_SAFE_INTEGER - 1)
    intents = (
        ActionIntent(first, "manufacture", Manufacture(1, 0)),
        ActionIntent(second, "manufacture", Manufacture(1, 0)),
    )
    for trace in permutations(intents):
        result = run(world, *trace)
        assert reasons(result) == [None, None]
        for offset, intent in enumerate(trace):
            record = fields(result, "manufactured")[offset]
            assert record["base"] == intent.actor
            assert record["entity"] == MAX_SAFE_INTEGER - 1 + offset
        assert result.world.data.next_entity_id == MAX_SAFE_INTEGER + 1
        account(world, result)
