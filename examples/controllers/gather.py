"""Standalone protocol-v4 gathering software; only observations and own memory.

Known floor is searched in east/south/west/north order. The safe policy keeps
energy for a known route to charging reach plus two units of reserve; the
reckless comparison deliberately ignores that reserve. Neither policy has a
map seed, remote inventory, privileged query or persistent Python process.
"""

from __future__ import annotations

import json
import sys
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
type Cell = tuple[int, int]
type Route = tuple[Cell, ...]
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
MOVE_ENERGY = 1
EXTRACT_ENERGY = 2
RETURN_RESERVE = 2


def point(value: JsonValue) -> Cell:
    assert isinstance(value, dict)
    x, y = value["x"], value["y"]
    assert type(x) is int and type(y) is int
    return x, y


def coordinate(cell: Cell) -> dict[str, JsonValue]:
    return {"x": cell[0], "y": cell[1]}


def distance(one: Cell, two: Cell) -> int:
    return abs(one[0] - two[0]) + abs(one[1] - two[1])


def route(
    origin: Cell,
    terrain: dict[Cell, bool],
    occupied: set[Cell],
    goal: Callable[[Cell], bool],
) -> Route | None:
    """Shortest path through known floor, never treating unknown cells as safe."""
    pending = deque([origin])
    parent: dict[Cell, Cell | None] = {origin: None}
    while pending:
        cell = pending.popleft()
        if goal(cell):
            path = []
            while cell != origin:
                path.append(cell)
                previous = parent[cell]
                assert previous is not None
                cell = previous
            return tuple(reversed(path))
        for dx, dy in DIRECTIONS:
            neighbor = cell[0] + dx, cell[1] + dy
            if terrain.get(neighbor, False) and neighbor not in occupied and neighbor not in parent:
                parent[neighbor] = cell
                pending.append(neighbor)
    return None


@dataclass
class Knowledge:
    terrain: dict[Cell, bool]
    visited: set[Cell]
    deposits: dict[int, dict[str, JsonValue]]

    @classmethod
    def restore(cls, memory: dict[str, JsonValue]) -> Knowledge:
        result = cls({}, set(), {})
        if memory.get("version") != 1:
            return result
        cells, visits, deposits = (
            memory.get("cells", []),
            memory.get("visited", []),
            memory.get("deposits", []),
        )
        assert isinstance(cells, list) and isinstance(visits, list) and isinstance(deposits, list)
        for cell in cells:
            assert isinstance(cell, dict) and type(cell["traversable"]) is bool
            result.terrain[point(cell["position"])] = cell["traversable"]
        result.visited = {point(cell) for cell in visits}
        for deposit in deposits:
            assert isinstance(deposit, dict) and type(deposit["entity_id"]) is int
            result.deposits[deposit["entity_id"]] = dict(deposit)
        return result

    def observe(self, observation: dict[str, JsonValue], here: Cell) -> set[Cell]:
        self.terrain[here] = True  # Own position legitimately establishes this floor cell.
        self.visited.add(here)
        occupied: set[Cell] = set()
        camera = observation.get("camera")
        if isinstance(camera, dict):
            cells, entities = camera["cells"], camera["entities"]
            assert isinstance(cells, list) and isinstance(entities, list)
            visible = set()
            visible_deposits = set()
            for cell in cells:
                assert isinstance(cell, dict) and type(cell["traversable"]) is bool
                position = point(cell["position"])
                self.terrain[position] = cell["traversable"]
                visible.add(position)
            for entity in entities:
                assert isinstance(entity, dict) and type(entity["entity_id"]) is int
                position = point(entity["position"])
                if entity.get("blocking", True):
                    occupied.add(position)
                services = entity.get("services", [])
                assert isinstance(services, list)
                if "deposit" in services:
                    entity_id = entity["entity_id"]
                    visible_deposits.add(entity_id)
                    old = self.deposits.get(entity_id, {})
                    self.deposits[entity_id] = {
                        "entity_id": entity_id,
                        "position": coordinate(position),
                        "amount": old.get("amount"),
                    }
            for entity_id, deposit in tuple(self.deposits.items()):
                if point(deposit["position"]) in visible and entity_id not in visible_deposits:
                    del self.deposits[entity_id]
        nearby = observation.get("nearby", [])
        assert isinstance(nearby, list)
        for contact in nearby:
            assert isinstance(contact, dict)
            contact_deposit = contact.get("deposit")
            if isinstance(contact_deposit, dict):
                contact_id, amount = contact["entity_id"], contact_deposit["amount"]
                assert type(contact_id) is int and type(amount) is int
                self.deposits[contact_id] = {
                    "entity_id": contact_id,
                    "position": coordinate(point(contact["position"])),
                    "amount": amount,
                }
        return occupied

    def memory(self, home: dict[str, JsonValue], policy: str, mode: str) -> dict[str, JsonValue]:
        return {
            "version": 1,
            "home": dict(home),
            "policy": policy,
            "mode": mode,
            "cells": [
                {"position": coordinate(cell), "traversable": self.terrain[cell]}
                for cell in sorted(self.terrain, key=lambda item: (item[1], item[0]))
            ],
            "visited": [coordinate(cell) for cell in sorted(self.visited)],
            "deposits": [self.deposits[entity_id] for entity_id in sorted(self.deposits)],
        }


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if request["protocol_version"] != 4:
        raise ValueError("gather requires protocol version 4")
    observation, capabilities = request["observation"], request["capabilities"]
    assert isinstance(observation, dict) and isinstance(capabilities, list)
    memory = request["memory"]
    memory = memory if isinstance(memory, dict) else {}
    home = memory.get("home")
    current, battery, cargo = (
        observation["position"],
        observation.get("battery"),
        observation.get("cargo"),
    )
    if (
        not isinstance(home, dict)
        or current is None
        or not isinstance(battery, dict)
        or not isinstance(cargo, dict)
    ):
        return {
            "protocol_version": 4,
            "actions": [],
            "memory": memory,
            "diagnostics": ["Home instructions, own position, battery and cargo are required."],
        }
    home_id = home["entity_id"]
    assert type(home_id) is int
    home_position, here = point(home["position"]), point(current)
    charge, capacity, amount, cargo_capacity = (
        battery["charge"],
        battery["capacity"],
        cargo["amount"],
        cargo["capacity"],
    )
    assert type(charge) is int and type(capacity) is int
    assert type(amount) is int and type(cargo_capacity) is int
    policy = "reckless" if memory.get("policy") == "reckless" else "safe"
    mode = "return" if memory.get("mode") == "return" else "gather"
    knowledge = Knowledge.restore(memory)
    occupied = knowledge.observe(observation, here)
    home_route = route(
        here, knowledge.terrain, occupied, lambda cell: distance(cell, home_position) <= 1
    )

    def finish(
        action: dict[str, JsonValue] | None = None, diagnostic: str = ""
    ) -> dict[str, JsonValue]:
        return {
            "protocol_version": 4,
            "actions": [] if action is None else [action],
            "memory": knowledge.memory(home, policy, mode),
            "diagnostics": [diagnostic] if diagnostic else [],
        }

    def action(name: str, arguments: dict[str, JsonValue]) -> dict[str, JsonValue]:
        return {"action": name, "arguments": arguments}

    def movement(path: Route | None) -> dict[str, JsonValue] | None:
        if path and "grid.move" in capabilities and charge >= MOVE_ENERGY:
            destination = path[0]
            return action("move", {"dx": destination[0] - here[0], "dy": destination[1] - here[1]})
        return None

    nearby = observation.get("nearby", [])
    assert isinstance(nearby, list)
    home_contact = next(
        (item for item in nearby if isinstance(item, dict) and item["entity_id"] == home_id), {}
    )
    assert isinstance(home_contact, dict)
    at_home = distance(here, home_position) <= 1
    if at_home:
        storage, charger = home_contact.get("storage"), home_contact.get("charger")
        if amount:
            if "resource.deliver" not in capabilities or not isinstance(storage, dict):
                return finish(diagnostic="Home storage is not locally available.")
            stored, room = storage["amount"], storage["capacity"]
            assert type(stored) is int and type(room) is int
            delivered = min(amount, room - stored)
            if delivered:
                mode = "return"
                return finish(action("deliver", {"target": home_id, "amount": delivered}))
            return finish(diagnostic="Waiting for space in home storage.")
        if charge < capacity:
            if "resource.charge" in capabilities and isinstance(charger, dict):
                mode = "return"
                return finish(action("charge", {"target": home_id}))
            return finish(diagnostic="Home charging is not locally available.")
        mode = "gather"

    if (
        amount >= cargo_capacity
        or "grid.camera" not in capabilities
        or "resource.extract" not in capabilities
    ):
        mode = "return"
    if home_route is None:
        return finish(diagnostic="Waiting for a known route home to clear.")
    home_energy = len(home_route) * MOVE_ENERGY
    if policy == "safe" and not at_home and charge <= home_energy + RETURN_RESERVE:
        mode = "return"
    if mode == "return":
        move = movement(home_route)
        return finish(move, "Returning to home charging reach." if move else "Unable to move home.")

    # Select the nearest known, nondepleted deposit using only remembered facts.
    destinations: list[tuple[int, int, Route]] = []
    for entity_id, deposit in knowledge.deposits.items():
        if deposit.get("amount") == 0:
            continue
        position = point(deposit["position"])

        def near_deposit(cell: Cell, target: Cell = position) -> bool:
            return distance(cell, target) <= 1

        path = route(here, knowledge.terrain, occupied, near_deposit)
        if path is not None:
            destinations.append((len(path), entity_id, path))
    for _, target, path in sorted(destinations):
        if not path:
            local = next(
                (item for item in nearby if isinstance(item, dict) and item["entity_id"] == target),
                None,
            )
            if not isinstance(local, dict) or not isinstance(local.get("deposit"), dict):
                continue
            reserve = home_energy + RETURN_RESERVE if policy == "safe" else 0
            if charge >= EXTRACT_ENERGY + reserve and amount < cargo_capacity:
                return finish(action("extract", {"target": target}))
            mode = "return"
            return finish(
                movement(home_route), "Returning before another extraction exhausts energy."
            )
        destination = path[0]
        return_path = route(
            destination,
            knowledge.terrain,
            occupied,
            lambda cell: distance(cell, home_position) <= 1,
        )
        if policy == "reckless" or (
            return_path is not None
            and charge >= MOVE_ENERGY * (1 + len(return_path)) + RETURN_RESERVE
        ):
            return finish(movement(path))

    # Exploration deliberately visits new known floor to reveal nearby unknown cells.
    exploration = route(
        here, knowledge.terrain, occupied, lambda cell: cell not in knowledge.visited
    )
    if exploration:
        return_path = route(
            exploration[0],
            knowledge.terrain,
            occupied,
            lambda cell: distance(cell, home_position) <= 1,
        )
        if policy == "reckless" or (
            return_path is not None
            and charge >= MOVE_ENERGY * (1 + len(return_path)) + RETURN_RESERVE
        ):
            return finish(movement(exploration))
    if not at_home:
        mode = "return"
        return finish(movement(home_route), "Returning when further exploration has no safe route.")
    return finish(diagnostic="No reachable unvisited floor or usable deposit is known.")


if __name__ == "__main__":
    incoming = cast(dict[str, JsonValue], json.load(sys.stdin))
    print(json.dumps(decide(incoming), separators=(",", ":")))
