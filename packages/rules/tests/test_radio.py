"""Radio's local allowance, physical reach and delayed recipient-only state."""

from dataclasses import replace
from itertools import permutations

import pytest

from axium_engine import Simulation, TickResult
from axium_protocol import MAX_SAFE_INTEGER, encode_radio_payload
from axium_rules import ActionIntent, Component, PreparedTick, RulesWorld
from axium_rules.messages import RadioMessage
from axium_rules.radio import RADIO, Radio, Transmit, make_registry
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
from axium_rules.spatial import NONBLOCKING, POSITION, Move, Nonblocking, Position
from axium_rules.terrain import GridTerrain


def empty_world() -> RulesWorld:
    return RulesWorld(terrain=GridTerrain(9, (True,) * 81))


def mobile(world: RulesWorld, x: int, y: int, radio_range: int = 3) -> tuple[RulesWorld, int]:
    return world.create_entity(
        (*worker_components(Position(x, y), charge=24), RADIO.make(Radio(radio_range)))
    )


def fixture(world: RulesWorld, x: int, y: int, *extra: Component) -> tuple[RulesWorld, int]:
    return world.create_entity(
        (POSITION.make(Position(x, y)), NONBLOCKING.make(Nonblocking()), *extra)
    )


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


def outcomes(result: TickResult[RulesWorld]) -> list[tuple[object, object, object]]:
    return [
        (data["actor"], data["action"], data["reason"])
        for event in result.events
        if event.event.kind == "action_outcome"
        for data in [dict(event.event.fields)]
    ]


@pytest.mark.parametrize("value", [True, 1.5, float("inf"), float("nan"), "3", None])
def test_radio_range_requires_integer(value: object) -> None:
    with pytest.raises(TypeError, match="integer"):
        Radio(value)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [0, -1, MAX_SAFE_INTEGER + 1])
def test_radio_range_requires_finite_positive_interoperable_value(value: int) -> None:
    with pytest.raises(ValueError, match="positive"):
        Radio(value)


def test_component_capability_does_not_require_position_or_energy() -> None:
    registry = make_registry()
    world, actor = empty_world().create_entity((RADIO.make(Radio(MAX_SAFE_INTEGER)),))
    entity = world.get_entity(actor)
    assert entity is not None and registry.capabilities(entity) == ("radio.transmit",)
    result = step(simulation(world), send(actor, 99))
    assert outcomes(result) == [(actor, "transmit", "missing_position")]
    assert result.world.data == world


@pytest.mark.parametrize(
    ("sender_range", "recipient_range", "position", "delivers"),
    [
        (3, 3, Position(4, 1), True),
        (3, 3, Position(4, 4), True),
        (3, 3, Position(5, 1), False),
        (5, 2, Position(4, 1), False),
        (2, 5, Position(4, 1), False),
        (1, 1, Position(2, 2), True),
    ],
)
def test_direct_range_is_inclusive_chebyshev_and_requires_both_radios(
    sender_range: int, recipient_range: int, position: Position, delivers: bool
) -> None:
    world, sender = mobile(empty_world(), 1, 1, sender_range)
    world, recipient = mobile(world, position.x, position.y, recipient_range)
    sim = simulation(world)
    accepted = step(sim, send(sender, recipient))
    assert outcomes(accepted) == [(sender, "transmit", None)]
    assert len(accepted.world.data.pending_messages) == int(delivers)
    assert accepted.world.data.received_messages == ()
    delivered = sim.step()
    assert len(delivered.world.data.received_messages) == int(delivers)
    assert delivered.world.data.pending_messages == ()
    assert sim.step().world.data.received_messages == ()


def test_terrain_obstacles_do_not_interfere_with_radio() -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, recipient = mobile(world, 4, 1)
    assert world.terrain is not None
    cells = list(world.terrain.traversable)
    cells[1 * 9 + 2] = cells[1 * 9 + 3] = False
    world = replace(world, terrain=GridTerrain(9, tuple(cells)))
    sim = simulation(world)
    step(sim, send(sender, recipient))
    assert sim.step().world.data.received_messages[0].recipient == recipient


@pytest.mark.parametrize("reason", ["missing", "self", "no_radio", "no_position", "far"])
def test_recipient_failures_are_indistinguishable_local_acceptances(reason: str) -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, recipient = mobile(world, 4, 1)
    if reason == "missing":
        recipient = MAX_SAFE_INTEGER
    elif reason == "self":
        recipient = sender
    elif reason == "no_radio":
        world = world.remove_component(recipient, RADIO.key)
    elif reason == "no_position":
        world = world.remove_component(recipient, POSITION.key)
    else:
        world = world.replace_component(recipient, POSITION.make(Position(5, 1)))
    result = step(simulation(world), send(sender, recipient))
    assert outcomes(result) == [(sender, "transmit", None)]
    assert result.world.data.pending_messages == result.world.data.received_messages == ()
    assert len(result.events) == 1


def test_missing_sender_radio_rejects_without_a_message() -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, recipient = mobile(world, 2, 1)
    world = world.remove_component(sender, RADIO.key)
    result = step(simulation(world), send(sender, recipient))
    assert outcomes(result) == [(sender, "transmit", "missing_capability")]
    assert result.world.data == world


def test_radio_needs_no_battery_or_charge() -> None:
    world, sender = fixture(empty_world(), 1, 1, RADIO.make(Radio(2)))
    world, recipient = mobile(world, 2, 1)
    world = world.replace_component(recipient, BATTERY.make(Battery(0, 24)))
    result = step(simulation(world), send(sender, recipient), send(recipient, sender))
    assert outcomes(result) == [(sender, "transmit", None), (recipient, "transmit", None)]
    assert len(result.world.data.pending_messages) == 2


def test_colocated_nonblocking_entities_can_communicate() -> None:
    world, sender = fixture(empty_world(), 1, 1, RADIO.make(Radio(1)))
    world, recipient = mobile(world, 1, 1)
    result = step(simulation(world), send(sender, recipient))
    assert result.world.data.pending_messages[0].recipient == recipient


def test_delivery_has_one_pending_tick_one_received_tick_and_no_redelivery() -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, recipient = mobile(world, 2, 1)
    sim = simulation(world)
    intent = send(sender, recipient, {"samples": [1, None, True, {"x": 1.5}]})
    assert sim.world.data.pending_messages == sim.world.data.received_messages == ()
    accepted = step(sim, intent)
    assert isinstance(intent.arguments, Transmit)
    expected = RadioMessage(sender, recipient, 0, 2, intent.arguments.payload_json)
    assert accepted.world.tick == 1
    assert accepted.world.data.pending_messages == (expected,)
    assert accepted.world.data.received_messages == ()
    delivered = sim.step()
    assert delivered.world.tick == 2
    assert delivered.world.data.pending_messages == ()
    assert delivered.world.data.received_messages == (expected,)
    assert [event.event.kind for event in delivered.events] == ["radio_delivered"]
    for _ in range(3):
        expired = sim.step()
        assert expired.world.data.received_messages == () and expired.events == ()


def test_many_senders_preserve_trace_order_without_global_message_identity() -> None:
    world, first = mobile(empty_world(), 1, 1)
    world, second = mobile(world, 1, 2)
    world, receiver = mobile(world, 2, 2)
    for order in permutations((first, second)):
        sim = simulation(world)
        step(sim, *(send(sender, receiver, {"sender_hint": -1}) for sender in order))
        inbox = sim.step().world.data.received_messages
        assert tuple(message.sender for message in inbox) == order
        assert tuple(message.recipient for message in inbox) == (receiver, receiver)


@pytest.mark.parametrize("valid_recipient", [True, False])
def test_multiple_locally_valid_sends_all_fail_and_do_not_probe_recipient(
    valid_recipient: bool,
) -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, recipient = mobile(world, 2, 1)
    result = step(
        simulation(world),
        send(sender, recipient if valid_recipient else 99),
        send(sender, recipient),
        ActionIntent(sender, "move", Move(0, 1)),
    )
    assert outcomes(result) == [
        (sender, "transmit", "multiple_transmissions"),
        (sender, "transmit", "multiple_transmissions"),
        (sender, "move", None),
    ]
    assert result.world.data.pending_messages == ()
    assert result.world.data.entities[0].get_component(BATTERY) == Battery(23, 24)


@pytest.mark.parametrize(
    "args",
    [
        Transmit(0, '"hello"'),
        Transmit(-1, '"hello"'),
        Transmit(True, '"hello"'),
        Transmit(MAX_SAFE_INTEGER + 1, '"hello"'),
        Transmit(2.0, '"hello"'),  # type: ignore[arg-type]
        Transmit(2, "not json"),
        Transmit(2, '{"x":1,"x":2}'),
        Transmit(2, '{ "x": 1 }'),
        Transmit(2, '"' + "x" * 1023 + '"'),
        Transmit(2, "[" * 9 + "0" + "]" * 9),
        Transmit(2, '{"x":NaN}'),
        Transmit(2, "9007199254740992"),
        Transmit(2, '"\\ud800"'),
        Transmit(2, None),  # type: ignore[arg-type]
    ],
)
def test_invalid_radio_payloads_do_not_use_transmission_allowance(args: Transmit) -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, receiver = mobile(world, 2, 1)
    result = step(simulation(world), ActionIntent(sender, "transmit", args), send(sender, receiver))
    assert outcomes(result) == [
        (sender, "transmit", "invalid_arguments"),
        (sender, "transmit", None),
    ]
    assert len(result.world.data.pending_messages) == 1


def test_physical_multiple_action_rejection_does_not_consume_radio_allowance() -> None:
    world, sender = mobile(empty_world(), 1, 1)
    world, recipient = mobile(world, 4, 1)
    result = step(
        simulation(world),
        ActionIntent(sender, "move", Move(1, 0)),
        ActionIntent(sender, "move", Move(0, 1)),
        send(sender, recipient),
    )
    assert outcomes(result) == [
        (sender, "move", "multiple_actions"),
        (sender, "move", "multiple_actions"),
        (sender, "transmit", None),
    ]
    assert result.world.data.entities == world.entities
    assert len(result.world.data.pending_messages) == 1


@pytest.mark.parametrize("moving_actor", ["sender", "recipient", "both"])
@pytest.mark.parametrize("starts_inside", [True, False])
def test_radio_uses_tick_start_positions_independently_of_movement_order(
    moving_actor: str, starts_inside: bool
) -> None:
    world, sender = mobile(empty_world(), 2, 1)
    world, recipient = mobile(world, 5 if starts_inside else 6, 1)
    direction = -1 if starts_inside else 1
    intents = [send(sender, recipient)]
    if moving_actor in ("sender", "both"):
        intents.append(ActionIntent(sender, "move", Move(direction, 0)))
    if moving_actor in ("recipient", "both"):
        intents.append(ActionIntent(recipient, "move", Move(-direction, 0)))
    for order in permutations(intents):
        sim = simulation(world)
        result = step(sim, *order)
        assert all(reason is None for _, _, reason in outcomes(result))
        assert len(result.world.data.pending_messages) == int(starts_inside)
        # Later recipient movement cannot cancel an already accepted delivery.
        assert len(sim.step().world.data.received_messages) == int(starts_inside)


@pytest.mark.parametrize("action", ["extract", "deliver", "charge", "manufacture"])
def test_resource_action_and_radio_both_apply_with_existing_accounting(action: str) -> None:
    world, base = fixture(
        empty_world(),
        1,
        1,
        STORAGE.make(Storage(6, 20)),
        FABRICATOR.make(Fabricator()),
        CHARGER.make(Charger(6)),
        RADIO.make(Radio(3)),
    )
    world, worker = mobile(world, 2, 1)
    world = world.replace_component(worker, CARGO.make(Cargo(2, 4)))
    world = world.replace_component(worker, BATTERY.make(Battery(18, 24)))
    world, deposit = fixture(world, 2, 2, DEPOSIT.make(Deposit(5)))
    actor = base if action == "manufacture" else worker
    recipient = worker if action == "manufacture" else base
    args = {
        "extract": Extract(deposit),
        "deliver": Deliver(base, 2),
        "charge": Charge(base),
        "manufacture": Manufacture(0, 1),
    }[action]
    for order in permutations((ActionIntent(actor, action, args), send(actor, recipient))):
        result = step(simulation(world), *order)
        assert all(reason is None for _, _, reason in outcomes(result))
        assert len(result.world.data.pending_messages) == 1
        base_entity, worker_entity, deposit_entity = result.world.data.entities[:3]
        assert worker_entity.get_component(BATTERY) == Battery(
            {"extract": 16, "deliver": 18, "charge": 24, "manufacture": 18}[action], 24
        )
        assert worker_entity.get_component(CARGO) == Cargo(
            {"extract": 3, "deliver": 0, "charge": 2, "manufacture": 2}[action], 4
        )
        assert base_entity.get_component(STORAGE) == Storage(
            {"extract": 6, "deliver": 8, "charge": 6, "manufacture": 0}[action], 20
        )
        assert deposit_entity.get_component(DEPOSIT) == Deposit(4 if action == "extract" else 5)
        assert result.world.data.next_entity_id == (5 if action == "manufacture" else 4)


def test_manufactured_entity_cannot_receive_a_same_tick_transmission() -> None:
    world, base = fixture(
        empty_world(),
        1,
        1,
        STORAGE.make(Storage(6, 20)),
        FABRICATOR.make(Fabricator()),
        RADIO.make(Radio(3)),
    )
    child = world.next_entity_id
    for order in permutations(
        (ActionIntent(base, "manufacture", Manufacture(1, 0)), send(base, child))
    ):
        result = step(simulation(world), *order)
        assert all(reason is None for _, _, reason in outcomes(result))
        assert result.world.data.get_entity(child) is not None
        assert result.world.data.pending_messages == ()


def test_move_contention_still_rejects_all_while_both_radios_send() -> None:
    world, first = mobile(empty_world(), 1, 1)
    world, second = mobile(world, 3, 1)
    result = step(
        simulation(world),
        ActionIntent(first, "move", Move(1, 0)),
        send(first, second),
        ActionIntent(second, "move", Move(-1, 0)),
        send(second, first),
    )
    assert outcomes(result) == [
        (first, "move", "destination_conflict"),
        (first, "transmit", None),
        (second, "move", "destination_conflict"),
        (second, "transmit", None),
    ]
    assert result.world.data.entities == world.entities
    assert len(result.world.data.pending_messages) == 2
