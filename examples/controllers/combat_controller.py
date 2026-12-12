"""Independent protocol-v5 expedition, territorial guard and repair-base policies.

Run with one role argument. Each deployment has its own process and JSON memory;
the shared source is ordinary player software, not a shared-memory channel.
All navigation uses observed floor. A guard challenges observed armed entrants
near its instructed post; there is no engine-provided friend or enemy label.
"""

from __future__ import annotations

import json
import sys
from collections import deque
from collections.abc import Callable
from typing import cast

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
type Cell = tuple[int, int]
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def obj(value: JsonValue) -> dict[str, JsonValue]:
    assert isinstance(value, dict)
    return value


def items(value: JsonValue) -> list[JsonValue]:
    assert isinstance(value, list)
    return value


def integer(value: JsonValue) -> int:
    assert type(value) is int
    return value


def point(value: JsonValue) -> Cell:
    value = obj(value)
    return integer(value["x"]), integer(value["y"])


def position(cell: Cell) -> dict[str, JsonValue]:
    return {"x": cell[0], "y": cell[1]}


def distance(left: Cell, right: Cell) -> int:
    return abs(left[0] - right[0]) + abs(left[1] - right[1])


def reach(left: Cell, right: Cell) -> int:
    return max(abs(left[0] - right[0]), abs(left[1] - right[1]))


def action(name: str, **arguments: JsonValue) -> dict[str, JsonValue]:
    return {"action": name, "arguments": arguments}


def hardware(entity: dict[str, JsonValue]) -> dict[str, dict[str, JsonValue]]:
    return {str(obj(item)["component"]): obj(item) for item in items(entity.get("hardware", []))}


def functional(parts: dict[str, dict[str, JsonValue]], key: str) -> bool:
    return parts.get(key, {}).get("functional") is True


def route(
    origin: Cell, floor: set[Cell], occupied: set[Cell], goal: Callable[[Cell], bool]
) -> tuple[Cell, ...] | None:
    """Shortest known-floor route; unknown terrain is never silently traversable."""
    pending = deque([origin])
    parents: dict[Cell, Cell | None] = {origin: None}
    while pending:
        cell = pending.popleft()
        if goal(cell):
            result = []
            while cell != origin:
                result.append(cell)
                previous = parents[cell]
                assert previous is not None
                cell = previous
            return tuple(reversed(result))
        for dx, dy in DIRECTIONS:
            neighbor = cell[0] + dx, cell[1] + dy
            if neighbor in floor and neighbor not in occupied and neighbor not in parents:
                parents[neighbor] = cell
                pending.append(neighbor)
    return None


def contact_route(
    origin: Cell, floor: set[Cell], occupied: set[Cell], destination: Cell
) -> tuple[Cell, ...] | None:
    return route(origin, floor, occupied, lambda cell: distance(cell, destination) <= 1)


def remember(
    observation: dict[str, JsonValue], memory: dict[str, JsonValue], tick: int
) -> tuple[set[Cell], set[Cell], list[dict[str, JsonValue]]]:
    """Keep sightings dated; a remembered site is never an updated remote value."""
    floor = {point(item) for item in items(memory.get("floor", []))}
    # The floor persists, but a unit can move away between observations.
    blockers: set[Cell] = set()
    memory.pop("blockers", None)
    sites = {integer(obj(item)["entity_id"]): obj(item) for item in items(memory.get("sites", []))}
    here = point(observation["position"])
    floor.add(here)
    visible_entities: list[dict[str, JsonValue]] = []
    camera = observation.get("camera")
    if isinstance(camera, dict):
        for item in items(camera["cells"]):
            cell = obj(item)
            at = point(cell["position"])
            if cell["traversable"]:
                floor.add(at)
            else:
                floor.discard(at)
        visible_entities = [obj(item) for item in items(camera["entities"])]
        for entity in visible_entities:
            at, entity_id = point(entity["position"]), integer(entity["entity_id"])
            if entity.get("blocking", True):
                blockers.add(at)
            for service in items(entity.get("services", [])):
                if service in ("deposit", "recovery"):
                    old = sites.get(entity_id, {})
                    sites[entity_id] = {
                        "entity_id": entity_id,
                        "position": position(at),
                        "service": service,
                        "seen_tick": tick,
                        "amount": old.get("amount"),
                        "amount_tick": old.get("amount_tick"),
                    }
    for item in items(observation.get("nearby", [])):
        contact = obj(item)
        for service in ("deposit", "recovery"):
            data = contact.get(service)
            if isinstance(data, dict):
                sites[integer(contact["entity_id"])] = {
                    "entity_id": contact["entity_id"],
                    "position": contact["position"],
                    "service": service,
                    "seen_tick": tick,
                    "amount": data["amount"],
                    "amount_tick": tick,
                }
    losses = dict(obj(memory.get("losses", {})))
    for key, condition in hardware(observation).items():
        if condition["functional"] is False and key not in losses:
            losses[key] = tick
    memory.update(
        {
            "floor": [position(cell) for cell in sorted(floor)],
            "sites": [sites[key] for key in sorted(sites)],
            "losses": losses,
        }
    )
    return floor, blockers, visible_entities


def expedition(
    observation: dict[str, JsonValue],
    capabilities: list[JsonValue],
    memory: dict[str, JsonValue],
    tick: int,
) -> list[JsonValue]:
    here = point(observation["position"])
    home = obj(memory["home"])
    home_position = point(home["position"])
    floor, occupied, visible = remember(observation, memory, tick)
    battery, cargo = obj(observation["battery"]), obj(observation["cargo"])
    charge, amount = integer(battery["charge"]), integer(cargo["amount"])
    capacity = integer(cargo["capacity"])
    policy = memory.get("policy", "avoid")
    mode = memory.get("mode", "outbound")
    armed = [entity for entity in visible if "weapon" in hardware(entity)]
    if policy == "avoid" and armed:
        mode = "return"
        memory["retreated_from_contact"] = True
    home_path = route(here, floor, occupied, lambda cell: distance(cell, home_position) <= 1)
    if amount >= capacity or (home_path is not None and charge <= len(home_path) + 2):
        mode = "return"
    physical: dict[str, JsonValue] | None = None
    if mode in ("return", "complete"):
        if distance(here, home_position) <= 1:
            if amount and "resource.deliver" in capabilities:
                physical = action("deliver", target=home["entity_id"], amount=amount)
            else:
                mode = "complete"
        elif "grid.move" in capabilities and charge > 0 and home_path:
            step = home_path[0]
            physical = action("move", dx=step[0] - here[0], dy=step[1] - here[1])
    else:
        weapon = observation.get("weapon")
        if "combat.attack" in capabilities and isinstance(weapon, dict):
            priorities = ("weapon", "walking") if policy == "incapacitate" else ("structure",)
            for target in armed:
                if reach(here, point(target["position"])) > integer(weapon["range"]):
                    continue
                if charge < integer(weapon["energy_cost"]):
                    continue
                target_hardware = hardware(target)
                component = next(
                    (key for key in priorities if functional(target_hardware, key)), None
                )
                if component is not None:
                    physical = action("attack", target=target["entity_id"], component=component)
                    break
        nearby = [obj(item) for item in items(observation.get("nearby", []))]
        if physical is None and amount < capacity:
            for contact in nearby:
                recovery = contact.get("recovery")
                if "combat.recover" in capabilities and isinstance(recovery, dict):
                    available = integer(recovery["amount"])
                    if available:
                        physical = action(
                            "recover",
                            target=contact["entity_id"],
                            amount=min(available, capacity - amount),
                        )
                        break
        if (
            physical is None
            and amount < capacity
            and charge >= 2
            and "resource.extract" in capabilities
        ):
            for contact in nearby:
                deposit = contact.get("deposit")
                if isinstance(deposit, dict) and integer(deposit["amount"]) > 0:
                    physical = action("extract", target=contact["entity_id"])
                    break
        if physical is None and "grid.move" in capabilities and charge > 0:
            sites = [obj(item) for item in items(memory["sites"])]
            candidates = [site for site in sites if site.get("amount") != 0]
            paths = []
            for site in candidates:
                destination = point(site["position"])
                path = contact_route(here, floor, occupied, destination)
                if path:
                    paths.append(path)
            if paths:
                step = min(paths, key=len)[0]
                physical = action("move", dx=step[0] - here[0], dy=step[1] - here[1])
    memory["mode"] = mode
    actions: list[JsonValue] = [] if physical is None else [physical]
    if "radio.transmit" in capabilities:
        actions.append(
            action(
                "transmit",
                recipient=home["entity_id"],
                payload={
                    "kind": "encounter_report",
                    "observed_tick": tick,
                    "position": observation["position"],
                    "mode": mode,
                    "cargo": amount,
                    "losses": memory["losses"],
                    "known_sites": len(items(memory["sites"])),
                },
            )
        )
    return actions


def guard(
    observation: dict[str, JsonValue],
    capabilities: list[JsonValue],
    memory: dict[str, JsonValue],
    tick: int,
) -> list[JsonValue]:
    here, post = point(observation["position"]), point(memory["post"])
    floor, occupied, visible = remember(observation, memory, tick)
    # This software challenges armed entrants in its territory, not a privileged
    # player roster. Installing different software changes this policy.
    entrants = [
        entity
        for entity in visible
        if "weapon" in hardware(entity) and reach(point(entity["position"]), post) <= 3
    ]
    if not entrants:
        return []
    target = min(entrants, key=lambda entity: distance(here, point(entity["position"])))
    weapon, battery = observation.get("weapon"), observation.get("battery")
    charge = integer(obj(battery)["charge"]) if isinstance(battery, dict) else 0
    if "combat.attack" in capabilities and isinstance(weapon, dict):
        if reach(here, point(target["position"])) <= integer(weapon["range"]) and charge >= integer(
            weapon["energy_cost"]
        ):
            priorities = items(
                memory.get("targets", ["radio", "camera", "weapon", "walking", "structure"])
            )
            parts = hardware(target)
            component = next((str(key) for key in priorities if functional(parts, str(key))), None)
            if component is not None:
                return [action("attack", target=target["entity_id"], component=component)]
    if "grid.move" in capabilities and charge > 0:
        permitted = {cell for cell in floor if reach(cell, post) <= 1}
        choices = [
            (here[0] + dx, here[1] + dy)
            for dx, dy in DIRECTIONS
            if (here[0] + dx, here[1] + dy) in permitted
            and (here[0] + dx, here[1] + dy) not in occupied
        ]
        if choices:
            step = min(choices, key=lambda cell: distance(cell, point(target["position"])))
            if distance(step, point(target["position"])) < distance(
                here, point(target["position"])
            ):
                return [action("move", dx=step[0] - here[0], dy=step[1] - here[1])]
    return []


def base(
    observation: dict[str, JsonValue],
    capabilities: list[JsonValue],
    memory: dict[str, JsonValue],
    tick: int,
) -> list[JsonValue]:
    peers = [integer(peer) for peer in items(memory.get("peers", []))]
    reports = dict(obj(memory.get("reports", {})))
    radio = observation.get("radio")
    for envelope in items(obj(radio).get("messages", [])) if isinstance(radio, dict) else []:
        message = obj(envelope)
        payload = message["payload"]
        if message["sender"] not in peers or not isinstance(payload, dict):
            continue
        observed = payload.get("observed_tick")
        if payload.get("kind") != "encounter_report" or type(observed) is not int:
            continue
        if not 0 <= observed <= integer(message["sent_tick"]) <= tick:
            continue
        old = reports.get(str(message["sender"]))
        if isinstance(old, dict) and observed <= integer(old["observed_tick"]):
            continue
        reports[str(message["sender"])] = {
            "observed_tick": observed,
            "received_tick": tick,
            "report": payload,
        }
    memory["reports"] = reports
    memory["report_ages"] = {
        key: tick - integer(obj(report)["observed_tick"]) for key, report in reports.items()
    }
    storage = observation.get("storage")
    if (
        "combat.repair" not in capabilities
        or not isinstance(storage, dict)
        or integer(storage["amount"]) < 1
    ):
        return []
    for item in items(observation.get("nearby", [])):
        contact = obj(item)
        repair = contact.get("repair")
        if contact["entity_id"] not in peers or not isinstance(repair, dict):
            continue
        conditions = hardware(repair)
        for key in ("radio", "camera", "walking", "weapon", "structure"):
            condition = conditions.get(key)
            if condition is not None and integer(condition["integrity"]) < integer(
                condition["maximum"]
            ):
                return [action("repair", target=contact["entity_id"], component=key)]
    return []


def decide(request: dict[str, JsonValue], role: str) -> dict[str, JsonValue]:
    if request["protocol_version"] != 5:
        raise ValueError("combat controllers require protocol version 5")
    tick = integer(request["tick"])
    observation, capabilities = obj(request["observation"]), items(request["capabilities"])
    policies = {"expedition": expedition, "guard": guard, "base": base}
    if role not in policies:
        raise ValueError("unknown combat software role")
    if request["memory"] is None:
        return {
            "protocol_version": 5,
            "actions": [],
            "memory": None,
            "diagnostics": [f"Missing deployment instructions for {role}."],
        }
    memory = dict(obj(request["memory"]))
    actions = policies[role](observation, capabilities, memory, tick)
    memory["version"] = 1
    return {"protocol_version": 5, "actions": actions, "memory": memory, "diagnostics": []}


if __name__ == "__main__":
    print(
        json.dumps(
            decide(cast(dict[str, JsonValue], json.load(sys.stdin)), sys.argv[1]),
            separators=(",", ":"),
        )
    )
