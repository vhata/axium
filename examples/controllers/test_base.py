"""Base software only learns from delivered messages, then ages those reports."""

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

from examples.controllers.base import JsonValue

SCRIPT = Path(__file__).with_name("base.py")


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
    tick: int, memory: JsonValue = None, messages: list[JsonValue] | None = None
) -> dict[str, JsonValue]:
    return {
        "protocol_version": 4,
        "tick": tick,
        "entity_id": 1,
        "observation": {
            "position": {"x": 1, "y": 5},
            "previous_outcomes": [],
            "storage": {"amount": 0, "capacity": 40},
            "radio": {"range": 3, "messages": messages or []},
        },
        "capabilities": ["radio.transmit"],
        "memory": {"peers": [2]} if memory is None else memory,
    }


def telemetry(sender: int = 2, *, observed: int = 2, sent: int = 2) -> dict[str, JsonValue]:
    return {
        "sender": sender,
        "sent_tick": sent,
        "payload": {
            "kind": "telemetry",
            "observed_tick": observed,
            "position": {"x": 3, "y": 5},
            "cargo": 1,
        },
    }


def test_report_is_already_aged_on_arrival_then_becomes_missing(tmp_path: Path) -> None:
    first = invoke(tmp_path, request(4, messages=[telemetry()]))
    memory = first["memory"]
    assert isinstance(memory, dict)
    assert memory["status"] == {"2": {"age": 2, "state": "recent_report"}}
    later = invoke(tmp_path, request(9, memory))
    assert isinstance(later["memory"], dict)
    assert later["memory"]["reports"] == memory["reports"]
    assert later["memory"]["status"] == {"2": {"age": 7, "state": "missing"}}
    assert later["actions"] == [
        {
            "action": "transmit",
            "arguments": {
                "recipient": 2,
                "payload": {"kind": "heartbeat", "instruction": "gather", "acknowledged_report": 2},
            },
        }
    ]


def test_no_report_does_not_invent_remote_state(tmp_path: Path) -> None:
    first = invoke(tmp_path, request(0))
    later = invoke(tmp_path, request(8, first["memory"]))
    assert isinstance(later["memory"], dict)
    assert later["memory"]["reports"] == {}
    assert later["memory"]["status"] == {"2": {"age": None, "state": "missing"}}


def test_sender_and_report_timestamps_are_checked(tmp_path: Path) -> None:
    result = invoke(
        tmp_path, request(4, messages=[telemetry(99), telemetry(observed=5), telemetry(sent=9)])
    )
    assert isinstance(result["memory"], dict) and result["memory"]["reports"] == {}
    first = invoke(tmp_path, request(4, messages=[telemetry()]))
    later = invoke(tmp_path, request(5, first["memory"], [telemetry(observed=1), telemetry()]))
    assert isinstance(later["memory"], dict) and isinstance(first["memory"], dict)
    assert later["memory"]["reports"] == first["memory"]["reports"]


def test_known_roster_rotates_with_one_transmission_and_hardware_is_required(
    tmp_path: Path,
) -> None:
    incoming = request(0, {"peers": [5, 2, 5]})
    first = invoke(tmp_path, incoming)
    later = invoke(tmp_path, request(1, first["memory"]))
    assert isinstance(first["actions"], list) and isinstance(later["actions"], list)
    assert (
        cast(dict[str, JsonValue], cast(dict[str, JsonValue], first["actions"][0])["arguments"])[
            "recipient"
        ]
        == 2
    )
    assert (
        cast(dict[str, JsonValue], cast(dict[str, JsonValue], later["actions"][0])["arguments"])[
            "recipient"
        ]
        == 5
    )
    incoming["capabilities"] = []
    cast(dict[str, JsonValue], incoming["observation"]).pop("radio")
    assert invoke(tmp_path, incoming)["actions"] == []


def test_other_instance_memory_does_not_arrive_without_messages(tmp_path: Path) -> None:
    informed = invoke(tmp_path, request(4, messages=[telemetry()]))
    blind = invoke(tmp_path, request(4))
    assert isinstance(informed["memory"], dict) and informed["memory"]["reports"]
    assert isinstance(blind["memory"], dict) and blind["memory"]["reports"] == {}
