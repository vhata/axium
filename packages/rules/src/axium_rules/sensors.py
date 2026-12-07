"""Trusted passive grid visibility. No maps or exploration policies live here."""

from typing import Literal

from axium_protocol import CameraView, VisibleCell, VisibleEntity
from axium_rules import RulesWorld
from axium_rules.resources import CHARGER, DEPOSIT, FABRICATOR, STORAGE
from axium_rules.spatial import CAMERA, POSITION, Position, is_blocking
from axium_rules.terrain import GridTerrain


def line_of_sight(terrain: GridTerrain, origin: Position, target: Position) -> bool:
    """Center-to-center supercover ray, using integer comparisons only.

    Every touched intermediate cell must be traversable. At an exact corner
    both side cells are touched, so either wall blocks diagonal peeking.
    The target itself may be a wall: its near face remains observable.
    Entities do not occlude. Endpoints must be in the grid.
    """
    if not terrain.contains(origin.x, origin.y) or not terrain.contains(target.x, target.y):
        raise ValueError("visibility endpoints must be in the grid")
    x, y = origin.x, origin.y
    dx, dy = abs(target.x - x), abs(target.y - y)
    sx = 1 if target.x > x else -1
    sy = 1 if target.y > y else -1
    ix = iy = 0
    while ix < dx or iy < dy:
        # Compare the next vertical and horizontal boundary crossing times.
        crossing = (1 + 2 * ix) * dy - (1 + 2 * iy) * dx
        if crossing == 0:
            if not terrain.is_traversable(x + sx, y) or not terrain.is_traversable(x, y + sy):
                return False
            x, y = x + sx, y + sy
            ix, iy = ix + 1, iy + 1
        elif crossing < 0:
            x, ix = x + sx, ix + 1
        else:
            y, iy = y + sy, iy + 1
        if (x, y) != (target.x, target.y) and not terrain.is_traversable(x, y):
            return False
    return True


def camera_view(world: RulesWorld, entity_id: int) -> CameraView | None:
    """Return fresh visible DTOs only; omission carries no historical knowledge."""
    actor = world.get_entity(entity_id)
    if actor is None:
        raise ValueError("deployment entity does not exist")
    camera, origin = actor.get_operational_component(CAMERA), actor.get_component(POSITION)
    if camera is None or origin is None:
        return None
    terrain = world.terrain
    if terrain is None:
        raise ValueError("camera requires grid terrain")
    cells: list[VisibleCell] = []
    visible: set[Position] = set()
    for y in range(max(0, origin.y - camera.range), min(terrain.size, origin.y + camera.range + 1)):
        for x in range(
            max(0, origin.x - camera.range), min(terrain.size, origin.x + camera.range + 1)
        ):
            position = Position(x, y)
            if line_of_sight(terrain, origin, position):
                visible.add(position)
                cells.append(
                    {"position": {"x": x, "y": y}, "traversable": terrain.is_traversable(x, y)}
                )
    entities: list[VisibleEntity] = []
    for entity in world.entities:
        entity_position = entity.get_component(POSITION)
        if entity.id != entity_id and entity_position is not None and entity_position in visible:
            visible_entity: VisibleEntity = {
                "entity_id": entity.id,
                "position": {"x": entity_position.x, "y": entity_position.y},
            }
            if not is_blocking(entity):
                visible_entity["blocking"] = False
            services: list[Literal["charging", "deposit", "manufacturing", "storage"]] = []
            if entity.get_operational_component(CHARGER) is not None:
                services.append("charging")
            if entity.get_operational_component(DEPOSIT) is not None:
                services.append("deposit")
            if entity.get_operational_component(FABRICATOR) is not None:
                services.append("manufacturing")
            if entity.get_operational_component(STORAGE) is not None:
                services.append("storage")
            if services:
                visible_entity["services"] = services
            entities.append(visible_entity)
    return {"range": camera.range, "cells": cells, "entities": entities}
