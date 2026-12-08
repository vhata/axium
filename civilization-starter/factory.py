"""Player-owned factory software adapted from the standalone manufacture example.

Uses only own storage, camera observations and a private count of successful
manufactures. No host inventory query or automatic registry introspection.
"""

import json
import sys
from typing import cast

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
RECIPE_MATTER = 6
BUILD_LIMIT = 0  # Change this source to 1 and publish a new immutable version.


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if request["protocol_version"] != 5:
        raise ValueError("manufacture requires protocol version 5")
    observation, capabilities = request["observation"], request["capabilities"]
    assert isinstance(observation, dict) and isinstance(capabilities, list)
    memory = request["memory"]
    memory = memory if isinstance(memory, dict) else {}
    count, limit = memory.get("built", 0), BUILD_LIMIT
    count = count if type(count) is int and count >= 0 else 0
    limit = limit if type(limit) is int and limit >= 0 else 1
    outcomes = observation["previous_outcomes"]
    assert isinstance(outcomes, list)
    count += sum(
        isinstance(outcome, dict)
        and outcome["action"] == "manufacture"
        and outcome["status"] == "applied"
        for outcome in outcomes
    )
    actions: list[JsonValue] = []
    current, storage, camera = (
        observation["position"],
        observation.get("storage"),
        observation.get("camera"),
    )
    if (
        count < limit
        and "resource.manufacture" in capabilities
        and "grid.camera" in capabilities
        and isinstance(current, dict)
        and isinstance(storage, dict)
        and isinstance(camera, dict)
    ):
        x, y, amount = current["x"], current["y"], storage["amount"]
        assert type(x) is int and type(y) is int and type(amount) is int
        cells, entities = camera["cells"], camera["entities"]
        assert isinstance(cells, list) and isinstance(entities, list)
        floor: set[tuple[int, int]] = set()
        occupied: set[tuple[int, int]] = set()
        for item in cells:
            assert isinstance(item, dict) and isinstance(item["position"], dict)
            position = item["position"]
            cx, cy = position["x"], position["y"]
            assert type(cx) is int and type(cy) is int
            if item["traversable"]:
                floor.add((cx, cy))
        for item in entities:
            assert isinstance(item, dict) and isinstance(item["position"], dict)
            position = item["position"]
            cx, cy = position["x"], position["y"]
            assert type(cx) is int and type(cy) is int
            if item.get("blocking", True):
                occupied.add((cx, cy))
        if amount >= RECIPE_MATTER:
            for dx, dy in DIRECTIONS:
                destination = x + dx, y + dy
                if destination in floor and destination not in occupied:
                    actions.append({"action": "manufacture", "arguments": {"dx": dx, "dy": dy}})
                    break
    return {"protocol_version": 5, "actions": actions, "memory": {"built": count, "limit": limit}}


if __name__ == "__main__":
    incoming = cast(dict[str, JsonValue], json.load(sys.stdin))
    print(json.dumps(decide(incoming), separators=(",", ":")))
