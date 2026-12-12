"""Player policies run without installed engine, protocol or runtime packages."""

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from examples.controllers.combat_controller import JsonValue

SCRIPT = Path(__file__).with_name("combat_controller.py")


def invoke(
    tmp_path: Path, incoming: dict[str, JsonValue], role: str = "expedition"
) -> dict[str, JsonValue]:
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPT), role],
        input=json.dumps(incoming),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=True,
        timeout=5,
    )
    assert not result.stderr
    return cast(dict[str, JsonValue], json.loads(result.stdout))


def condition(key: str, integrity: int = 1) -> dict[str, JsonValue]:
    return {"component": key, "integrity": integrity, "maximum": 1, "functional": integrity > 0}


def request(policy: str = "incapacitate") -> dict[str, JsonValue]:
    return {
        "protocol_version": 5,
        "tick": 2,
        "entity_id": 2,
        "capabilities": [
            "combat.attack",
            "combat.recover",
            "grid.camera",
            "grid.move",
            "radio.transmit",
            "resource.charge",
            "resource.deliver",
            "resource.extract",
        ],
        "observation": {
            "position": {"x": 3, "y": 3},
            "previous_outcomes": [],
            "battery": {"charge": 20, "capacity": 30},
            "cargo": {"amount": 0, "capacity": 4},
            "weapon": {"range": 2, "damage": 1, "energy_cost": 2},
            "hardware": [condition("radio"), condition("walking")],
            "camera": {
                "range": 4,
                "cells": [
                    {"position": {"x": x, "y": y}, "traversable": True}
                    for y in range(1, 6)
                    for x in range(1, 8)
                ],
                "entities": [
                    {
                        "entity_id": 3,
                        "position": {"x": 5, "y": 3},
                        "hardware": [
                            condition("structure"),
                            condition("walking"),
                            condition("weapon"),
                        ],
                    },
                    {
                        "entity_id": 4,
                        "position": {"x": 6, "y": 3},
                        "blocking": False,
                        "services": ["deposit"],
                    },
                ],
            },
            "radio": {"range": 8, "messages": []},
        },
        "memory": {"policy": policy, "home": {"entity_id": 1, "position": {"x": 1, "y": 3}}},
    }


def physical(response: dict[str, JsonValue]) -> list[JsonValue]:
    actions = response["actions"]
    assert isinstance(actions, list)
    return [item for item in actions if isinstance(item, dict) and item["action"] != "transmit"]


def observation(incoming: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return cast(dict[str, JsonValue], incoming["observation"])


def target(incoming: dict[str, JsonValue]) -> dict[str, JsonValue]:
    camera = cast(dict[str, JsonValue], observation(incoming)["camera"])
    return cast(dict[str, JsonValue], cast(list[JsonValue], camera["entities"])[0])


def test_avoidance_retreats_and_remembers_contact_without_attacking(tmp_path: Path) -> None:
    result = invoke(tmp_path, request("avoid"))
    assert physical(result) == [{"action": "move", "arguments": {"dx": -1, "dy": 0}}]
    memory = cast(dict[str, JsonValue], result["memory"])
    assert memory["retreated_from_contact"] is True and memory["mode"] == "return"


def test_incapacitation_targets_operational_weapon_then_locomotion(tmp_path: Path) -> None:
    incoming = request()
    assert physical(invoke(tmp_path, incoming)) == [
        {"action": "attack", "arguments": {"target": 3, "component": "weapon"}}
    ]
    target(incoming)["hardware"] = [
        condition("structure"),
        condition("walking"),
        condition("weapon", 0),
    ]
    assert physical(invoke(tmp_path, incoming)) == [
        {"action": "attack", "arguments": {"target": 3, "component": "walking"}}
    ]
    target(incoming)["hardware"] = [
        condition("structure"),
        condition("walking", 0),
        condition("weapon", 0),
    ]
    assert all(
        cast(dict[str, JsonValue], item)["action"] != "attack"
        for item in physical(invoke(tmp_path, incoming))
    )


def test_destruction_policy_requires_identifiable_structure(tmp_path: Path) -> None:
    incoming = request("destroy")
    assert physical(invoke(tmp_path, incoming)) == [
        {"action": "attack", "arguments": {"target": 3, "component": "structure"}}
    ]
    target(incoming)["hardware"] = [condition("weapon")]
    assert all(
        cast(dict[str, JsonValue], item)["action"] != "attack"
        for item in physical(invoke(tmp_path, incoming))
    )


def test_radio_failure_keeps_local_attack_and_records_loss(tmp_path: Path) -> None:
    incoming = request()
    observation(incoming).pop("radio")
    observation(incoming)["hardware"] = [condition("radio", 0), condition("walking")]
    cast(list[JsonValue], incoming["capabilities"]).remove("radio.transmit")
    result = invoke(tmp_path, incoming)
    assert result["actions"] == [
        {"action": "attack", "arguments": {"target": 3, "component": "weapon"}}
    ]
    assert cast(dict[str, JsonValue], result["memory"])["losses"] == {"radio": 2}


def test_camera_loss_uses_contact_recovery_without_enemy_knowledge(tmp_path: Path) -> None:
    incoming = request("destroy")
    observation(incoming).pop("camera")
    cast(list[JsonValue], incoming["capabilities"]).remove("grid.camera")
    observation(incoming)["nearby"] = [
        {"entity_id": 3, "position": {"x": 4, "y": 3}, "recovery": {"amount": 9}}
    ]
    assert physical(invoke(tmp_path, incoming)) == [
        {"action": "recover", "arguments": {"target": 3, "amount": 4}}
    ]


def test_corridor_blocker_applies_only_while_visible(tmp_path: Path) -> None:
    incoming = request()
    view = observation(incoming)
    view["camera"] = {
        "range": 1,
        "cells": [{"position": {"x": x, "y": 3}, "traversable": True} for x in range(2, 5)],
        "entities": [{"entity_id": 3, "position": {"x": 2, "y": 3}}],
    }
    memory = cast(dict[str, JsonValue], incoming["memory"])
    memory["mode"] = "return"
    memory["blockers"] = [{"x": 2, "y": 3}]
    blocked = invoke(tmp_path, incoming)
    assert physical(blocked) == []
    assert isinstance(blocked["memory"], dict) and "blockers" not in blocked["memory"]

    # Lose the camera without seeing the cell clear. The known floor
    # still leads home, and the rules can reject the move if occupied.
    incoming["tick"] = 3
    incoming["memory"] = blocked["memory"]
    view.pop("camera")
    cast(list[JsonValue], incoming["capabilities"]).remove("grid.camera")
    assert physical(invoke(tmp_path, incoming)) == [
        {"action": "move", "arguments": {"dx": -1, "dy": 0}}
    ]


@pytest.mark.parametrize("role", ["expedition", "guard", "base"])
def test_reset_memory_idles_without_inventing_instructions(tmp_path: Path, role: str) -> None:
    incoming = request()
    incoming["memory"] = None
    result = invoke(tmp_path, incoming, role)
    assert result["protocol_version"] == 5
    assert result["actions"] == [] and result["memory"] is None
    assert result["diagnostics"] == [f"Missing deployment instructions for {role}."]


def test_blind_return_uses_remembered_floor_and_never_invents_a_path(tmp_path: Path) -> None:
    incoming = request()
    seen = invoke(tmp_path, incoming)
    incoming["memory"] = seen["memory"]
    memory = cast(dict[str, JsonValue], incoming["memory"])
    memory["mode"] = "return"
    observation(incoming).pop("camera")
    cast(list[JsonValue], incoming["capabilities"]).remove("grid.camera")
    assert physical(invoke(tmp_path, incoming)) == [
        {"action": "move", "arguments": {"dx": -1, "dy": 0}}
    ]
    memory["floor"] = []
    assert physical(invoke(tmp_path, incoming)) == []


def test_guard_uses_visible_armed_entrant_and_stops_without_camera(tmp_path: Path) -> None:
    incoming = request()
    incoming["memory"] = {"post": {"x": 3, "y": 3}, "targets": ["walking", "structure"]}
    assert physical(invoke(tmp_path, incoming, "guard")) == [
        {"action": "attack", "arguments": {"target": 3, "component": "walking"}}
    ]
    observation(incoming).pop("camera")
    assert physical(invoke(tmp_path, incoming, "guard")) == []


def test_guard_does_not_infer_hostility_from_identity_or_unarmed_presence(tmp_path: Path) -> None:
    incoming = request()
    incoming["memory"] = {"post": {"x": 3, "y": 3}}
    target(incoming)["hardware"] = [condition("structure"), condition("walking")]
    assert physical(invoke(tmp_path, incoming, "guard")) == []


def test_base_repairs_only_known_peer_from_contact_and_keeps_dated_reports(tmp_path: Path) -> None:
    incoming = request()
    incoming["memory"] = {"peers": [3]}
    cast(list[JsonValue], incoming["capabilities"]).append("combat.repair")
    view = observation(incoming)
    view["storage"] = {"amount": 1, "capacity": 10}
    view["nearby"] = [
        {
            "entity_id": 99,
            "position": {"x": 3, "y": 2},
            "repair": {"hardware": [condition("weapon", 0)]},
        },
        {
            "entity_id": 3,
            "position": {"x": 4, "y": 3},
            "repair": {"hardware": [condition("radio", 0)]},
        },
    ]
    view["radio"] = {
        "range": 8,
        "messages": [
            {
                "sender": 99,
                "sent_tick": 0,
                "payload": {"kind": "encounter_report", "observed_tick": 0},
            },
            {
                "sender": 3,
                "sent_tick": 0,
                "payload": {
                    "kind": "encounter_report",
                    "observed_tick": 0,
                    "losses": {"camera": 0},
                },
            },
        ],
    }
    result = invoke(tmp_path, incoming, "base")
    assert physical(result) == [
        {"action": "repair", "arguments": {"target": 3, "component": "radio"}}
    ]
    memory = cast(dict[str, JsonValue], result["memory"])
    reports = cast(dict[str, JsonValue], memory["reports"])
    assert set(reports) == {"3"} and memory["report_ages"] == {"3": 2}
    view["storage"] = {"amount": 0, "capacity": 10}
    assert physical(invoke(tmp_path, incoming, "base")) == []


@pytest.mark.parametrize("version", [1, 2, 3, 4, 6])
def test_unsupported_protocol_is_rejected(tmp_path: Path, version: int) -> None:
    incoming = request()
    incoming["protocol_version"] = version
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPT), "expedition"],
        input=json.dumps(incoming),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=5,
    )
    assert result.returncode != 0 and not result.stdout


def test_source_imports_only_standard_library() -> None:
    tree = ast.parse(SCRIPT.read_text())
    imports = {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    } | {
        name.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for name in node.names
    }
    assert imports <= {"__future__", "json", "sys", "collections", "typing"}
