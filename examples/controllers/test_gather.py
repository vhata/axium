"""Exercise gather as a fresh standalone process using only public JSON."""

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from examples.controllers.gather import JsonValue

CONTROLLER = Path(__file__).with_name("gather.py")


def run_controller(directory: Path, request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(CONTROLLER)],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        cwd=directory,
        check=True,
        timeout=5,
    )
    assert not result.stderr
    response = cast(dict[str, JsonValue], json.loads(result.stdout))
    assert response["protocol_version"] == 5
    assert isinstance(response["actions"], list) and len(response["actions"]) <= 1
    return response


def cell(x: int, y: int) -> dict[str, JsonValue]:
    return {"x": x, "y": y}


def request(
    *,
    here: tuple[int, int] = (3, 0),
    charge: int = 24,
    amount: int = 0,
    policy: str = "safe",
    memory: JsonValue = None,
    floor: tuple[tuple[int, int], ...] = ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0)),
    deposit: tuple[int, int] | None = (4, 0),
    deposit_amount: int | None = 10,
) -> dict[str, JsonValue]:
    terrain: list[JsonValue] = [{"position": cell(x, y), "traversable": True} for x, y in floor]
    entities: list[JsonValue] = []
    nearby: list[JsonValue] = []
    if deposit is not None:
        entities.append(
            {"entity_id": 3, "position": cell(*deposit), "blocking": False, "services": ["deposit"]}
        )
        if (
            deposit_amount is not None
            and abs(here[0] - deposit[0]) + abs(here[1] - deposit[1]) <= 1
        ):
            nearby.append(
                {"entity_id": 3, "position": cell(*deposit), "deposit": {"amount": deposit_amount}}
            )
    if abs(here[0]) + abs(here[1]) <= 1:
        nearby.insert(
            0,
            {
                "entity_id": 1,
                "position": cell(0, 0),
                "storage": {"amount": 0, "capacity": 40},
                "charger": {"rate": 8},
            },
        )
    if memory is None:
        memory = {
            "version": 1,
            "home": {"entity_id": 1, "position": cell(0, 0)},
            "policy": policy,
            "mode": "gather",
            "cells": terrain,
            "visited": [cell(0, 0), cell(1, 0), cell(2, 0)],
            "deposits": [],
        }
    return {
        "protocol_version": 5,
        "entity_id": 2,
        "tick": 4,
        "observation": {
            "position": cell(*here),
            "previous_outcomes": [],
            "battery": {"charge": charge, "capacity": 24},
            "cargo": {"amount": amount, "capacity": 4},
            "nearby": nearby,
            "camera": {"range": 10, "cells": terrain, "entities": entities},
        },
        "capabilities": [
            "grid.camera",
            "grid.move",
            "resource.charge",
            "resource.deliver",
            "resource.extract",
        ],
        "memory": memory,
    }


def action(name: str, **arguments: int) -> list[dict[str, object]]:
    return [{"action": name, "arguments": arguments}]


def test_safe_policy_returns_partial_load_before_spending_reserve(tmp_path: Path) -> None:
    safe = run_controller(tmp_path, request(charge=5, amount=1))
    assert safe["actions"] == action("move", dx=-1, dy=0)
    assert isinstance(safe["memory"], dict) and safe["memory"]["mode"] == "return"
    reckless = run_controller(tmp_path, request(charge=5, amount=1, policy="reckless"))
    assert reckless["actions"] == action("extract", target=3)


def test_reserve_uses_known_route_around_walls_not_manhattan_distance(tmp_path: Path) -> None:
    floor = ((0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (3, 2), (3, 1), (3, 0), (4, 0))
    result = run_controller(tmp_path, request(charge=8, floor=floor))
    assert result["actions"] == action("move", dx=0, dy=1)


def test_extract_deliver_charge_and_depart_are_separate_decisions(tmp_path: Path) -> None:
    extracted = run_controller(tmp_path, request(charge=10))
    assert extracted["actions"] == action("extract", target=3)
    full = run_controller(tmp_path, request(charge=10, amount=4, memory=extracted["memory"]))
    assert full["actions"] == action("move", dx=-1, dy=0)
    returned = run_controller(
        tmp_path, request(here=(1, 0), charge=8, amount=4, memory=full["memory"])
    )
    assert returned["actions"] == action("deliver", target=1, amount=4)
    charging = run_controller(tmp_path, request(here=(1, 0), charge=8, memory=returned["memory"]))
    assert charging["actions"] == action("charge", target=1)
    departed = run_controller(tmp_path, request(here=(1, 0), charge=24, memory=charging["memory"]))
    assert departed["actions"] == action("move", dx=1, dy=0)


def test_remote_deposit_position_is_usable_without_inventing_its_amount(tmp_path: Path) -> None:
    floor = ((0, 0), (1, 0), (2, 0), (2, 1), (3, 1), (4, 1), (5, 1))
    incoming = request(here=(2, 0), floor=floor, deposit=(5, 1), deposit_amount=None)
    result = run_controller(tmp_path, incoming)
    assert result["actions"] == action("move", dx=0, dy=1)
    assert isinstance(result["memory"], dict)
    assert result["memory"]["deposits"] == [
        {"entity_id": 3, "position": cell(5, 1), "amount": None}
    ]
    # Outside a later view, remembered facts persist without fresh quantities.
    later = request(here=(2, 1), memory=result["memory"], floor=((2, 1),), deposit=None)
    resumed = run_controller(tmp_path, later)
    assert isinstance(resumed["memory"], dict)
    assert resumed["memory"]["deposits"] == result["memory"]["deposits"]
    assert len(cast(list[JsonValue], resumed["memory"]["cells"])) == len(floor)


def test_local_depletion_stops_extraction(tmp_path: Path) -> None:
    result = run_controller(tmp_path, request(deposit_amount=0))
    assert result["actions"] != action("extract", target=3)
    assert isinstance(result["memory"], dict)
    assert result["memory"]["deposits"] == [{"entity_id": 3, "position": cell(4, 0), "amount": 0}]


def test_temporary_blocker_does_not_change_remembered_floor(tmp_path: Path) -> None:
    incoming = request(here=(2, 0), deposit_amount=None)
    observation = cast(dict[str, JsonValue], incoming["observation"])
    camera = cast(dict[str, JsonValue], observation["camera"])
    cast(list[JsonValue], camera["entities"]).append({"entity_id": 4, "position": cell(1, 0)})
    blocked = run_controller(tmp_path, incoming)
    assert blocked["actions"] == []
    clear = request(here=(2, 0), memory=blocked["memory"], deposit_amount=None)
    resumed = run_controller(tmp_path, clear)
    assert resumed["actions"] == action("move", dx=1, dy=0)


def test_zero_energy_waits_away_from_home_but_can_charge_at_home(tmp_path: Path) -> None:
    result = run_controller(tmp_path, request(charge=0, amount=4))
    assert result["actions"] == []
    assert run_controller(tmp_path, request(here=(1, 0), charge=0))["actions"] == action(
        "charge", target=1
    )


def test_own_memory_and_legitimate_home_instructions_are_required(tmp_path: Path) -> None:
    incoming = request(memory={})
    assert run_controller(tmp_path, incoming)["actions"] == []
    first = run_controller(tmp_path, request(deposit=None))
    assert isinstance(first["memory"], dict) and first["memory"]["deposits"] == []
    second = run_controller(tmp_path, request())
    assert first["memory"] != second["memory"]


@pytest.mark.parametrize(
    "missing", ["grid.move", "resource.extract", "battery", "cargo", "position"]
)
def test_missing_hardware_does_not_gain_actions(tmp_path: Path, missing: str) -> None:
    incoming = request()
    observation = cast(dict[str, JsonValue], incoming["observation"])
    if missing in ("battery", "cargo"):
        del observation[missing]
    elif missing == "position":
        observation["position"] = None
    else:
        cast(list[JsonValue], incoming["capabilities"]).remove(missing)
    result = run_controller(tmp_path, incoming)
    if missing == "resource.extract":
        assert result["actions"] == action("move", dx=-1, dy=0)
    elif missing == "grid.move":
        # Extraction needs no locomotion when already beside a deposit.
        assert result["actions"] == action("extract", target=3)
    else:
        assert result["actions"] == []


def test_standalone_source_has_no_authority_or_protocol_imports() -> None:
    imports = {
        node.module.split(".")[0]
        for node in ast.walk(ast.parse(CONTROLLER.read_text()))
        if isinstance(node, ast.ImportFrom) and node.module
    } | {
        alias.name.split(".")[0]
        for node in ast.walk(ast.parse(CONTROLLER.read_text()))
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not imports & {"axium_rules", "axium_engine", "axium_runtime", "axium_protocol"}


@pytest.mark.parametrize("version", [1, 2, 3, 4, 6])
def test_incompatible_protocol_is_rejected(tmp_path: Path, version: int) -> None:
    incoming = request()
    incoming["protocol_version"] = version
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(CONTROLLER)],
        input=json.dumps(incoming),
        text=True,
        capture_output=True,
        cwd=tmp_path,
        timeout=5,
    )
    assert result.returncode != 0 and not result.stdout
