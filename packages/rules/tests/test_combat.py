"""Physical consequences, admission, material accounting and replay in combat-v1."""

from dataclasses import replace
from itertools import permutations
from random import Random

import pytest

from axium_engine import Event, Simulation, TickResult, WorldState
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    ActionOutcome,
    Component,
    Entity,
    PreparedTick,
    RulesWorld,
)
from axium_rules.combat import (
    PROTECTION,
    RECOVERY,
    REPAIR,
    STRUCTURE,
    WEAPON,
    WRECKAGE,
    Attack,
    Protection,
    Recover,
    Recovery,
    Repair,
    RepairComponent,
    Structure,
    Weapon,
    Wreckage,
    make_registry,
    targetable_components,
)
from axium_rules.radio import RADIO, Radio, Transmit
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
    worker_components,
)
from axium_rules.sensors import camera_view
from axium_rules.spatial import CAMERA, NONBLOCKING, POSITION, Camera, Move, Nonblocking, Position
from axium_rules.terrain import GridTerrain


def unit(position: Position, integrity: int = 3, cargo: int = 0) -> tuple[Component, ...]:
    return tuple(
        component
        for component in worker_components(position, charge=24)
        if component.key not in (CAMERA.key, CARGO.key)
    ) + (
        CAMERA.make(Camera(5)),
        CARGO.make(Cargo(cargo, 4)),
        STRUCTURE.make(Structure(), integrity=integrity, max_integrity=integrity),
        WEAPON.make(Weapon(3)),
        RADIO.make(Radio(5)),
        RECOVERY.make(Recovery()),
    )


def world(*components: tuple[Component, ...]) -> RulesWorld:
    result = RulesWorld(terrain=GridTerrain(9, (True,) * 81))
    for composition in components:
        result, _ = result.create_entity(composition)
    return result


def simulation(initial: RulesWorld, seed: int = 7) -> Simulation[RulesWorld, PreparedTick]:
    registry = make_registry()
    return Simulation(
        initial, seed=seed, ruleset_version=registry.version, transition=registry.transition
    )


def step(
    sim: Simulation[RulesWorld, PreparedTick], *intents: ActionIntent
) -> TickResult[RulesWorld]:
    return sim.step((make_registry().prepare(sim.world, intents),))


def component(initial: RulesWorld, actor: int, key: str) -> Component:
    entity = initial.get_entity(actor)
    assert entity is not None
    return next(item for item in entity.components if item.key == key)


def statuses(result: TickResult[RulesWorld]) -> list[str]:
    return [
        str(dict(event.event.fields)["status"])
        for event in result.events
        if event.event.kind == "action_outcome"
    ]


def base(position: Position, matter: int = 5, protected: bool = True) -> tuple[Component, ...]:
    return (
        POSITION.make(position),
        NONBLOCKING.make(Nonblocking()),
        STORAGE.make(Storage(matter, 30)),
        CHARGER.make(Charger(5)),
        FABRICATOR.make(Fabricator()),
        REPAIR.make(Repair()),
        STRUCTURE.make(Structure()),
        RADIO.make(Radio(5)),
        *((PROTECTION.make(Protection()),) if protected else ()),
    )


@pytest.mark.parametrize("range,damage,cost", [(0, 1, 2), (1, 0, 2), (1, 1, 0), (2**53, 1, 1)])
def test_weapon_parameters_are_positive_interoperable_integers(
    range: int, damage: int, cost: int
) -> None:
    with pytest.raises(ValueError):
        Weapon(range, damage, cost)


@pytest.mark.parametrize("values", [(True, 1, 2), (1, True, 2), (1, 1, False)])
def test_weapon_rejects_bool_fields(values: tuple[int, int, int]) -> None:
    with pytest.raises(TypeError):
        Weapon(*values)


def test_wreckage_matter_is_bounded_and_nonnegative() -> None:
    for amount in (-1, 2**53):
        with pytest.raises(ValueError):
            Wreckage(amount)
    with pytest.raises(TypeError):
        Wreckage(True)


@pytest.mark.parametrize(
    "target_key,capability",
    [
        ("walking", "grid.move"),
        ("camera", "grid.camera"),
        ("radio", "radio.transmit"),
        ("weapon", "combat.attack"),
    ],
)
def test_damage_disables_hardware_without_removing_it(target_key: str, capability: str) -> None:
    initial = world(unit(Position(1, 1)), unit(Position(2, 1)))
    sim = simulation(initial)
    outcome = step(sim, ActionIntent(1, "attack", Attack(2, target_key)))
    target = sim.world.data.get_entity(2)
    assert target is not None and target.get_component(STRUCTURE) is not None
    assert component(sim.world.data, 2, target_key).integrity == 0
    assert capability not in make_registry().capabilities(target)
    assert sim.world.data.entities[0].get_component(BATTERY) == Battery(22, 24)
    assert statuses(outcome) == ["applied"]
    assert component(initial, 2, target_key).integrity == 1
    if target_key == "camera":
        assert camera_view(sim.world.data, 2) is None
    if target_key == "radio":
        assert statuses(step(sim, ActionIntent(2, "move", Move(1, 0)))) == ["applied"]


def test_damage_target_list_never_includes_arbitrary_components() -> None:
    entity = world(unit(Position(1, 1))).entities[0]
    assert tuple(item.key for item in targetable_components(entity)) == (
        "camera",
        "radio",
        "structure",
        "walking",
        "weapon",
    )


@pytest.mark.parametrize(
    "target,key", [(999, "weapon"), (2, "battery"), (2, "private"), (2, "camera")]
)
def test_hidden_or_unidentifiable_targets_refuse_identically(target: int, key: str) -> None:
    initial = world(unit(Position(0, 0)), unit(Position(8, 8)))
    registry = make_registry()
    batch = registry.prepare(
        WorldState(0, initial), (ActionIntent(1, "attack", Attack(target, key)),)
    )
    assert batch.entries == (ActionOutcome(0, 1, "attack", "rejected", "unavailable"),)
    sim = simulation(initial)
    result = sim.step((batch,))
    assert result.world.data == initial
    assert statuses(result) == ["rejected"]


def test_visibility_and_weapon_range_are_both_required() -> None:
    initial = world(unit(Position(1, 1)), unit(Position(5, 1)))
    assert camera_view(initial, 1) is not None
    sim = simulation(initial)
    assert statuses(step(sim, ActionIntent(1, "attack", Attack(2, "weapon")))) == ["rejected"]
    initial = world(unit(Position(1, 1)), unit(Position(3, 1)))
    assert statuses(step(simulation(initial), ActionIntent(1, "attack", Attack(2, "weapon")))) == [
        "applied"
    ]
    blocked_cells = list(initial.terrain.traversable) if initial.terrain is not None else []
    blocked_cells[1 * 9 + 2] = False
    blocked = replace(initial, terrain=GridTerrain(9, tuple(blocked_cells)))
    registry = make_registry()
    hidden = registry.prepare(
        WorldState(0, blocked), (ActionIntent(1, "attack", Attack(2, "weapon")),)
    )
    assert hidden.entries == (ActionOutcome(0, 1, "attack", "rejected", "unavailable"),)


def test_missing_camera_or_energy_rejects_attack_without_spending_resources() -> None:
    for key in (CAMERA.key, BATTERY.key):
        initial = world(unit(Position(1, 1)), unit(Position(2, 1))).set_integrity(1, key, 0)
        sim = simulation(initial)
        assert statuses(step(sim, ActionIntent(1, "attack", Attack(2, "weapon")))) == ["rejected"]
        assert sim.world.data == initial
    initial = world(unit(Position(1, 1)), unit(Position(2, 1)))
    initial = initial.replace_component(1, BATTERY.make(Battery(1, 24)))
    sim = simulation(initial)
    assert statuses(step(sim, ActionIntent(1, "attack", Attack(2, "weapon")))) == ["rejected"]
    assert sim.world.data == initial


def test_explicit_base_protection_does_not_implicitly_protect_service_hardware() -> None:
    for protected in (True, False):
        sim = simulation(world(unit(Position(1, 1)), base(Position(2, 1), protected=protected)))
        result = step(sim, ActionIntent(1, "attack", Attack(2, "structure")))
        assert statuses(result) == (["rejected"] if protected else ["applied"])
        assert (sim.world.data.entities[1].get_component(WRECKAGE) is None) == protected


def test_mutual_destruction_and_competing_damage_have_no_submission_order_initiative() -> None:
    initial = world(
        unit(Position(1, 1), integrity=1, cargo=2), unit(Position(2, 1), integrity=1, cargo=3)
    )
    intents = (
        ActionIntent(1, "attack", Attack(2, "structure")),
        ActionIntent(2, "attack", Attack(1, "structure")),
    )
    states = []
    for order in permutations(intents):
        sim = simulation(initial)
        result = step(sim, *order)
        states.append(result.world.data)
        assert statuses(result) == ["applied", "applied"]
        assert [entity.get_component(WRECKAGE) for entity in result.world.data.entities] == [
            Wreckage(2),
            Wreckage(3),
        ]
        losses = [
            dict(event.event.fields)["energy_dissipated"]
            for event in result.events
            if event.event.kind == "entity_destroyed"
        ]
        assert losses == [22, 22]
        assert sim.world.data.next_entity_id == initial.next_entity_id
    assert states[0] == states[1]
    initial = world(unit(Position(1, 1)), unit(Position(2, 1)), unit(Position(3, 1), integrity=2))
    intents = (
        ActionIntent(1, "attack", Attack(3, "structure")),
        ActionIntent(2, "attack", Attack(3, "structure")),
    )
    for order in permutations(intents):
        sim = simulation(initial)
        assert statuses(step(sim, *order)) == ["applied", "applied"]
        assert sim.world.data.entities[2].get_component(WRECKAGE) == Wreckage(0)


def test_tick_start_range_survives_target_movement_and_attack_shares_physical_allowance() -> None:
    initial = world(unit(Position(1, 1)), unit(Position(4, 1)))
    intents = (ActionIntent(1, "attack", Attack(2, "walking")), ActionIntent(2, "move", Move(1, 0)))
    results = []
    for order in permutations(intents):
        sim = simulation(initial)
        result = step(sim, *order)
        assert statuses(result) == ["applied", "applied"]
        assert sim.world.data.entities[1].get_component(POSITION) == Position(5, 1)
        assert component(sim.world.data, 2, "walking").integrity == 0
        results.append(result.world.data)
    assert results[0] == results[1]
    sim = simulation(initial)
    result = step(
        sim,
        intents[0],
        ActionIntent(1, "move", Move(0, 1)),
        ActionIntent(1, "transmit", Transmit(2, '"report"')),
    )
    assert statuses(result) == ["rejected", "rejected", "applied"]
    assert len(sim.world.data.pending_messages) == 1
    assert sim.world.data.entities[0].get_component(BATTERY) == Battery(24, 24)


def test_destroyed_worker_completes_admitted_extraction_and_final_transmission() -> None:
    initial = world(
        unit(Position(1, 1)),
        unit(Position(2, 1), integrity=1, cargo=1),
        (POSITION.make(Position(2, 2)), NONBLOCKING.make(Nonblocking()), DEPOSIT.make(Deposit(4))),
    )
    intents = (
        ActionIntent(1, "attack", Attack(2, "structure")),
        ActionIntent(2, "extract", Extract(3)),
        ActionIntent(2, "transmit", Transmit(1, '"last report"')),
    )
    final_states = []
    for order in permutations(intents):
        sim = simulation(initial)
        result = step(sim, *order)
        assert statuses(result) == ["applied"] * 3
        assert sim.world.data.entities[1].get_component(WRECKAGE) == Wreckage(2)
        assert sim.world.data.entities[2].get_component(DEPOSIT) == Deposit(3)
        assert len(sim.world.data.pending_messages) == 1
        step(sim)
        assert sim.world.data.received_messages[0].payload_json == '"last report"'
        final_states.append(sim.world.data)
    assert all(state == final_states[0] for state in final_states)


def test_attacked_manufacturer_finishes_newborn_before_its_own_destruction() -> None:
    initial = world(unit(Position(1, 1)), base(Position(2, 1), matter=6, protected=False))
    sim = simulation(initial)
    assert statuses(
        step(
            sim,
            ActionIntent(1, "attack", Attack(2, "structure")),
            ActionIntent(2, "manufacture", Manufacture(0, 1)),
        )
    ) == ["applied", "applied"]
    assert sim.world.data.entities[1].get_component(WRECKAGE) == Wreckage(0)
    child = sim.world.data.entities[2]
    assert child.id == 3 and child.get_component(STRUCTURE) == Structure()
    assert component(sim.world.data, child.id, "structure").max_integrity == 3
    assert child.get_component(BATTERY) == Battery(0, 24)


@pytest.mark.parametrize("key", ["radio", "structure"])
def test_pending_delivery_requires_receiver_surviving_after_current_tick_damage(key: str) -> None:
    sim = simulation(world(unit(Position(1, 1)), unit(Position(2, 1), integrity=1)))
    step(sim, ActionIntent(1, "transmit", Transmit(2, '"message"')))
    result = step(sim, ActionIntent(1, "attack", Attack(2, key)))
    assert sim.world.data.received_messages == ()
    assert not any(event.event.kind == "radio_delivered" for event in result.events)


def test_pending_message_is_not_cancelled_by_sender_radio_loss_or_destruction() -> None:
    for key in ("radio", "structure"):
        sim = simulation(world(unit(Position(1, 1), integrity=1), unit(Position(2, 1))))
        step(
            sim,
            ActionIntent(1, "transmit", Transmit(2, '"message"')),
            ActionIntent(2, "attack", Attack(1, key)),
        )
        step(sim)
        assert len(sim.world.data.received_messages) == 1
        assert sim.world.data.received_messages[0].sender == 1


def test_recovery_requires_nearby_wreckage_and_prevents_repeat_or_contention_duplication() -> None:
    wreck = (
        POSITION.make(Position(2, 1)),
        NONBLOCKING.make(Nonblocking()),
        WRECKAGE.make(Wreckage(3)),
    )
    initial = world(unit(Position(1, 1)), unit(Position(3, 1)), wreck)
    sim = simulation(initial)
    assert statuses(
        step(
            sim,
            ActionIntent(1, "recover", Recover(3, 2)),
            ActionIntent(2, "recover", Recover(3, 2)),
        )
    ) == ["rejected", "rejected"]
    assert sim.world.data == initial
    assert statuses(
        step(
            sim,
            ActionIntent(1, "recover", Recover(3, 2)),
            ActionIntent(2, "recover", Recover(3, 1)),
        )
    ) == ["applied", "applied"]
    assert sim.world.data.entities[2].get_component(WRECKAGE) == Wreckage(0)
    assert sim.world.data.entities[0].get_component(CARGO) == Cargo(2, 4)
    assert sim.world.data.entities[1].get_component(CARGO) == Cargo(1, 4)
    before = sim.world.data
    assert statuses(step(sim, ActionIntent(1, "recover", Recover(3)))) == ["rejected"]
    assert sim.world.data == before
    assert statuses(step(sim, ActionIntent(1, "recover", Recover(2)))) == ["rejected"]


def test_recovery_capacity_range_and_hardware_are_enforced_without_spending_energy() -> None:
    wreck = (
        POSITION.make(Position(2, 1)),
        NONBLOCKING.make(Nonblocking()),
        WRECKAGE.make(Wreckage(6)),
    )
    initial = world(unit(Position(1, 1), cargo=2), wreck)
    intent = ActionIntent(1, "recover", Recover(2, 2))
    # The same request fits exactly unless we change the starting cargo.
    for invalid, reason in (
        (initial.replace_component(1, CARGO.make(Cargo(3, 4))), "unavailable"),
        (initial.set_integrity(1, RECOVERY.key, 0), "missing_capability"),
        (initial.set_integrity(1, CARGO.key, 0), "unavailable"),
        (initial.replace_component(2, POSITION.make(Position(2, 2))), "invalid_target"),
    ):
        sim = simulation(invalid)
        batch = make_registry().prepare(sim.world, (intent,))
        assert batch.entries == (ActionOutcome(0, 1, "recover", "rejected", reason),)
        assert sim.step((batch,)).world.data == invalid
    sim = simulation(initial)
    assert statuses(step(sim, intent)) == ["applied"]
    assert sim.world.data.entities[0].get_component(CARGO) == Cargo(4, 4)
    assert sim.world.data.entities[1].get_component(WRECKAGE) == Wreckage(4)
    assert sim.world.data.entities[0].get_component(BATTERY) == Battery(24, 24)


def test_structural_failure_conserves_all_stored_matter_and_dissipates_energy() -> None:
    service = (
        *base(Position(2, 1), matter=5, protected=False),
        CARGO.make(Cargo(2, 4)),
        DEPOSIT.make(Deposit(3)),
        BATTERY.make(Battery(7, 10)),
    )
    sim = simulation(world(unit(Position(1, 1)), service))
    result = step(sim, ActionIntent(1, "attack", Attack(2, "structure")))
    wreck = sim.world.data.entities[1]
    assert wreck.get_component(WRECKAGE) == Wreckage(10)
    assert tuple(item.key for item in wreck.components) == ("nonblocking", "position", "wreckage")
    death = next(
        dict(event.event.fields)
        for event in result.events
        if event.event.kind == "entity_destroyed"
    )
    assert death == {"entity": 2, "matter": 10, "energy_dissipated": 7}
    assert make_registry().capabilities(wreck) == ()


@pytest.mark.parametrize(
    "intent",
    [
        ActionIntent(1, "attack", Attack(0, "radio")),
        ActionIntent(1, "attack", Attack(True, "radio")),
        ActionIntent(1, "attack", Attack(2, 1)),  # type: ignore[arg-type]
        ActionIntent(1, "recover", Recover(0, 1)),
        ActionIntent(1, "recover", Recover(True, 1)),
        ActionIntent(1, "recover", Recover(2, 0)),
        ActionIntent(1, "recover", Recover(2, True)),
        ActionIntent(2, "repair", RepairComponent(0, "radio")),
        ActionIntent(2, "repair", RepairComponent(True, "radio")),
        ActionIntent(2, "repair", RepairComponent(1, 1)),  # type: ignore[arg-type]
    ],
)
def test_combat_validators_reject_malformed_fields_without_the_wire_adapter(
    intent: ActionIntent,
) -> None:
    initial = world(unit(Position(1, 1)), base(Position(2, 1), protected=False))
    batch = make_registry().prepare(WorldState(0, initial), (intent,))
    assert batch.entries == (
        ActionOutcome(0, intent.actor, intent.action, "rejected", "invalid_arguments"),
    )


def test_self_repair_restores_own_radio_and_spends_one_matter() -> None:
    initial = world(base(Position(1, 1))).set_integrity(1, RADIO.key, 0)
    result = step(simulation(initial), ActionIntent(1, "repair", RepairComponent(1, "radio")))
    assert statuses(result) == ["applied"]
    assert result.world.data == initial.set_integrity(1, RADIO.key, 1).replace_component(
        1, STORAGE.make(Storage(4, 30))
    )


def test_repair_refusals_are_decided_before_competing_for_missing_integrity() -> None:
    nearby = world(base(Position(1, 1)), unit(Position(2, 1)))
    damaged = nearby.set_integrity(2, RADIO.key, 0)
    # A part at maximum also has no room for competing repairs. It should
    # fail its own validation even when there is only one request.
    for initial, key, reason in (
        (nearby, RADIO.key, "unavailable"),
        (damaged.set_integrity(1, REPAIR.key, 0), RADIO.key, "missing_capability"),
        (damaged.remove_component(2, RADIO.key), RADIO.key, "unavailable"),
        (nearby.set_integrity(2, CARGO.key, 0), CARGO.key, "unavailable"),
        (damaged.replace_component(2, POSITION.make(Position(2, 2))), RADIO.key, "invalid_target"),
    ):
        intent = ActionIntent(1, "repair", RepairComponent(2, key))
        sim = simulation(initial)
        batch = make_registry().prepare(sim.world, (intent,))
        assert batch.entries == (ActionOutcome(0, 1, "repair", "rejected", reason),)
        assert sim.step((batch,)).world.data == initial


def test_repair_restores_capability_for_one_matter_and_retains_tick_start_reach() -> None:
    initial = world(base(Position(1, 1)), unit(Position(2, 1))).set_integrity(2, CAMERA.key, 0)
    intents = (
        ActionIntent(1, "repair", RepairComponent(2, "camera")),
        ActionIntent(2, "move", Move(1, 0)),
    )
    for order in permutations(intents):
        sim = simulation(initial)
        assert statuses(step(sim, *order)) == ["applied", "applied"]
        assert camera_view(sim.world.data, 2) is not None
        assert sim.world.data.entities[0].get_component(STORAGE) == Storage(4, 30)
        assert sim.world.data.entities[1].get_component(POSITION) == Position(3, 1)


def test_repair_precedes_new_damage_and_cannot_enable_same_tick_action() -> None:
    initial = world(base(Position(1, 1)), unit(Position(2, 1)), unit(Position(3, 1))).set_integrity(
        2, "weapon", 0
    )
    sim = simulation(initial)
    result = step(
        sim,
        ActionIntent(1, "repair", RepairComponent(2, "weapon")),
        ActionIntent(2, "attack", Attack(3, "weapon")),
    )
    assert statuses(result) == ["applied", "rejected"]
    assert component(sim.world.data, 2, "weapon").integrity == 1
    initial = world(
        base(Position(1, 1)), unit(Position(2, 1), integrity=3), unit(Position(3, 1))
    ).set_integrity(2, "structure", 2)
    for order in permutations(
        (
            ActionIntent(1, "repair", RepairComponent(2, "structure")),
            ActionIntent(3, "attack", Attack(2, "structure")),
        )
    ):
        sim = simulation(initial)
        assert statuses(step(sim, *order)) == ["applied", "applied"]
        assert component(sim.world.data, 2, "structure").integrity == 2
        assert sim.world.data.entities[0].get_component(STORAGE) == Storage(4, 30)


def test_competing_repairs_reserve_starting_damage_and_same_tick_delivery_cannot_fund_repair() -> (
    None
):
    initial = world(
        base(Position(1, 1)), base(Position(3, 1)), unit(Position(2, 1), cargo=1)
    ).set_integrity(3, "camera", 0)
    sim = simulation(initial)
    assert statuses(
        step(
            sim,
            ActionIntent(1, "repair", RepairComponent(3, "camera")),
            ActionIntent(2, "repair", RepairComponent(3, "camera")),
        )
    ) == ["rejected", "rejected"]
    assert sim.world.data == initial
    empty = initial.replace_component(1, STORAGE.make(Storage(0, 30)))
    sim = simulation(empty)
    result = step(
        sim,
        ActionIntent(3, "deliver", Deliver(1, 1)),
        ActionIntent(1, "repair", RepairComponent(3, "camera")),
    )
    assert statuses(result) == ["applied", "rejected"]
    assert component(sim.world.data, 3, "camera").integrity == 0


def test_movement_into_destroyed_actor_cell_waits_until_next_tick_and_blocked_swaps_persist() -> (
    None
):
    initial = world(unit(Position(1, 1)), unit(Position(2, 1), integrity=1), unit(Position(2, 2)))
    sim = simulation(initial)
    result = step(
        sim, ActionIntent(1, "attack", Attack(2, "structure")), ActionIntent(3, "move", Move(0, -1))
    )
    assert statuses(result) == ["applied", "rejected"]
    assert statuses(step(sim, ActionIntent(3, "move", Move(0, -1)))) == ["applied"]
    sim = simulation(world(unit(Position(1, 1)), unit(Position(2, 1))))
    assert statuses(
        step(sim, ActionIntent(1, "move", Move(1, 0)), ActionIntent(2, "move", Move(-1, 0)))
    ) == ["rejected", "rejected"]


def test_same_tick_charging_and_damage_complete_without_erasing_battery_costs() -> None:
    initial = world(unit(Position(1, 1)), unit(Position(2, 1)), base(Position(2, 2)))
    initial = initial.replace_component(2, BATTERY.make(Battery(0, 24)))
    sim = simulation(initial)
    result = step(
        sim, ActionIntent(1, "attack", Attack(2, "walking")), ActionIntent(2, "charge", Charge(3))
    )
    assert statuses(result) == ["applied", "applied"]
    assert sim.world.data.entities[1].get_component(BATTERY) == Battery(5, 24)
    assert component(sim.world.data, 2, "walking").integrity == 0


def test_wreckage_and_structure_composition_invariants_reject_invalid_trusted_worlds() -> None:
    registry = make_registry()
    invalids = (
        world((STRUCTURE.make(Structure()),)),
        world((POSITION.make(Position(1, 1)), STRUCTURE.make(Structure(), integrity=0))),
        world((POSITION.make(Position(1, 1)), REPAIR.make(Repair()))),
        world((POSITION.make(Position(1, 1)), WRECKAGE.make(Wreckage(1)))),
        world(
            (
                POSITION.make(Position(1, 1)),
                NONBLOCKING.make(Nonblocking()),
                WRECKAGE.make(Wreckage(1)),
                RADIO.make(Radio(1)),
            )
        ),
    )
    for invalid in invalids:
        with pytest.raises(ValueError):
            registry.check_world(invalid)


@pytest.mark.parametrize("seed", [0, 7, -17])
def test_combined_accepted_trace_replay_and_snapshot_continuation(seed: int) -> None:
    initial = world(
        unit(Position(1, 1)), unit(Position(2, 1), integrity=2, cargo=3), base(Position(1, 2))
    )
    registry = make_registry()
    original = simulation(initial, seed)
    trace = (
        (
            ActionIntent(1, "attack", Attack(2, "radio")),
            ActionIntent(2, "transmit", Transmit(3, '"report"')),
        ),
        (ActionIntent(1, "attack", Attack(2, "structure")), ActionIntent(2, "move", Move(1, 0))),
        (ActionIntent(1, "attack", Attack(2, "structure")),),
        (ActionIntent(1, "move", Move(1, 0)),),
        (ActionIntent(1, "recover", Recover(2, 3)),),
        (),
    )
    batches, results = [], []
    checkpoints = [original.snapshot()]
    for intents in trace:
        batch = registry.prepare(original.world, intents)
        batches.append(batch)
        results.append(original.step((batch,)))
        checkpoints.append(original.snapshot())
    replay = simulation(initial, seed)
    assert [replay.step((batch,)) for batch in batches] == results
    assert replay.snapshot() == original.snapshot()
    for index, checkpoint in enumerate(checkpoints):
        continued = Simulation.from_snapshot(
            checkpoint, ruleset_version=registry.version, transition=registry.transition
        )
        for batch in batches[index:]:
            continued.step((batch,))
        assert continued.snapshot() == original.snapshot()
    assert original.world.data.entities[0].get_component(CARGO) == Cargo(3, 4)


def test_final_damage_failure_rolls_back_prior_operations_transport_and_rng() -> None:
    registry = make_registry()
    initial = world(unit(Position(1, 1)), unit(Position(2, 1), integrity=1), ())

    def probe(state: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        return ActionEffect(state, (Event("probe", (("random", rng.randrange(1000)),)),))

    def fail_after_destruction(state: RulesWorld) -> None:
        registry.validate_world(state)
        if state.entities[1].get_component(WRECKAGE) is not None:
            raise RuntimeError("final damage failure")

    broken = replace(
        registry,
        actions=(*registry.actions, ActionDefinition("probe", type(None), probe)),
        validate_world=fail_after_destruction,
    )
    sim: Simulation[RulesWorld, PreparedTick] = Simulation(
        initial, seed=7, ruleset_version=broken.version, transition=broken.transition
    )
    before = sim.snapshot()
    batch = broken.prepare(
        sim.world,
        (
            ActionIntent(3, "probe"),
            ActionIntent(1, "attack", Attack(2, "structure")),
            ActionIntent(2, "transmit", Transmit(1, '"last"')),
        ),
    )
    with pytest.raises(RuntimeError, match="final damage"):
        sim.step((batch,))
    assert sim.snapshot() == before
