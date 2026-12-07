"""Run the expedition as an independent process with synthetic public inputs."""

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from examples.controllers.expedition import JsonValue

SCRIPT = Path(__file__).with_name("expedition.py")


def invoke(tmp_path: Path, incoming: dict[str, JsonValue]) -> dict[str, JsonValue]:
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPT)],
        input=json.dumps(incoming),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=True,
        timeout=5,
    )
    assert not result.stderr
    return cast(dict[str, JsonValue], json.loads(result.stdout))


def request(
    *,
    tick: int = 10,
    heartbeat: int | None = 3,
    policy: str = "resilient",
    charge: int = 20,
    amount: int = 1,
    memory: JsonValue = None,
    floor: tuple[tuple[int, int], ...] = ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0)),
    messages: list[JsonValue] | None = None,
) -> dict[str, JsonValue]:
    cells: list[JsonValue] = [{"position": {"x": x, "y": y}, "traversable": True} for x, y in floor]
    return {
        "protocol_version": 5,
        "tick": tick,
        "entity_id": 2,
        "observation": {
            "position": {"x": 3, "y": 0},
            "previous_outcomes": [],
            "battery": {"charge": charge, "capacity": 24},
            "cargo": {"amount": amount, "capacity": 4},
            "camera": {
                "range": 4,
                "cells": cells,
                "entities": [
                    {
                        "entity_id": 3,
                        "position": {"x": 4, "y": 0},
                        "blocking": False,
                        "services": ["deposit"],
                    }
                ],
            },
            "nearby": [{"entity_id": 3, "position": {"x": 4, "y": 0}, "deposit": {"amount": 20}}],
            "radio": {"range": 2, "messages": messages or []},
        },
        "capabilities": [
            "grid.camera",
            "grid.move",
            "radio.transmit",
            "resource.charge",
            "resource.deliver",
            "resource.extract",
        ],
        "memory": memory
        if memory is not None
        else {
            "version": 1,
            "home": {"entity_id": 1, "position": {"x": 0, "y": 0}},
            "policy": policy,
            "mode": "gather",
            "started_tick": 0,
            "last_heartbeat_tick": heartbeat,
            "instruction": "gather",
            "cells": cells,
            "visited": [],
            "deposits": [],
        },
    }


def physical(response: dict[str, JsonValue]) -> list[JsonValue]:
    actions = response["actions"]
    assert isinstance(actions, list)
    return [item for item in actions if isinstance(item, dict) and item["action"] != "transmit"]


def heartbeat(sent: int, sender: int = 1) -> dict[str, JsonValue]:
    return {
        "sender": sender,
        "sent_tick": sent,
        "payload": {"kind": "heartbeat", "instruction": "gather"},
    }


def test_heartbeat_loss_changes_collection_to_return_with_transmission(tmp_path: Path) -> None:
    connected = invoke(tmp_path, request(heartbeat=8))
    assert physical(connected) == [{"action": "extract", "arguments": {"target": 3}}]
    lost = invoke(tmp_path, request())
    assert physical(lost) == [{"action": "move", "arguments": {"dx": -1, "dy": 0}}]
    assert isinstance(lost["actions"], list) and len(lost["actions"]) == 2
    assert isinstance(lost["memory"], dict)
    assert lost["memory"]["mode"] == "fallback_return" and lost["memory"]["losses"] == 1
    assert lost["memory"]["contact_lost"] is True


def test_matched_wait_policy_has_no_physical_progress_but_keeps_trying_radio(
    tmp_path: Path,
) -> None:
    result = invoke(tmp_path, request(policy="wait"))
    assert not physical(result)
    assert isinstance(result["actions"], list) and len(result["actions"]) == 1
    assert isinstance(result["memory"], dict) and result["memory"]["mode"] == "wait_contact"


def test_recovery_does_not_cancel_latched_return_or_lose_discoveries(tmp_path: Path) -> None:
    lost = invoke(tmp_path, request())
    late = invoke(tmp_path, request(tick=11, memory=lost["memory"], messages=[heartbeat(4)]))
    assert isinstance(late["memory"], dict) and late["memory"]["contact_lost"] is True
    restored = invoke(tmp_path, request(tick=12, memory=late["memory"], messages=[heartbeat(10)]))
    assert isinstance(restored["memory"], dict)
    assert restored["memory"]["mode"] == "fallback_return"
    assert restored["memory"]["recontacts"] == 1 and restored["memory"]["contact_lost"] is False
    assert physical(restored) == [{"action": "move", "arguments": {"dx": -1, "dy": 0}}]
    action = cast(dict[str, JsonValue], cast(list[JsonValue], restored["actions"])[-1])
    payload = cast(dict[str, JsonValue], cast(dict[str, JsonValue], action["arguments"])["payload"])
    assert isinstance(payload["discovery"], dict)
    assert payload["discovery"]["entity_id"] == 3 and payload["discovery"]["amount_tick"] == 12
    assert payload["cargo"] == 1 and payload["recontacts"] == 1


def test_unknown_sender_and_stale_or_future_heartbeat_cannot_restore_contact(
    tmp_path: Path,
) -> None:
    result = invoke(tmp_path, request(messages=[heartbeat(9, 99), heartbeat(2), heartbeat(100)]))
    assert isinstance(result["memory"], dict)
    assert result["memory"]["last_heartbeat_tick"] == 3 and result["memory"]["contact_lost"] is True


def test_fallback_uses_known_detour_and_low_energy_never_creates_a_move(tmp_path: Path) -> None:
    floor = ((0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (3, 2), (3, 1), (3, 0), (4, 0))
    routed = invoke(tmp_path, request(floor=floor))
    assert physical(routed) == [{"action": "move", "arguments": {"dx": 0, "dy": 1}}]
    depleted = invoke(tmp_path, request(charge=0))
    assert not physical(depleted)
    assert isinstance(depleted["actions"], list) and len(depleted["actions"]) == 1


def test_cargo_full_and_energy_reserve_return_even_before_heartbeat_loss(tmp_path: Path) -> None:
    for incoming in (request(heartbeat=8, amount=4), request(heartbeat=8, charge=5)):
        result = invoke(tmp_path, incoming)
        assert physical(result) == [{"action": "move", "arguments": {"dx": -1, "dy": 0}}]


def test_missing_radio_does_not_stop_installed_local_fallback(tmp_path: Path) -> None:
    incoming = request()
    cast(dict[str, JsonValue], incoming["observation"]).pop("radio")
    cast(list[JsonValue], incoming["capabilities"]).remove("radio.transmit")
    result = invoke(tmp_path, incoming)
    assert result["actions"] == [{"action": "move", "arguments": {"dx": -1, "dy": 0}}]


def test_no_clear_known_return_route_waits_without_inventing_floor(tmp_path: Path) -> None:
    result = invoke(tmp_path, request(floor=((3, 0), (4, 0))))
    assert not physical(result)
    assert isinstance(result["memory"], dict)
    assert (
        result["memory"]["decision"]
        == "No clear remembered route to charging reach; waiting locally."
    )


@pytest.mark.parametrize("version", [1, 2, 3, 4, 6])
def test_incompatible_wire_version_fails(tmp_path: Path, version: int) -> None:
    incoming = request()
    incoming["protocol_version"] = version
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPT)],
        input=json.dumps(incoming),
        text=True,
        capture_output=True,
        cwd=tmp_path,
        timeout=5,
    )
    assert result.returncode != 0 and not result.stdout


def test_player_sources_import_only_standard_library() -> None:
    for script in (SCRIPT, SCRIPT.with_name("base.py")):
        modules = {
            node.module.split(".")[0]
            for node in ast.walk(ast.parse(script.read_text()))
            if isinstance(node, ast.ImportFrom) and node.module
        } | {
            name.name.split(".")[0]
            for node in ast.walk(ast.parse(script.read_text()))
            if isinstance(node, ast.Import)
            for name in node.names
        }
        assert modules <= {"__future__", "json", "sys", "collections", "dataclasses", "typing"}
