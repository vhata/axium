"""Standalone protocol-5 controller: charge, then patrol visible floor near home.

The controller knows only its legitimate home instruction and its own request.
A newborn starts empty: it must recharge before movement can make progress.
"""

from __future__ import annotations

import json
import sys
from typing import cast

type JSON = None | bool | int | float | str | list[JSON] | dict[str, JSON]
DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def decide(request: dict[str, JSON]) -> dict[str, JSON]:
    if request["protocol_version"] != 5:
        raise ValueError("patrol requires protocol version 5")
    observation, capabilities = request["observation"], request["capabilities"]
    assert isinstance(observation, dict) and isinstance(capabilities, list)
    previous = request["memory"]
    memory = dict(previous) if isinstance(previous, dict) else {}
    count = memory.get("invocations", 0)
    memory["invocations"] = count + 1 if type(count) is int else 1
    actions: list[JSON] = []
    result: dict[str, JSON] = {"protocol_version": 5, "actions": actions, "memory": memory}
    position, battery, home = (
        observation.get("position"),
        observation.get("battery"),
        memory.get("home"),
    )
    if (
        not isinstance(position, dict)
        or not isinstance(battery, dict)
        or not isinstance(home, dict)
    ):
        return result
    x, y, hx, hy = position["x"], position["y"], home["x"], home["y"]
    charge, capacity = battery["charge"], battery["capacity"]
    assert all(type(value) is int for value in (x, y, hx, hy, charge, capacity))
    assert type(x) is int and type(y) is int and type(hx) is int and type(hy) is int
    assert type(charge) is int and type(capacity) is int
    charging = charge == 0 or bool(memory.get("charging"))
    charging = charging and charge < capacity
    memory["charging"] = charging
    if charging and "resource.charge" in capabilities:
        nearby = observation.get("nearby", [])
        assert isinstance(nearby, list)
        for contact in nearby:
            if isinstance(contact, dict) and isinstance(contact.get("charger"), dict):
                actions.append({"action": "charge", "arguments": {"target": contact["entity_id"]}})
                return result
    camera = observation.get("camera")
    if "grid.move" not in capabilities or charge == 0 or not isinstance(camera, dict):
        return result
    cells, entities = camera["cells"], camera["entities"]
    assert isinstance(cells, list) and isinstance(entities, list)
    visible: set[tuple[int, int]] = set()
    occupied: set[tuple[int, int]] = set()
    for cell in cells:
        assert isinstance(cell, dict) and isinstance(cell["position"], dict)
        cx, cy = cell["position"]["x"], cell["position"]["y"]
        assert type(cx) is int and type(cy) is int
        if cell["traversable"]:
            visible.add((cx, cy))
    for entity in entities:
        assert isinstance(entity, dict) and isinstance(entity["position"], dict)
        ex, ey = entity["position"]["x"], entity["position"]["y"]
        assert type(ex) is int and type(ey) is int
        if entity.get("blocking", True):
            occupied.add((ex, ey))
    heading = memory.get("heading", 0)
    heading = heading if type(heading) is int else 0
    for offset in range(4):
        direction = (heading + offset) % 4
        dx, dy = DIRECTIONS[direction]
        destination = x + dx, y + dy
        if (
            destination in visible
            and destination not in occupied
            and abs(x + dx - hx) + abs(y + dy - hy) <= 1
        ):
            actions.append({"action": "move", "arguments": {"dx": dx, "dy": dy}})
            memory["heading"] = (direction + 1) % 4
            return result
    return result


if __name__ == "__main__":
    incoming = cast(dict[str, JSON], json.load(sys.stdin))
    print(json.dumps(decide(incoming), separators=(",", ":")))
