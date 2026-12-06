"""The initial square-grid ruleset; trusted mechanics, not player interfaces.

Movement admits only tick-start empty destinations. Batch conflicts are
refused before effects, making the surviving position updates independent.
"""

from collections import Counter
from dataclasses import dataclass
from random import Random

from axium_engine import Event
from axium_protocol import MAX_SAFE_INTEGER
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ComponentType,
    Entity,
    Registry,
    Rejection,
    RulesWorld,
    ValidatedAction,
)


@dataclass(frozen=True)
class Position:
    x: int
    y: int

    def __post_init__(self) -> None:
        if type(self.x) is not int or type(self.y) is not int:
            raise TypeError("position coordinates must be integers")


@dataclass(frozen=True)
class Walking:
    """Hardware granting one orthogonal cell of movement per tick."""


@dataclass(frozen=True)
class Nonblocking:
    """A stationary positioned object that permits a blocker to share its cell."""


@dataclass(frozen=True)
class Camera:
    """Passive vision with an inclusive Chebyshev radius in grid cells."""

    range: int

    def __post_init__(self) -> None:
        if type(self.range) is not int:
            raise TypeError("camera range must be an integer")
        if not 1 <= self.range <= MAX_SAFE_INTEGER:
            raise ValueError("camera range must be positive and JSON interoperable")


@dataclass(frozen=True)
class Move:
    dx: int
    dy: int


POSITION = ComponentType("position", Position)
WALKING = ComponentType("walking", Walking, ("grid.move",))
CAMERA = ComponentType("camera", Camera, ("grid.camera",))
NONBLOCKING = ComponentType("nonblocking", Nonblocking)


def is_blocking(entity: Entity) -> bool:
    """Positioned entities obstruct movement unless explicitly nonblocking."""
    return entity.get_component(POSITION) is not None and entity.get_component(NONBLOCKING) is None


def _validate_world(world: RulesWorld) -> None:
    terrain = world.terrain
    if terrain is None:
        raise ValueError("the grid ruleset requires terrain")
    occupied: set[Position] = set()
    for entity in world.entities:
        if (
            entity.get_component(NONBLOCKING) is not None
            and entity.get_component(WALKING) is not None
        ):
            raise ValueError("nonblocking objects cannot have walking hardware")
        position = entity.get_component(POSITION)
        if position is None:
            continue
        if not terrain.contains(position.x, position.y):
            raise ValueError("entity position is outside the grid")
        if not terrain.is_traversable(position.x, position.y):
            raise ValueError("entity position is on impassable terrain")
        if is_blocking(entity) and position in occupied:
            raise ValueError("multiple entities occupy the same cell")
        if is_blocking(entity):
            occupied.add(position)


def _validate_move(world: RulesWorld, actor: Entity, args: Move) -> Rejection | None:
    if type(args.dx) is not int or type(args.dy) is not int or abs(args.dx) + abs(args.dy) != 1:
        return Rejection("invalid_arguments")
    position = actor.get_component(POSITION)
    if position is None:
        return Rejection("missing_position")
    destination = Position(position.x + args.dx, position.y + args.dy)
    terrain = world.terrain
    assert terrain is not None
    if not terrain.contains(destination.x, destination.y):
        return Rejection("out_of_bounds")
    if not terrain.is_traversable(destination.x, destination.y):
        return Rejection("impassable_terrain")
    if any(
        is_blocking(entity) and entity.get_component(POSITION) == destination
        for entity in world.entities
    ):
        return Rejection("occupied")
    return None


def _move(world: RulesWorld, actor: Entity, args: Move, rng: Random) -> ActionEffect:
    position = actor.get_component(POSITION)
    assert position is not None
    destination = Position(position.x + args.dx, position.y + args.dy)
    return ActionEffect(
        world.replace_component(actor.id, POSITION.make(destination)),
        (
            Event(
                "moved",
                (
                    ("entity", actor.id),
                    ("from_x", position.x),
                    ("from_y", position.y),
                    ("to_x", destination.x),
                    ("to_y", destination.y),
                ),
            ),
        ),
    )


def _movement_conflicts(
    world: RulesWorld, candidates: tuple[ValidatedAction, ...]
) -> tuple[tuple[int, Rejection], ...]:
    moves = tuple(entry for entry in candidates if entry.intent.action == "move")
    actor_counts = Counter(entry.intent.actor for entry in moves)
    destinations: dict[int, Position] = {}
    for entry in moves:
        if actor_counts[entry.intent.actor] != 1:
            continue
        actor = world.get_entity(entry.intent.actor)
        assert actor is not None
        position = actor.get_component(POSITION)
        args = entry.intent.arguments
        assert position is not None and isinstance(args, Move)
        destinations[entry.index] = Position(position.x + args.dx, position.y + args.dy)
    destination_counts = Counter(destinations.values())
    rejections = []
    for entry in moves:
        if actor_counts[entry.intent.actor] != 1:
            rejections.append((entry.index, Rejection("multiple_moves")))
        elif destination_counts[destinations[entry.index]] > 1:
            rejections.append((entry.index, Rejection("destination_conflict")))
    return tuple(rejections)


def make_registry() -> Registry:
    """A fixed movement-only ruleset; no mixed spatial mutation phases yet."""
    return Registry(
        "grid-v3",
        (POSITION, WALKING, CAMERA, NONBLOCKING),
        (ActionDefinition("move", Move, _move, ("grid.move",), _validate_move),),
        validate_world=_validate_world,
        validate_batch=_movement_conflicts,
    )
