"""A standalone controller: no map, authority imports or process-local memory.

Run with Python 3.12. The host supplies a validated protocol-v3 JSON request
on stdin. Each invocation returns one JSON response and exits. This policy
is deliberately simple wandering, not pathfinding or guaranteed exploration.
"""

import json
import sys
from typing import cast

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]

DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))  # East, south, west, north.
MEMORY_LIMIT = 8


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if request["protocol_version"] != 3:
        raise ValueError("wander requires protocol version 3")
    observation = request["observation"]
    assert isinstance(observation, dict)
    memory = request["memory"]
    memory = memory if isinstance(memory, dict) else {}
    heading = memory.get("heading", 0)
    heading = heading % len(DIRECTIONS) if type(heading) is int else 0
    remembered = memory.get("visited", [])
    remembered = remembered if isinstance(remembered, list) else []
    visited: list[JsonValue] = []
    for cell in remembered[-MEMORY_LIMIT:]:
        if isinstance(cell, list) and len(cell) == 2 and all(type(v) is int for v in cell):
            visited.append(cell)
    outcomes = observation["previous_outcomes"]
    assert isinstance(outcomes, list)
    rejected = any(
        isinstance(outcome, dict)
        and outcome["action"] == "move"
        and outcome["status"] == "rejected"
        for outcome in outcomes
    )
    position = observation["position"]
    revisited = False
    if isinstance(position, dict):
        here = [position["x"], position["y"]]
        revisited = here in visited and here != visited[-1]
        if not visited or here != visited[-1]:
            visited = (visited + [here])[-MEMORY_LIMIT:]
    if rejected or revisited:
        heading = (heading + 1) % len(DIRECTIONS)
    actions: list[JsonValue] = []
    capabilities = request["capabilities"]
    assert isinstance(capabilities, list)
    if position is not None and "grid.move" in capabilities:
        dx, dy = DIRECTIONS[heading]
        actions.append({"action": "move", "arguments": {"dx": dx, "dy": dy}})
    return {
        "protocol_version": 3,
        "actions": actions,
        "memory": {"heading": heading, "visited": visited},
        "diagnostics": ["Turning clockwise after a rejection or revisit."]
        if rejected or revisited
        else [],
    }


if __name__ == "__main__":
    incoming = cast(dict[str, JsonValue], json.load(sys.stdin))
    print(json.dumps(decide(incoming), separators=(",", ":")))
