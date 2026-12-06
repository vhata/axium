from dataclasses import FrozenInstanceError, dataclass

import pytest

from axium_engine import Simulation, Transition, WorldState
from axium_rules import Component, ComponentType, Entity, RulesWorld


@dataclass(frozen=True)
class Label:
    text: str


@dataclass(frozen=True)
class Count:
    value: int


LABEL = ComponentType("label", Label, ("rename",))
COUNT = ComponentType("count", Count)


def test_creation_allocates_stable_ordered_ids_without_mutating_old_state() -> None:
    initial = RulesWorld()
    first, one = initial.create_entity((LABEL.make(Label("one")), COUNT.make(Count(2))))
    second, two = first.create_entity()

    assert (one, two) == (1, 2)
    assert initial == RulesWorld()
    assert tuple(entity.id for entity in second.entities) == (1, 2)
    assert tuple(component.key for component in second.entities[0].components) == ("count", "label")
    assert first.next_entity_id == 2
    assert second.next_entity_id == 3


def test_component_lifecycle_returns_explicit_replacements() -> None:
    initial, entity_id = RulesWorld().create_entity()
    attached = initial.attach_component(entity_id, LABEL.make(Label("before")))
    replaced = attached.replace_component(entity_id, LABEL.make(Label("after")))
    removed = replaced.remove_component(entity_id, "label")

    assert initial.entities[0].get_component(LABEL) is None
    assert attached.entities[0].get_component(LABEL) == Label("before")
    assert replaced.entities[0].get_component(LABEL) == Label("after")
    assert removed == initial
    assert removed.get_entity(999) is None


def test_invalid_component_edits_are_explicit_errors() -> None:
    world, entity_id = RulesWorld().create_entity((LABEL.make(Label("original")),))
    with pytest.raises(ValueError, match="already attached"):
        world.attach_component(entity_id, LABEL.make(Label("duplicate")))
    with pytest.raises(KeyError, match="not attached"):
        world.replace_component(entity_id, COUNT.make(Count(1)))
    with pytest.raises(KeyError, match="not attached"):
        world.remove_component(entity_id, "missing")
    with pytest.raises(KeyError, match="unknown entity"):
        world.attach_component(99, COUNT.make(Count(1)))
    assert world.entities[0].get_component(LABEL) == Label("original")


def test_types_and_nested_immutability_are_checked() -> None:
    with pytest.raises(TypeError, match="requires Label"):
        LABEL.make(Count(1))
    with pytest.raises(TypeError, match="immutable"):
        Component("mutable", [1, 2])

    @dataclass(frozen=True)
    class ShallowFrozen:
        values: list[int]

    with pytest.raises(TypeError, match="immutable"):
        Component("shallow", ShallowFrozen([1]))
    with pytest.raises(TypeError, match="immutable"):
        Component("unordered", frozenset((1, 2)))
    with pytest.raises(TypeError, match="immutable"):
        Component("nan", float("nan"))
    with pytest.raises(FrozenInstanceError):
        Label("old").text = "new"  # type: ignore[misc]


def test_noncanonical_or_duplicate_state_is_rejected() -> None:
    with pytest.raises(ValueError, match="unique keys"):
        Entity(1, (LABEL.make(Label("a")), LABEL.make(Label("b"))))
    with pytest.raises(ValueError, match="sorted order"):
        Entity(1, (LABEL.make(Label("a")), COUNT.make(Count(1))))
    with pytest.raises(ValueError, match="unique IDs"):
        RulesWorld((Entity(1), Entity(1)), 2)
    with pytest.raises(ValueError, match="sorted order"):
        RulesWorld((Entity(2), Entity(1)), 3)
    with pytest.raises(ValueError, match="exceed"):
        RulesWorld((Entity(1),), 1)
    with pytest.raises(ValueError, match="positive integers"):
        Entity(True)


def test_creation_continues_from_kernel_snapshot() -> None:
    from random import Random

    def create(
        world: WorldState[RulesWorld], inputs: tuple[None, ...], rng: Random
    ) -> Transition[RulesWorld]:
        updated, _ = world.data.create_entity((COUNT.make(Count(world.tick)),))
        return Transition(updated)

    sim = Simulation(RulesWorld(), seed=42, ruleset_version="creation-v1", transition=create)
    list(sim.run(2))
    saved = sim.snapshot()
    restored = Simulation.from_snapshot(saved, ruleset_version="creation-v1", transition=create)

    assert list(sim.run(3)) == list(restored.run(3))
    assert sim.world.data.next_entity_id == 6
    assert saved.world.data.next_entity_id == 3
    assert sim.snapshot().random_state == saved.random_state
