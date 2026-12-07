"""Standalone protocol-v5 expedition with a local missing-heartbeat policy.

Only supplied observations and retained JSON memory inform decisions. The
matched wait policy keeps asking for contact; the resilient policy commits to
returning over remembered floor and preserves its findings for later reports.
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

    def observe(self, observation: dict[str, JsonValue], here: Cell, tick: int) -> set[Cell]:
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
                        "amount_tick": old.get("amount_tick"),
                        "seen_tick": tick,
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
                    "amount_tick": tick,
                    "seen_tick": tick,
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


HEARTBEAT_TIMEOUT = 6


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if request["protocol_version"] != 5:
        raise ValueError("expedition requires protocol version 5")
    tick, observation, capabilities = (
        request["tick"],
        request["observation"],
        request["capabilities"],
    )
    assert type(tick) is int and isinstance(observation, dict) and isinstance(capabilities, list)
    incoming = request["memory"]
    memory = dict(incoming) if isinstance(incoming, dict) else {}
    home, position = memory.get("home"), observation["position"]
    battery, cargo = observation.get("battery"), observation.get("cargo")
    if (
        not isinstance(home, dict)
        or position is None
        or not isinstance(battery, dict)
        or not isinstance(cargo, dict)
    ):
        return {
            "protocol_version": 5,
            "actions": [],
            "memory": memory,
            "diagnostics": ["Home instructions, position, battery and cargo are required."],
        }
    home_id = home["entity_id"]
    assert type(home_id) is int
    here, home_position = point(position), point(home["position"])
    charge, capacity, amount, cargo_capacity = (
        battery["charge"],
        battery["capacity"],
        cargo["amount"],
        cargo["capacity"],
    )
    assert (
        type(charge) is int
        and type(capacity) is int
        and type(amount) is int
        and type(cargo_capacity) is int
    )
    knowledge = Knowledge.restore(memory)
    occupied = knowledge.observe(observation, here, tick)
    policy = "wait" if memory.get("policy") == "wait" else "resilient"
    mode_value = memory.get("mode", "await_orders")
    assert isinstance(mode_value, str)
    mode: str = mode_value
    started = memory.get("started_tick", tick)
    last_heartbeat = memory.get("last_heartbeat_tick")
    assert type(started) is int and (last_heartbeat is None or type(last_heartbeat) is int)
    instruction = memory.get("instruction")
    radio = observation.get("radio")
    messages = radio.get("messages", []) if isinstance(radio, dict) else []
    assert isinstance(messages, list)
    for message in messages:
        assert isinstance(message, dict)
        sent, payload = message["sent_tick"], message["payload"]
        if (
            message["sender"] != home_id
            or not isinstance(payload, dict)
            or payload.get("kind") != "heartbeat"
        ):
            continue
        if (
            type(sent) is not int
            or not 0 <= sent <= tick
            or (last_heartbeat is not None and sent <= last_heartbeat)
        ):
            continue
        if payload.get("instruction") not in ("gather", "return"):
            continue
        last_heartbeat, instruction = sent, payload["instruction"]
    lost = tick - (last_heartbeat if last_heartbeat is not None else started) > HEARTBEAT_TIMEOUT
    was_lost = memory.get("contact_lost", False)
    losses, recontacts = memory.get("losses", 0), memory.get("recontacts", 0)
    assert type(losses) is int and type(recontacts) is int
    losses += lost and not was_lost
    recontacts += bool(was_lost) and not lost
    loss_tick = tick if lost and not was_lost else memory.get("loss_tick")
    if lost and mode != "complete":
        mode = "wait_contact" if policy == "wait" else "fallback_return"
    elif mode in ("await_orders", "wait_contact") and instruction is not None:
        mode = "gather"
    if instruction == "return" and mode not in ("fallback_return", "complete"):
        mode = "return"
    if amount >= cargo_capacity and mode not in ("fallback_return", "complete", "wait_contact"):
        mode = "return"
    home_route = route(
        here, knowledge.terrain, occupied, lambda cell: distance(cell, home_position) <= 1
    )
    at_home = distance(here, home_position) <= 1

    def action(name: str, **arguments: JsonValue) -> dict[str, JsonValue]:
        return {"action": name, "arguments": arguments}

    def move(path: Route | None) -> dict[str, JsonValue] | None:
        if path and charge >= MOVE_ENERGY and "grid.move" in capabilities:
            return action("move", dx=path[0][0] - here[0], dy=path[0][1] - here[1])
        return None

    def finish(
        physical: dict[str, JsonValue] | None = None, reason: str = ""
    ) -> dict[str, JsonValue]:
        retained = knowledge.memory(home, policy, mode)
        retained.update(
            {
                "started_tick": started,
                "last_heartbeat_tick": last_heartbeat,
                "instruction": instruction,
                "contact_lost": lost,
                "losses": losses,
                "recontacts": recontacts,
                "loss_tick": loss_tick,
                "decision": reason,
            }
        )
        actions: list[JsonValue] = [] if physical is None else [physical]
        if "radio.transmit" in capabilities and isinstance(radio, dict):
            # Summaries are intentionally small; terrain stays in onboard memory.
            # Rotate retained discoveries so reconnecting does not erase knowledge.
            discoveries = sorted(knowledge.deposits)
            discovery = (
                knowledge.deposits[discoveries[tick % len(discoveries)]] if discoveries else None
            )
            payload: dict[str, JsonValue] = {
                "kind": "telemetry",
                "observed_tick": tick,
                "position": coordinate(here),
                "energy": charge,
                "cargo": amount,
                "mode": mode,
                "contact_lost": lost,
                "losses": losses,
                "recontacts": recontacts,
                "known_cells": len(knowledge.terrain),
                "discovery": discovery,
            }
            actions.append(action("transmit", recipient=home_id, payload=payload))
        return {
            "protocol_version": 5,
            "actions": actions,
            "memory": retained,
            "diagnostics": [reason] if reason else [],
        }

    if mode in ("await_orders", "wait_contact"):
        return finish(reason="Waiting for a fresh base heartbeat; no remote state is available.")
    if home_route is None:
        return finish(reason="No clear remembered route to charging reach; waiting locally.")
    if at_home:
        contacts = observation.get("nearby", [])
        assert isinstance(contacts, list)
        contact = next(
            (item for item in contacts if isinstance(item, dict) and item["entity_id"] == home_id),
            {},
        )
        assert isinstance(contact, dict)
        if amount and "resource.deliver" in capabilities:
            storage = contact.get("storage")
            if isinstance(storage, dict):
                stored, limit = storage["amount"], storage["capacity"]
                assert type(stored) is int and type(limit) is int
                transfer = min(amount, limit - stored)
                if transfer:
                    return finish(
                        action("deliver", target=home_id, amount=transfer),
                        "Delivering retained cargo.",
                    )
            return finish(reason="Waiting for local storage capacity.")
        if mode in ("fallback_return", "return"):
            mode = "complete"
        if (
            charge < capacity
            and "resource.charge" in capabilities
            and isinstance(contact.get("charger"), dict)
        ):
            return finish(action("charge", target=home_id), "Recharging at home.")
        if mode == "complete":
            return finish(reason="Expedition complete; reporting retained discoveries.")
    if mode == "complete":
        return finish()
    reserve = len(home_route) * MOVE_ENERGY + RETURN_RESERVE
    if charge <= reserve and not at_home and mode != "fallback_return":
        mode = "return"
    if mode in ("fallback_return", "return"):
        return finish(move(home_route), "Returning with onboard map, cargo and energy reserve.")
    if "resource.extract" not in capabilities or "grid.camera" not in capabilities:
        mode = "return"
        return finish(move(home_route), "Required collection hardware is unavailable; returning.")
    targets: list[tuple[int, int, Route]] = []
    for entity_id, deposit in knowledge.deposits.items():
        if deposit.get("amount") == 0:
            continue
        target_position = point(deposit["position"])

        def near_target(cell: Cell, target: Cell = target_position) -> bool:
            return distance(cell, target) <= 1

        path = route(
            here,
            knowledge.terrain,
            occupied,
            near_target,
        )
        if path is not None:
            targets.append((len(path), entity_id, path))
    onward: Route | None
    for _, entity_id, path in sorted(targets):
        if not path:
            contacts = observation.get("nearby", [])
            assert isinstance(contacts, list)
            local = next(
                (
                    item
                    for item in contacts
                    if isinstance(item, dict)
                    and item["entity_id"] == entity_id
                    and isinstance(item.get("deposit"), dict)
                ),
                None,
            )
            if local is not None and charge >= EXTRACT_ENERGY + reserve:
                return finish(
                    action("extract", target=entity_id), "Gathering with a known return reserve."
                )
            mode = "return"
            return finish(move(home_route), "Preserving return energy instead of extracting again.")
        onward = path
        break
    else:
        onward = route(
            here, knowledge.terrain, occupied, lambda cell: cell not in knowledge.visited
        )
    if onward:
        return_path = route(
            onward[0], knowledge.terrain, occupied, lambda cell: distance(cell, home_position) <= 1
        )
        if (
            return_path is not None
            and charge >= MOVE_ENERGY * (1 + len(return_path)) + RETURN_RESERVE
        ):
            return finish(move(onward), "Continuing the instructed resource expedition.")
    mode = "return"
    return finish(move(home_route), "No further safe known route; returning.")


if __name__ == "__main__":
    print(
        json.dumps(decide(cast(dict[str, JsonValue], json.load(sys.stdin))), separators=(",", ":"))
    )
