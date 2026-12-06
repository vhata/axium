"""Labels and arithmetic demonstrate trusted rule contracts, not a game economy.

These components and actions are implementation examples, not player APIs.
Their registration extends the rules layer without modifying the kernel.
"""

from dataclasses import dataclass
from random import Random

from axium_engine import Event
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ComponentType,
    Entity,
    Registry,
    Rejection,
    RulesWorld,
)


@dataclass(frozen=True)
class Label:
    text: str


@dataclass(frozen=True)
class Counter:
    value: int = 0


@dataclass(frozen=True)
class Add:
    amount: int


@dataclass(frozen=True)
class Rename:
    text: str


LABEL = ComponentType("label", Label, ("label.write",))
COUNTER = ComponentType("counter", Counter, ("counter.change",))


def _validate_counter(world: RulesWorld, actor: Entity, args: object) -> Rejection | None:
    if actor.get_component(COUNTER) is None:
        return Rejection("missing_component")
    return None


def _validate_add(world: RulesWorld, actor: Entity, args: Add) -> Rejection | None:
    if type(args.amount) is not int:
        return Rejection("invalid_arguments")
    return _validate_counter(world, actor, args)


def _add(world: RulesWorld, actor: Entity, args: Add, rng: Random) -> ActionEffect:
    counter = actor.get_component(COUNTER)
    assert counter is not None
    value = counter.value + args.amount
    return ActionEffect(
        world.replace_component(actor.id, COUNTER.make(Counter(value))),
        (Event("counter_changed", (("entity", actor.id), ("value", value))),),
    )


def _validate_rename(world: RulesWorld, actor: Entity, args: Rename) -> Rejection | None:
    if type(args.text) is not str:
        return Rejection("invalid_arguments")
    if actor.get_component(LABEL) is None:
        return Rejection("missing_component")
    return None


def _rename(world: RulesWorld, actor: Entity, args: Rename, rng: Random) -> ActionEffect:
    return ActionEffect(
        world.replace_component(actor.id, LABEL.make(Label(args.text))),
        (Event("label_changed", (("entity", actor.id), ("text", args.text))),),
    )


def _remove_counter(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
    return ActionEffect(world.remove_component(actor.id, COUNTER.key))


def make_registry() -> Registry:
    """Declare an immutable set of illustrative trusted rules explicitly."""
    return Registry(
        "illustrative-v1",
        (LABEL, COUNTER),
        (
            ActionDefinition("add_counter", Add, _add, ("counter.change",), _validate_add),
            ActionDefinition("rename", Rename, _rename, ("label.write",), _validate_rename),
            ActionDefinition(
                "remove_counter",
                type(None),
                _remove_counter,
                ("counter.change",),
                _validate_counter,
            ),
        ),
    )
