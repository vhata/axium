"""Immutable state, explicit component keys and deterministic entity allocation."""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass, replace
from math import isfinite

from axium_rules.messages import RadioMessage, check_messages
from axium_rules.terrain import GridTerrain


def require_immutable(value: object) -> None:
    """Check data, not discover rules: no mutable or unordered containers.

    Frozen dataclass payloads may contain the same supported values recursively.
    This catches accidental mutable data; it does not sandbox trusted Python.
    """
    if value is None or type(value) in (str, int, bool):
        return
    if type(value) is float and isfinite(value):
        return
    if type(value) is tuple:
        for item in value:
            require_immutable(item)
        return
    if is_dataclass(value) and not isinstance(value, type):
        params = getattr(type(value), "__dataclass_params__", None)
        if params is not None and params.frozen:
            for field in fields(value):
                require_immutable(getattr(value, field.name))
            return
    raise TypeError("data must contain immutable scalars, tuples or frozen dataclass instances")


@dataclass(frozen=True)
class ComponentType[ValueT]:
    """An explicit component definition, independent of entity classes."""

    key: str
    value_type: type[ValueT]
    capabilities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.key) is not str or not self.key:
            raise ValueError("component key must not be empty")
        if type(self.capabilities) is not tuple or any(
            type(cap) is not str or not cap for cap in self.capabilities
        ):
            raise ValueError("capabilities must be a tuple of nonempty names")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("duplicate capability")

    def make(self, value: object, *, integrity: int = 1, max_integrity: int = 1) -> Component:
        if type(value) is not self.value_type:
            raise TypeError(f"{self.key} requires {self.value_type.__name__}")
        return Component(self.key, value, integrity, max_integrity)


@dataclass(frozen=True)
class Component:
    """Installed hardware and its condition; zero integrity leaves it installed."""

    key: str
    value: object
    integrity: int = 1
    max_integrity: int = 1

    def __post_init__(self) -> None:
        if type(self.key) is not str or not self.key:
            raise ValueError("component key must not be empty")
        require_immutable(self.value)
        if type(self.integrity) is not int or type(self.max_integrity) is not int:
            raise TypeError("component integrity must be integers")
        if not 0 <= self.integrity <= self.max_integrity <= 2**53 - 1 or self.max_integrity < 1:
            raise ValueError("component integrity must fit a positive interoperable maximum")

    @property
    def operational(self) -> bool:
        """The initial binary availability threshold is strictly positive integrity."""
        return self.integrity > 0


@dataclass(frozen=True)
class Entity:
    id: int
    components: tuple[Component, ...] = ()

    def __post_init__(self) -> None:
        _positive_integer(self.id)
        if type(self.components) is not tuple:
            raise TypeError("components must be a tuple")
        keys = tuple(component.key for component in self.components)
        if keys != tuple(sorted(set(keys))):
            raise ValueError("components must have unique keys in sorted order")

    def get_component[ValueT](self, definition: ComponentType[ValueT]) -> ValueT | None:
        for component in self.components:
            if component.key == definition.key:
                if type(component.value) is not definition.value_type:
                    raise TypeError(f"component type mismatch: {definition.key}")
                return component.value
        return None

    def get_operational_component[ValueT](self, definition: ComponentType[ValueT]) -> ValueT | None:
        """Read functioning hardware while get_component still reports installation."""
        for component in self.components:
            if component.key == definition.key and not component.operational:
                return None
        return self.get_component(definition)


@dataclass(frozen=True)
class RulesWorld:
    entities: tuple[Entity, ...] = ()
    next_entity_id: int = 1
    terrain: GridTerrain | None = None
    pending_messages: tuple[RadioMessage, ...] = ()
    received_messages: tuple[RadioMessage, ...] = ()

    def __post_init__(self) -> None:
        check_messages(self.pending_messages)
        check_messages(self.received_messages)
        if (
            self.pending_messages
            and self.received_messages
            and (
                self.pending_messages[0].delivery_tick
                != self.received_messages[0].delivery_tick + 1
            )
        ):
            raise ValueError("pending messages must follow the received delivery cohort")
        if self.terrain is not None and type(self.terrain) is not GridTerrain:
            raise TypeError("terrain must be GridTerrain or None")
        _positive_integer(self.next_entity_id)
        if type(self.entities) is not tuple:
            raise TypeError("entities must be a tuple")
        ids = tuple(entity.id for entity in self.entities)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("entities must have unique IDs in sorted order")
        if ids and self.next_entity_id <= ids[-1]:
            raise ValueError("next_entity_id must exceed all existing IDs")

    def get_entity(self, entity_id: int) -> Entity | None:
        return next((entity for entity in self.entities if entity.id == entity_id), None)

    def create_entity(self, components: tuple[Component, ...] = ()) -> tuple[RulesWorld, int]:
        """Allocate the next ID without RNG use; caller retains the returned world."""
        entity = Entity(self.next_entity_id, tuple(sorted(components, key=lambda item: item.key)))
        return (
            replace(
                self, entities=(*self.entities, entity), next_entity_id=self.next_entity_id + 1
            ),
            entity.id,
        )

    def attach_component(self, entity_id: int, component: Component) -> RulesWorld:
        entity = self._require_entity(entity_id)
        if any(item.key == component.key for item in entity.components):
            raise ValueError(f"component already attached: {component.key}")
        components = tuple(sorted((*entity.components, component), key=lambda item: item.key))
        return self._replace_entity(Entity(entity_id, components))

    def replace_component(self, entity_id: int, component: Component) -> RulesWorld:
        entity = self._require_component(entity_id, component.key)
        # Updating payload (balances, position, etc.) must never repair hardware.
        components = tuple(
            replace(item, value=component.value) if item.key == component.key else item
            for item in entity.components
        )
        return self._replace_entity(Entity(entity_id, components))

    def set_integrity(self, entity_id: int, key: str, integrity: int) -> RulesWorld:
        """Explicit trusted condition update, separate from payload replacement/removal."""
        entity = self._require_component(entity_id, key)
        components = tuple(
            replace(item, integrity=integrity) if item.key == key else item
            for item in entity.components
        )
        return self._replace_entity(Entity(entity_id, components))

    def remove_component(self, entity_id: int, key: str) -> RulesWorld:
        entity = self._require_component(entity_id, key)
        return self._replace_entity(
            Entity(entity_id, tuple(item for item in entity.components if item.key != key))
        )

    def _require_entity(self, entity_id: int) -> Entity:
        entity = self.get_entity(entity_id)
        if entity is None:
            raise KeyError(f"unknown entity: {entity_id}")
        return entity

    def _require_component(self, entity_id: int, key: str) -> Entity:
        entity = self._require_entity(entity_id)
        if not any(item.key == key for item in entity.components):
            raise KeyError(f"component not attached: {key}")
        return entity

    def _replace_entity(self, replacement: Entity) -> RulesWorld:
        return replace(
            self,
            entities=tuple(
                replacement if entity.id == replacement.id else entity for entity in self.entities
            ),
        )


def _positive_integer(value: int) -> None:
    if type(value) is not int or value < 1:
        raise ValueError("entity IDs must be positive integers")
