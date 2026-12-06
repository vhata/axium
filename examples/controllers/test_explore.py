"""Player-side exploration checks through fresh standalone subprocesses."""

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from axium_protocol import JsonValue, Request, Response, decode_response, encode_request

CONTROLLER = Path(__file__).with_name("explore.py")


def run_controller(tmp_path: Path, request: Request) -> Response:
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(CONTROLLER)],
        input=encode_request(request),
        capture_output=True,
        cwd=tmp_path,
        check=True,
        timeout=5,
    )
    assert not result.stderr
    return decode_response(result.stdout)


def request(
    cells: list[tuple[int, int, bool]], *, here: tuple[int, int] = (0, 0), memory: JsonValue = None
) -> Request:
    return {
        "protocol_version": 3,
        "tick": 0,
        "entity_id": 1,
        "observation": {
            "position": {"x": here[0], "y": here[1]},
            "previous_outcomes": [],
            "camera": {
                "range": 3,
                "cells": [
                    {"position": {"x": x, "y": y}, "traversable": floor}
                    for x, y, floor in sorted(cells, key=lambda cell: (cell[1], cell[0]))
                ],
                "entities": [],
            },
        },
        "capabilities": ["grid.camera", "grid.move"],
        "memory": memory,
    }


def move(dx: int, dy: int) -> list[dict[str, object]]:
    return [{"action": "move", "arguments": {"dx": dx, "dy": dy}}]


def test_obstacle_detour_and_map_persists_in_new_process(tmp_path: Path) -> None:
    initial = run_controller(tmp_path, request([(0, 0, True), (1, 0, False), (0, 1, True)]))
    assert initial["actions"] == move(0, 1)
    next_view = request([(0, 1, True), (1, 1, True)], here=(0, 1), memory=initial["memory"])
    resumed = run_controller(tmp_path, next_view)
    assert resumed["actions"] == move(1, 0)
    memory = cast(dict[str, JsonValue], resumed["memory"])
    assert memory["cells"] == [
        {"position": {"x": 0, "y": 0}, "traversable": True},
        {"position": {"x": 1, "y": 0}, "traversable": False},
        {"position": {"x": 0, "y": 1}, "traversable": True},
        {"position": {"x": 1, "y": 1}, "traversable": True},
    ]
    # Distinct instance with no history cannot know the previous wall.
    independent = run_controller(tmp_path, request([(0, 1, True)], here=(0, 1)))
    assert independent["memory"] != resumed["memory"]


def test_routes_through_visited_corridor_towards_unvisited_floor(tmp_path: Path) -> None:
    cells = [(0, 0, True), (1, 0, True), (2, 0, True)]
    memory: JsonValue = {"version": 1, "cells": [], "visited": [{"x": 1, "y": 0}, {"x": 2, "y": 0}]}
    result = run_controller(tmp_path, request(cells, here=(2, 0), memory=memory))
    assert result["actions"] == move(-1, 0)


def test_visible_entity_is_temporary_blocker_not_remembered_wall(tmp_path: Path) -> None:
    incoming = request([(0, 0, True), (1, 0, True)])
    incoming["observation"]["camera"]["entities"] = [{"entity_id": 2, "position": {"x": 1, "y": 0}}]
    blocked = run_controller(tmp_path, incoming)
    assert blocked["actions"] == []
    incoming["observation"]["camera"]["entities"] = []
    incoming["memory"] = blocked["memory"]
    assert run_controller(tmp_path, incoming)["actions"] == move(1, 0)


@pytest.mark.parametrize("missing", ["camera", "movement", "position"])
def test_missing_hardware_or_position_waits_and_retains_map(tmp_path: Path, missing: str) -> None:
    initial = run_controller(tmp_path, request([(0, 0, True), (1, 0, True)]))
    incoming = request([(0, 0, True)], memory=initial["memory"])
    if missing == "camera":
        incoming["capabilities"].remove("grid.camera")
        del incoming["observation"]["camera"]
    elif missing == "movement":
        incoming["capabilities"].remove("grid.move")
    else:
        incoming["observation"]["position"] = None
        del incoming["observation"]["camera"]
    result = run_controller(tmp_path, incoming)
    assert result["actions"] == []
    assert result["memory"] == initial["memory"]


def test_rejection_does_not_invent_walls_and_boundary_does_not_loop(tmp_path: Path) -> None:
    incoming = request([(0, 0, True)])
    incoming["observation"]["previous_outcomes"] = [
        {"index": 0, "action": "move", "status": "rejected", "reason": "blocked"}
    ]
    result = run_controller(tmp_path, incoming)
    assert result["actions"] == []
    incoming["memory"] = result["memory"]
    again = run_controller(tmp_path, incoming)
    assert again == result
    memory = cast(dict[str, JsonValue], result["memory"])
    assert memory["cells"] == [{"position": {"x": 0, "y": 0}, "traversable": True}]


def test_old_protocol_is_explicitly_rejected(tmp_path: Path) -> None:
    incoming = request([(0, 0, True)])
    incoming["protocol_version"] = 1
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(CONTROLLER)],
        input=json.dumps(incoming),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=5,
    )
    assert result.returncode != 0 and not result.stdout


def test_nonblocking_fixture_does_not_block_navigation(tmp_path: Path) -> None:
    incoming = request([(0, 0, True), (1, 0, True)])
    incoming["observation"]["camera"]["entities"] = [
        {"entity_id": 2, "position": {"x": 1, "y": 0}, "blocking": False, "services": ["deposit"]}
    ]
    assert run_controller(tmp_path, incoming)["actions"] == move(1, 0)
