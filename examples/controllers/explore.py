"""Standalone camera explorer, using protocol-v3 JSON and its own memory only.

The host starts a fresh process each tick. This program remembers observed
terrain, then breadth-first searches known floor for the nearest unvisited
cell. Unknown cells are never assumed safe. Direction ties are E/S/W/N.
"""

import json
import sys
from collections import deque
from typing import cast

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
type Cell = tuple[int, int]
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def position(value: JsonValue) -> Cell:
    assert isinstance(value, dict)
    x, y = value["x"], value["y"]
    assert type(x) is int and type(y) is int
    return x, y


def next_step(
    here: Cell, terrain: dict[Cell, bool], visited: set[Cell], occupied: set[Cell]
) -> Cell | None:
    """Route around known walls to new floor, backtracking when needed."""
    pending = deque([here])
    first_steps: dict[Cell, Cell | None] = {here: None}
    while pending:
        cell = pending.popleft()
        if cell not in visited:
            return first_steps[cell]
        for dx, dy in DIRECTIONS:
            neighbor = cell[0] + dx, cell[1] + dy
            if (
                terrain.get(neighbor, False)
                and neighbor not in occupied
                and neighbor not in first_steps
            ):
                first_steps[neighbor] = neighbor if cell == here else first_steps[cell]
                pending.append(neighbor)
    return None


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if request["protocol_version"] != 3:
        raise ValueError("explore requires protocol version 3")
    observation, capabilities = request["observation"], request["capabilities"]
    assert isinstance(observation, dict) and isinstance(capabilities, list)
    memory = request["memory"]
    memory = memory if isinstance(memory, dict) and memory.get("version") == 1 else {}
    terrain: dict[Cell, bool] = {}
    visited: set[Cell] = set()
    old_cells, old_visits = memory.get("cells", []), memory.get("visited", [])
    # This is our own versioned memory, not an authoritative map or SDK object.
    assert isinstance(old_cells, list) and isinstance(old_visits, list)
    for item in old_cells:
        assert isinstance(item, dict) and type(item["traversable"]) is bool
        terrain[position(item["position"])] = item["traversable"]
    for item in old_visits:
        visited.add(position(item))
    current = observation["position"]
    here = None if current is None else position(current)
    if here is not None:
        visited.add(here)
    camera = observation.get("camera")
    occupied: set[Cell] = set()
    available = "grid.camera" in capabilities and isinstance(camera, dict)
    if available:
        assert isinstance(camera, dict)
        cells, entities = camera["cells"], camera["entities"]
        assert isinstance(cells, list) and isinstance(entities, list)
        for item in cells:
            assert isinstance(item, dict) and type(item["traversable"]) is bool
            terrain[position(item["position"])] = item["traversable"]
        for item in entities:
            assert isinstance(item, dict)
            if item.get("blocking", True):
                occupied.add(position(item["position"]))
    actions: list[JsonValue] = []
    if available and here is not None and "grid.move" in capabilities:
        destination = next_step(here, terrain, visited, occupied)
        if destination is not None:
            actions.append(
                {
                    "action": "move",
                    "arguments": {"dx": destination[0] - here[0], "dy": destination[1] - here[1]},
                }
            )
    remembered: list[JsonValue] = [
        {"position": {"x": x, "y": y}, "traversable": terrain[x, y]}
        for x, y in sorted(terrain, key=lambda cell: (cell[1], cell[0]))
    ]
    visits: list[JsonValue] = [
        {"x": x, "y": y} for x, y in sorted(visited, key=lambda cell: (cell[1], cell[0]))
    ]
    return {
        "protocol_version": 3,
        "actions": actions,
        "memory": {"version": 1, "cells": remembered, "visited": visits},
    }


if __name__ == "__main__":
    incoming = cast(dict[str, JsonValue], json.load(sys.stdin))
    print(json.dumps(decide(incoming), separators=(",", ":")))
