from collections import UserString
from dataclasses import dataclass
from random import Random

import pytest

from axium_engine import Event, Simulation, WorldState
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    ActionOutcome,
    Component,
    ComponentType,
    Entity,
    PreparedTick,
    Registry,
    Rejection,
    RulesWorld,
    ValidatedAction,
)


@dataclass(frozen=True)
class Counter:
    value: int = 0


@dataclass(frozen=True)
class Add:
    amount: int


COUNTER = ComponentType("counter", Counter, ("count",))


def validate_add(world: RulesWorld, actor: Entity, args: Add) -> Rejection | None:
    counter = actor.get_component(COUNTER)
    assert counter is not None
    if args.amount <= 0:
        return Rejection("nonpositive_amount")
    if counter.value + args.amount > 10:
        return Rejection("counter_limit")
    return None


def add(world: RulesWorld, actor: Entity, args: Add, rng: Random) -> ActionEffect:
    counter = actor.get_component(COUNTER)
    assert counter is not None
    updated = world.replace_component(actor.id, COUNTER.make(Counter(counter.value + args.amount)))
    return ActionEffect(updated, (Event("added", (("amount", args.amount),)),))


def remove(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
    return ActionEffect(world.remove_component(actor.id, "counter"))


ADD = ActionDefinition("add", Add, add, ("count",), validate_add)
REMOVE = ActionDefinition("remove", type(None), remove, ("count",))
REGISTRY = Registry("test-actions-v1", (COUNTER,), (REMOVE, ADD))


def simulation(registry: Registry = REGISTRY) -> Simulation[RulesWorld, PreparedTick]:
    world, _ = RulesWorld().create_entity((COUNTER.make(Counter()),))
    return Simulation(
        world, seed=42, ruleset_version=registry.version, transition=registry.transition
    )


def outcome_fields(events: tuple[Event, ...]) -> list[dict[str, object]]:
    return [dict(event.fields) for event in events if event.kind == "action_outcome"]


def test_registry_order_capabilities_and_configuration_errors() -> None:
    variant = ComponentType("alternate", Counter, ("count", "inspect"))
    registry = Registry("v1", (COUNTER, variant), (REMOVE, ADD))
    assert tuple(definition.key for definition in registry.components) == ("alternate", "counter")
    assert tuple(definition.key for definition in registry.actions) == ("add", "remove")
    entity = Entity(1, (variant.make(Counter()), COUNTER.make(Counter())))
    assert registry.capabilities(entity) == ("count", "inspect")
    with pytest.raises(ValueError, match="duplicate component"):
        Registry("v1", (COUNTER, COUNTER))
    with pytest.raises(ValueError, match="duplicate action"):
        Registry("v1", (COUNTER,), (ADD, ADD))
    with pytest.raises(ValueError, match="undeclared capability"):
        Registry("v1", (), (ADD,))


def test_preparation_separates_intents_accepted_inputs_and_rejections() -> None:
    sim = simulation()
    before = sim.snapshot()
    batch = REGISTRY.prepare(
        sim.world,
        (ActionIntent(1, "add", Add(3)), ActionIntent(1, "unknown")),
    )
    assert isinstance(batch.entries[0], ValidatedAction)
    assert isinstance(batch.entries[1], ActionOutcome)
    assert batch.entries[1].reason == "unknown_action"
    assert sim.snapshot() == before
    result = sim.step((batch,))
    assert result.world.data.entities[0].get_component(COUNTER) == Counter(3)
    assert [event.event.kind for event in result.events] == [
        "action_outcome",
        "added",
        "action_outcome",
    ]
    assert [event.index for event in result.events] == [0, 1, 2]
    assert all(event.tick == 1 for event in result.events)


@pytest.mark.parametrize(
    ("intent", "reason"),
    [
        (ActionIntent(1, "unknown"), "unknown_action"),
        (ActionIntent(99, "add", Add(1)), "unknown_entity"),
        (ActionIntent(1, "add", "wrong type"), "invalid_arguments"),
        (ActionIntent(1, "add", Add(-1)), "nonpositive_amount"),
        (ActionIntent(True, "add", Add(1)), "invalid_actor"),
        (ActionIntent(0, "add", Add(1)), "invalid_actor"),
        (ActionIntent(1.0, "add", Add(1)), "invalid_actor"),  # type: ignore[arg-type]
    ],
)
def test_invalid_actions_do_not_stop_valid_actions(intent: ActionIntent, reason: str) -> None:
    sim = simulation()
    result = sim.step((REGISTRY.prepare(sim.world, (intent, ActionIntent(1, "add", Add(2)))),))
    fields = outcome_fields(tuple(event.event for event in result.events))
    assert [(entry["input_index"], entry["status"], entry["reason"]) for entry in fields] == [
        (0, "rejected", reason),
        (1, "applied", None),
    ]
    assert result.world.tick == 1
    assert result.world.data.entities[0].get_component(COUNTER) == Counter(2)


def test_capability_removal_rejects_a_previously_validated_action() -> None:
    sim = simulation()
    batch = REGISTRY.prepare(sim.world, (ActionIntent(1, "remove"), ActionIntent(1, "add", Add(2))))
    assert all(isinstance(entry, ValidatedAction) for entry in batch.entries)
    result = sim.step((batch,))
    fields = outcome_fields(tuple(event.event for event in result.events))
    assert [(entry["status"], entry["reason"]) for entry in fields] == [
        ("applied", None),
        ("rejected", "missing_capability"),
    ]
    assert result.world.data.entities[0].components == ()


def test_execution_rechecks_state_preconditions_in_submission_order() -> None:
    sim = simulation()
    batch = REGISTRY.prepare(
        sim.world, (ActionIntent(1, "add", Add(7)), ActionIntent(1, "add", Add(5)))
    )
    assert all(isinstance(entry, ValidatedAction) for entry in batch.entries)
    result = sim.step((batch,))
    assert result.world.data.entities[0].get_component(COUNTER) == Counter(7)
    assert (
        outcome_fields(tuple(event.event for event in result.events))[1]["reason"]
        == "counter_limit"
    )


def test_starting_state_rejections_are_not_resurrected_by_an_earlier_action() -> None:
    def attach(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        return ActionEffect(world.attach_component(actor.id, COUNTER.make(Counter())))

    registry = Registry(
        "attach-test-v1", (COUNTER,), (ADD, ActionDefinition("attach", type(None), attach))
    )
    world, _ = RulesWorld().create_entity()
    sim = Simulation(
        world, seed=0, ruleset_version=registry.version, transition=registry.transition
    )
    result = sim.step(
        (registry.prepare(sim.world, (ActionIntent(1, "attach"), ActionIntent(1, "add", Add(1)))),)
    )
    assert result.world.data.entities[0].get_component(COUNTER) == Counter()
    assert (
        outcome_fields(tuple(event.event for event in result.events))[1]["reason"]
        == "missing_capability"
    )


def test_rejected_mutable_arguments_are_not_retained_in_prepared_inputs() -> None:
    @dataclass(frozen=True)
    class MutableArguments:
        items: list[int]

    def never_called(
        world: RulesWorld, actor: Entity, args: MutableArguments, rng: Random
    ) -> ActionEffect:
        pytest.fail("mutable arguments must not reach a handler")

    registry = Registry(
        "mutable-test-v1", (COUNTER,), (ActionDefinition("bad", MutableArguments, never_called),)
    )
    sim = simulation(registry)
    args = MutableArguments([1])
    batch = registry.prepare(sim.world, (ActionIntent(1, "bad", args),))
    args.items.append(2)
    assert batch.entries == (ActionOutcome(0, 1, "bad", "rejected", "invalid_arguments"),)
    sim.step((batch,))


def test_mutable_action_keys_are_rejected_and_not_retained() -> None:
    sim = simulation()
    key = UserString("add")
    intent = ActionIntent(1, key, Add(3))  # type: ignore[arg-type]
    batch = REGISTRY.prepare(sim.world, (intent,))
    assert batch.entries == (ActionOutcome(0, 1, None, "rejected", "unknown_action"),)
    key.data = "remove"
    result = sim.step((batch,))
    assert result.world.data.entities[0].get_component(COUNTER) == Counter()
    assert outcome_fields(tuple(event.event for event in result.events))[0]["action"] is None


def test_stale_world_or_ruleset_batches_fail_without_advancing() -> None:
    sim = simulation()
    batch = REGISTRY.prepare(sim.world, (ActionIntent(1, "add", Add(1)),))
    sim.step()
    before = sim.snapshot()
    with pytest.raises(ValueError, match="starting world"):
        sim.step((batch,))
    assert sim.snapshot() == before

    other = Registry("other-version", (COUNTER,), (ADD, REMOVE))
    wrong_rules = other.prepare(sim.world, ())
    with pytest.raises(ValueError, match="ruleset"):
        sim.step((wrong_rules,))
    different_data = WorldState(sim.world.tick, RulesWorld())
    wrong_world = REGISTRY.prepare(different_data, ())
    with pytest.raises(ValueError, match="starting world"):
        sim.step((wrong_world,))
    assert sim.snapshot() == before


def test_expected_handler_rejection_discards_provisional_state_and_random_draws() -> None:
    def reject(world: RulesWorld, actor: Entity, args: None, rng: Random) -> Rejection:
        rng.randrange(1000)
        world.replace_component(actor.id, COUNTER.make(Counter(999)))
        return Rejection("declined")

    def draw(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        return ActionEffect(
            world.replace_component(actor.id, COUNTER.make(Counter(rng.randrange(1000))))
        )

    registry = Registry(
        "rng-test-v1",
        (COUNTER,),
        (
            ActionDefinition("reject", type(None), reject),
            ActionDefinition("draw", type(None), draw),
        ),
    )
    sim, control = simulation(registry), simulation(registry)
    sim.step((registry.prepare(sim.world, (ActionIntent(1, "reject"), ActionIntent(1, "draw"))),))
    control.step((registry.prepare(control.world, (ActionIntent(1, "draw"),)),))
    assert sim.snapshot() == control.snapshot()


def test_unexpected_handler_exception_rolls_back_the_entire_tick() -> None:
    def fail(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        rng.random()
        raise RuntimeError("broken trusted rule")

    registry = Registry(
        "failure-test-v1", (COUNTER,), (ADD, ActionDefinition("fail", type(None), fail))
    )
    sim = simulation(registry)
    before = sim.snapshot()
    batch = registry.prepare(sim.world, (ActionIntent(1, "add", Add(3)), ActionIntent(1, "fail")))
    with pytest.raises(RuntimeError, match="broken trusted rule"):
        sim.step((batch,))
    assert sim.snapshot() == before
    sim.step((registry.prepare(sim.world, (ActionIntent(1, "add", Add(3)),)),))
    assert sim.world.data.entities[0].get_component(COUNTER) == Counter(3)


def test_trusted_handler_cannot_accidentally_install_unregistered_state() -> None:
    def bad_effect(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        return ActionEffect(world.attach_component(actor.id, Component("undeclared", 1)))

    registry = Registry(
        "bad-world-v1", (COUNTER,), (ActionDefinition("bad", type(None), bad_effect),)
    )
    sim = simulation(registry)
    before = sim.snapshot()
    with pytest.raises(ValueError, match="unregistered component"):
        sim.step((registry.prepare(sim.world, (ActionIntent(1, "bad"),)),))
    assert sim.snapshot() == before
