"""Standalone protocol-v5 base software: known peers, heartbeats and aged reports.

A report is a peer's last-known claim, never a live remote-state query. Missing
reports are detected from logical ticks in this program, not from a host flag.
"""

from __future__ import annotations

import json
import sys
from typing import cast

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
REPORT_TIMEOUT = 6


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if request["protocol_version"] != 5:
        raise ValueError("base requires protocol version 5")
    tick, observation, capabilities = (
        request["tick"],
        request["observation"],
        request["capabilities"],
    )
    assert type(tick) is int and isinstance(observation, dict) and isinstance(capabilities, list)
    incoming = request["memory"]
    memory = dict(incoming) if isinstance(incoming, dict) else {}
    raw_peers = memory.get("peers", [])
    peers = (
        sorted({item for item in raw_peers if type(item) is int and item > 0})
        if isinstance(raw_peers, list)
        else []
    )
    old_reports = memory.get("reports", {})
    reports = dict(old_reports) if isinstance(old_reports, dict) else {}
    radio = observation.get("radio")
    messages = radio.get("messages", []) if isinstance(radio, dict) else []
    assert isinstance(messages, list)
    for envelope in messages:
        assert isinstance(envelope, dict)
        sender, sent, payload = envelope["sender"], envelope["sent_tick"], envelope["payload"]
        if (
            sender not in peers
            or not isinstance(payload, dict)
            or payload.get("kind") != "telemetry"
        ):
            continue
        observed = payload.get("observed_tick")
        if type(observed) is not int or type(sent) is not int or not 0 <= observed <= sent <= tick:
            continue
        old = reports.get(str(sender))
        if (
            isinstance(old, dict)
            and isinstance(old.get("observed_tick"), int)
            and observed <= cast(int, old["observed_tick"])
        ):
            continue
        reports[str(sender)] = {"observed_tick": observed, "received_tick": tick, "report": payload}
    started = memory.get("started_tick", tick)
    assert type(started) is int
    status: dict[str, JsonValue] = {}
    for peer in peers:
        last = reports.get(str(peer))
        observed = last.get("observed_tick") if isinstance(last, dict) else None
        age = tick - observed if type(observed) is int else None
        status[str(peer)] = {
            "age": age,
            "state": "missing"
            if (age if age is not None else tick - started) > REPORT_TIMEOUT
            else ("recent_report" if age is not None else "awaiting_report"),
        }
    actions: list[JsonValue] = []
    if peers and "radio.transmit" in capabilities and isinstance(radio, dict):
        peer = peers[tick % len(peers)]
        report = reports.get(str(peer))
        storage = observation.get("storage")
        instruction = (
            "return"
            if isinstance(storage, dict)
            and type(storage.get("amount")) is int
            and cast(int, storage["amount"]) > 0
            else "gather"
        )
        actions.append(
            {
                "action": "transmit",
                "arguments": {
                    "recipient": peer,
                    "payload": {
                        "kind": "heartbeat",
                        "instruction": instruction,
                        "acknowledged_report": report.get("observed_tick")
                        if isinstance(report, dict)
                        else None,
                    },
                },
            }
        )
    return {
        "protocol_version": 5,
        "actions": actions,
        "memory": {
            "version": 1,
            "started_tick": started,
            "peers": list[JsonValue](peers),
            "reports": reports,
            "status": status,
        },
        "diagnostics": [],
    }


if __name__ == "__main__":
    print(
        json.dumps(decide(cast(dict[str, JsonValue], json.load(sys.stdin))), separators=(",", ":"))
    )
