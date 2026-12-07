"""The base program chooses only visible, currently free recipe destinations."""

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from examples.controllers.manufacture import JsonValue

CONTROLLER = Path(__file__).with_name("manufacture.py")


def request() -> dict[str, JsonValue]:
    return {
        "protocol_version": 4,
        "entity_id": 1,
        "tick": 4,
        "observation": {
            "position": {"x": 0, "y": 0},
            "previous_outcomes": [],
            "storage": {"amount": 6, "capacity": 40},
            "camera": {
                "range": 1,
                "cells": [
                    {"position": {"x": 0, "y": 0}, "traversable": True},
                    {"position": {"x": 1, "y": 0}, "traversable": True},
                    {"position": {"x": 0, "y": 1}, "traversable": True},
                ],
                "entities": [],
            },
        },
        "capabilities": ["grid.camera", "resource.manufacture"],
        "memory": {"limit": 1},
    }


def run_controller(directory: Path, incoming: dict[str, JsonValue]) -> dict[str, JsonValue]:
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(CONTROLLER)],
        input=json.dumps(incoming),
        capture_output=True,
        text=True,
        cwd=directory,
        timeout=5,
        check=True,
    )
    assert not result.stderr
    return cast(dict[str, JsonValue], json.loads(result.stdout))


def test_chooses_free_floor_and_only_counts_successful_manufactures(tmp_path: Path) -> None:
    incoming = request()
    observation = cast(dict[str, JsonValue], incoming["observation"])
    camera = cast(dict[str, JsonValue], observation["camera"])
    camera["entities"] = [{"entity_id": 2, "position": {"x": 1, "y": 0}}]
    first = run_controller(tmp_path, incoming)
    assert first["actions"] == [{"action": "manufacture", "arguments": {"dx": 0, "dy": 1}}]
    incoming["memory"] = first["memory"]
    observation["previous_outcomes"] = [
        {"index": 0, "action": "manufacture", "status": "rejected", "reason": "blocked"}
    ]
    retry = run_controller(tmp_path, incoming)
    assert retry["actions"] == first["actions"] and retry["memory"] == first["memory"]
    observation["previous_outcomes"] = [
        {"index": 0, "action": "manufacture", "status": "applied", "reason": None}
    ]
    done = run_controller(tmp_path, incoming)
    assert done["actions"] == [] and done["memory"] == {"built": 1, "limit": 1}
    incoming["memory"] = done["memory"]
    observation["previous_outcomes"] = []
    assert run_controller(tmp_path, incoming) == done


def test_nonblocking_fixture_does_not_reserve_spawn_cell(tmp_path: Path) -> None:
    incoming = request()
    observation = cast(dict[str, JsonValue], incoming["observation"])
    camera = cast(dict[str, JsonValue], observation["camera"])
    camera["entities"] = [
        {"entity_id": 2, "position": {"x": 1, "y": 0}, "blocking": False, "services": ["deposit"]}
    ]
    result = run_controller(tmp_path, incoming)
    assert result["actions"] == [{"action": "manufacture", "arguments": {"dx": 1, "dy": 0}}]


@pytest.mark.parametrize("missing", ["material", "capability", "camera", "storage", "floor"])
def test_does_not_manufacture_without_required_observations(tmp_path: Path, missing: str) -> None:
    incoming = request()
    observation = cast(dict[str, JsonValue], incoming["observation"])
    if missing == "material":
        observation["storage"] = {"amount": 5, "capacity": 40}
    elif missing == "capability":
        incoming["capabilities"] = ["grid.camera"]
    elif missing in ("camera", "storage"):
        del observation[missing]
    else:
        cast(dict[str, JsonValue], observation["camera"])["cells"] = []
    assert run_controller(tmp_path, incoming)["actions"] == []
