"""Copied civilization controllers run using standalone protocol JSON only."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import cast

from axium_client import JSON

type Object = dict[str, JSON]


def execute(script: Path, request: Object) -> Object:
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(script)],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        check=True,
        cwd=script.parent,
    )
    return cast(Object, json.loads(result.stdout))


def copy_sources(tmp_path: Path) -> Path:
    source = Path(__file__).resolve().parents[3] / "civilization-starter"
    destination = tmp_path / "my-civilization"
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
    return destination


def test_actual_source_edit_changes_factory_behavior_without_authority_imports(
    tmp_path: Path,
) -> None:
    source = copy_sources(tmp_path)
    factory = source / "factory.py"
    request: Object = {
        "protocol_version": 5,
        "capabilities": ["resource.manufacture", "grid.camera"],
        "memory": {},
        "observation": {
            "position": {"x": 1, "y": 7},
            "storage": {"amount": 6, "capacity": 40},
            "previous_outcomes": [],
            "camera": {
                "cells": [{"position": {"x": 2, "y": 7}, "traversable": True}],
                "entities": [],
            },
        },
    }
    first = execute(factory, request)
    assert first["actions"] == []
    assert first["memory"] == {"built": 0}
    factory.write_bytes(factory.read_bytes().replace(b"BUILD_LIMIT = 0", b"BUILD_LIMIT = 1", 1))
    request["memory"] = first["memory"]
    second = execute(factory, request)
    assert second["actions"] == [{"action": "manufacture", "arguments": {"dx": 1, "dy": 0}}]
    request["memory"] = second["memory"]
    observation = request["observation"]
    assert isinstance(observation, dict)
    observation["previous_outcomes"] = [
        {"action": "manufacture", "status": "applied", "index": 0, "reason": None}
    ]
    third = execute(factory, request)
    assert third["actions"] == []
    assert third["memory"] == {"built": 1}


def test_newborn_patrol_charges_then_uses_only_visible_floor(tmp_path: Path) -> None:
    source = copy_sources(tmp_path)
    observation: Object = {
        "position": {"x": 1, "y": 8},
        "battery": {"charge": 0, "capacity": 24},
        "nearby": [{"entity_id": 1, "charger": {"rate": 6}}],
        "camera": {"cells": [{"position": {"x": 1, "y": 7}, "traversable": True}], "entities": []},
    }
    request: Object = {
        "protocol_version": 5,
        "capabilities": ["resource.charge", "grid.move"],
        "memory": {"home": {"x": 1, "y": 7}},
        "observation": observation,
    }
    first = execute(source / "patrol.py", request)
    assert first["actions"] == [{"action": "charge", "arguments": {"target": 1}}]
    request["memory"] = first["memory"]
    observation["battery"] = {"charge": 24, "capacity": 24}
    second = execute(source / "patrol.py", request)
    assert second["actions"] == [{"action": "move", "arguments": {"dx": 0, "dy": -1}}]
    observation["camera"] = {"cells": [], "entities": []}
    assert execute(source / "patrol.py", request)["actions"] == []
