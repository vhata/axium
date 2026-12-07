"""Trusted definitions and explicit preparation/resolution of ordered actions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from random import Random
from typing import Any, Literal

from axium_engine import Event, Transition, WorldState
from axium_rules.state import ComponentType, Entity, RulesWorld, require_immutable


@dataclass(frozen=True)
class ActionIntent:
    actor: int
    action: str
    arguments: object = None


@dataclass(frozen=True)
class Rejection:
    """An expected rule refusal, distinct from a programming exception."""

    reason: str


@dataclass(frozen=True)
class ActionEffect:
    world: RulesWorld
    events: tuple[Event, ...] = ()


def _accept(world: RulesWorld, actor: Entity, arguments: object) -> Rejection | None:
    return None


@dataclass(frozen=True)
class ActionDefinition[ArgumentsT]:
    key: str
    arguments_type: type[ArgumentsT]
    apply: Callable[[RulesWorld, Entity, ArgumentsT, Random], ActionEffect | Rejection]
    required_capabilities: tuple[str, ...] = ()
    validate: Callable[[RulesWorld, Entity, ArgumentsT], Rejection | None] = _accept

    def __post_init__(self) -> None:
        if type(self.key) is not str or not self.key:
            raise ValueError("action key must not be empty")
        if type(self.required_capabilities) is not tuple:
            raise TypeError("required capabilities must be a tuple")
        if any(type(cap) is not str or not cap for cap in self.required_capabilities):
            raise ValueError("required capabilities must not be empty names")
        if len(set(self.required_capabilities)) != len(self.required_capabilities):
            raise ValueError("duplicate required capability")


@dataclass(frozen=True)
class ValidatedAction:
    index: int
    intent: ActionIntent


@dataclass(frozen=True)
class ActionOutcome:
    index: int
    actor: int | None
    action: str | None
    status: Literal["applied", "rejected"]
    reason: str | None = None

    def as_event(self) -> Event:
        return Event(
            "action_outcome",
            (
                ("input_index", self.index),
                ("actor", self.actor),
                ("action", self.action),
                ("status", self.status),
                ("reason", self.reason),
            ),
        )


@dataclass(frozen=True)
class PreparedTick:
    """Accepted internal input: validated actions and sanitized refusal records."""

    start: WorldState[RulesWorld]
    ruleset_version: str
    entries: tuple[ValidatedAction | ActionOutcome, ...]


def _accept_world(world: RulesWorld) -> None:
    pass


def _accept_batch(
    world: RulesWorld, actions: tuple[ValidatedAction, ...]
) -> tuple[tuple[int, Rejection], ...]:
    return ()


@dataclass(frozen=True)
class Registry:
    """Fixed trusted definitions for one ruleset, never a player extension API.

    Action argument types are erased only in this heterogeneous collection;
    exact type checks precede invoking each typed validator/handler.
    """

    version: str
    components: tuple[ComponentType[object], ...] = ()
    actions: tuple[ActionDefinition[Any], ...] = ()
    validate_world: Callable[[RulesWorld], None] = _accept_world
    validate_batch: Callable[
        [RulesWorld, tuple[ValidatedAction, ...]], tuple[tuple[int, Rejection], ...]
    ] = _accept_batch

    def __post_init__(self) -> None:
        if type(self.version) is not str or not self.version:
            raise ValueError("registry version must not be empty")
        if type(self.components) is not tuple or type(self.actions) is not tuple:
            raise TypeError("registry definitions must be tuples")
        if len({item.key for item in self.components}) != len(self.components):
            raise ValueError("duplicate component key")
        if len({item.key for item in self.actions}) != len(self.actions):
            raise ValueError("duplicate action key")
        object.__setattr__(
            self, "components", tuple(sorted(self.components, key=lambda item: item.key))
        )
        object.__setattr__(self, "actions", tuple(sorted(self.actions, key=lambda item: item.key)))
        declared = {cap for component in self.components for cap in component.capabilities}
        if any(
            cap not in declared for action in self.actions for cap in action.required_capabilities
        ):
            raise ValueError("action requires an undeclared capability")

    def capabilities(self, entity: Entity) -> tuple[str, ...]:
        return tuple(
            sorted(
                {
                    capability
                    for component in entity.components
                    if component.operational
                    for capability in self._component(component.key).capabilities
                }
            )
        )

    def check_world(self, world: RulesWorld) -> None:
        for entity in world.entities:
            for component in entity.components:
                definition = self._component(component.key)
                if type(component.value) is not definition.value_type:
                    raise TypeError(f"component type mismatch: {component.key}")
        self.validate_world(world)

    def prepare(
        self, start: WorldState[RulesWorld], intents: tuple[ActionIntent, ...]
    ) -> PreparedTick:
        """Validate against one starting state, without RNG or external effects."""
        self.check_world(start.data)
        entries: list[ValidatedAction | ActionOutcome] = []
        for index, intent in enumerate(intents):
            rejection = self._validate(start.data, intent)
            if rejection is None:
                entries.append(ValidatedAction(index, intent))
            else:
                entries.append(_outcome(index, intent, rejection))
        candidates = tuple(entry for entry in entries if isinstance(entry, ValidatedAction))
        rejections = self.validate_batch(start.data, candidates)
        if type(rejections) is not tuple:
            raise TypeError("batch validation must return a tuple of indexed rejections")
        for index, rejection in rejections:
            if type(index) is not int or not 0 <= index < len(entries):
                raise ValueError("batch rejection index must identify a validated action")
            entry = entries[index]
            if not isinstance(entry, ValidatedAction):
                raise ValueError("batch cannot reject an invalid or already rejected action")
            if not isinstance(rejection, Rejection):
                raise TypeError("batch validation may only reject actions")
            entries[index] = _outcome(index, entry.intent, rejection)
        return PreparedTick(start, self.version, tuple(entries))

    def transition(
        self, world: WorldState[RulesWorld], inputs: tuple[PreparedTick, ...], rng: Random
    ) -> Transition[RulesWorld]:
        """Resolve a prepared batch in submission order, rechecking each action."""
        self.check_world(world.data)
        if not inputs:
            return Transition(world.data)
        if len(inputs) != 1:
            raise ValueError("a tick accepts exactly one prepared batch")
        batch = inputs[0]
        if batch.start != world or batch.ruleset_version != self.version:
            raise ValueError("prepared batch does not match the starting world and ruleset")
        current = world.data
        events: list[Event] = []
        for entry in batch.entries:
            if isinstance(entry, ActionOutcome):
                events.append(entry.as_event())
                continue
            intent = entry.intent
            rejection = self._validate(current, intent)
            if rejection is not None:
                events.append(_outcome(entry.index, intent, rejection).as_event())
                continue
            definition = self._action(intent.action)
            actor = current.get_entity(intent.actor)
            assert definition is not None and actor is not None
            action_rng = Random(0)
            action_rng.setstate(rng.getstate())
            effect = definition.apply(current, actor, intent.arguments, action_rng)
            if isinstance(effect, Rejection):
                events.append(_outcome(entry.index, intent, effect).as_event())
                continue
            self.check_world(effect.world)
            current = effect.world
            rng.setstate(action_rng.getstate())
            events.append(_outcome(entry.index, intent, None).as_event())
            events.extend(effect.events)
        return Transition(current, tuple(events))

    def _validate(self, world: RulesWorld, intent: ActionIntent) -> Rejection | None:
        if type(intent.actor) is not int or intent.actor < 1:
            return Rejection("invalid_actor")
        if type(intent.action) is not str:
            return Rejection("unknown_action")
        definition = self._action(intent.action)
        if definition is None:
            return Rejection("unknown_action")
        actor = world.get_entity(intent.actor)
        if actor is None:
            return Rejection("unknown_entity")
        if type(intent.arguments) is not definition.arguments_type:
            return Rejection("invalid_arguments")
        try:
            require_immutable(intent.arguments)
        except TypeError:
            return Rejection("invalid_arguments")
        capabilities = self.capabilities(actor)
        if any(cap not in capabilities for cap in definition.required_capabilities):
            return Rejection("missing_capability")
        return definition.validate(world, actor, intent.arguments)

    def _action(self, key: str) -> ActionDefinition[Any] | None:
        return next((definition for definition in self.actions if definition.key == key), None)

    def _component(self, key: str) -> ComponentType[object]:
        definition = next(
            (definition for definition in self.components if definition.key == key), None
        )
        if definition is None:
            raise ValueError(f"unregistered component: {key}")
        return definition


def _outcome(index: int, intent: ActionIntent, rejection: Rejection | None) -> ActionOutcome:
    return ActionOutcome(
        index,
        intent.actor if type(intent.actor) is int and intent.actor > 0 else None,
        intent.action if type(intent.action) is str else None,
        "applied" if rejection is None else "rejected",
        None if rejection is None else rejection.reason,
    )
