import pytest

from axium_engine import Simulation
from axium_rules import (
    ActionIntent,
    ComponentType,
    PreparedTick,
    Registry,
    RulesWorld,
    ValidatedAction,
)
from axium_rules.illustrative import COUNTER, LABEL, Add, Counter, Label, Rename, make_registry


def simulation() -> Simulation[RulesWorld, PreparedTick]:
    registry = make_registry()
    world, _ = RulesWorld().create_entity((LABEL.make(Label("original")), COUNTER.make(Counter())))
    return Simulation(
        world, seed=42, ruleset_version=registry.version, transition=registry.transition
    )


def test_composed_components_can_change_independently() -> None:
    registry = make_registry()
    sim = simulation()
    original = sim.snapshot()
    result = sim.step(
        (
            registry.prepare(
                sim.world,
                (
                    ActionIntent(1, "add_counter", Add(5)),
                    ActionIntent(1, "rename", Rename("updated")),
                    ActionIntent(1, "add_counter", Add(-2)),
                ),
            ),
        )
    )

    entity = result.world.data.entities[0]
    assert entity.get_component(COUNTER) == Counter(3)
    assert entity.get_component(LABEL) == Label("updated")
    assert original.world.data.entities[0].get_component(COUNTER) == Counter()
    assert original.world.data.entities[0].get_component(LABEL) == Label("original")
    assert result.world.data.next_entity_id == original.world.data.next_entity_id
    assert sim.snapshot().random_state == original.random_state


@pytest.mark.parametrize("amount", [0, -100, 10**100])
def test_integer_addition_has_no_arbitrary_gameplay_limits(amount: int) -> None:
    registry = make_registry()
    sim = simulation()
    result = sim.step(
        (registry.prepare(sim.world, (ActionIntent(1, "add_counter", Add(amount)),)),)
    )
    assert result.world.data.entities[0].get_component(COUNTER) == Counter(amount)


@pytest.mark.parametrize("amount", [True, 1.5, "2", None])
def test_add_rejects_malformed_fields_without_stopping_other_actions(amount: object) -> None:
    registry = make_registry()
    sim = simulation()
    bad = ActionIntent(1, "add_counter", Add(amount))  # type: ignore[arg-type]
    result = sim.step(
        (registry.prepare(sim.world, (bad, ActionIntent(1, "rename", Rename("valid")))),)
    )

    outcomes = [
        dict(event.event.fields) for event in result.events if event.event.kind == "action_outcome"
    ]
    assert [(outcome["status"], outcome["reason"]) for outcome in outcomes] == [
        ("rejected", "invalid_arguments"),
        ("applied", None),
    ]
    assert result.world.data.entities[0].get_component(COUNTER) == Counter()
    assert result.world.data.entities[0].get_component(LABEL) == Label("valid")


@pytest.mark.parametrize("text", [False, 7, None])
def test_rename_rejects_malformed_fields(text: object) -> None:
    registry = make_registry()
    sim = simulation()
    intent = ActionIntent(1, "rename", Rename(text))  # type: ignore[arg-type]
    result = sim.step((registry.prepare(sim.world, (intent,)),))
    assert dict(result.events[0].event.fields)["reason"] == "invalid_arguments"
    assert result.world.data.entities[0].get_component(LABEL) == Label("original")


def test_removing_counter_rejects_later_addition_but_preserves_label_capability() -> None:
    registry = make_registry()
    sim = simulation()
    batch = registry.prepare(
        sim.world,
        (
            ActionIntent(1, "remove_counter"),
            ActionIntent(1, "add_counter", Add(1)),
            ActionIntent(1, "rename", Rename("still available")),
        ),
    )
    assert all(isinstance(entry, ValidatedAction) for entry in batch.entries)
    result = sim.step((batch,))
    outcomes = [
        dict(event.event.fields) for event in result.events if event.event.kind == "action_outcome"
    ]
    assert [
        (outcome["input_index"], outcome["status"], outcome["reason"]) for outcome in outcomes
    ] == [
        (0, "applied", None),
        (1, "rejected", "missing_capability"),
        (2, "applied", None),
    ]
    entity = result.world.data.entities[0]
    assert entity.get_component(COUNTER) is None
    assert entity.get_component(LABEL) == Label("still available")
    assert registry.capabilities(entity) == ("label.write",)


def test_capability_grant_alone_does_not_guarantee_required_component() -> None:
    registry = make_registry()
    alternate = ComponentType("alternate", Counter, ("counter.change", "label.write"))
    registry = Registry(registry.version, (*registry.components, alternate), registry.actions)
    world, entity_id = RulesWorld().create_entity((alternate.make(Counter()),))
    sim = Simulation(
        world, seed=0, ruleset_version=registry.version, transition=registry.transition
    )
    result = sim.step(
        (
            registry.prepare(
                sim.world,
                (
                    ActionIntent(entity_id, "add_counter", Add(1)),
                    ActionIntent(entity_id, "rename", Rename("name")),
                    ActionIntent(entity_id, "remove_counter"),
                ),
            ),
        )
    )
    assert [dict(event.event.fields)["reason"] for event in result.events] == [
        "missing_component"
    ] * 3
    assert result.world.data == world
