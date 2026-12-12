"""One expedition reports its departure to one base, over protocol 5 radio."""

import json
import sys

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]

ROUND_TRIP = 4  # Two ticks for the report and two for the acknowledgement.
MAX_SENDS = 3


def decide(request: dict[str, JsonValue]) -> dict[str, JsonValue]:
    tick, incoming = request["tick"], request["memory"]
    observation, capabilities = request["observation"], request["capabilities"]
    assert request["protocol_version"] == 5 and type(tick) is int
    assert isinstance(incoming, dict) and isinstance(observation, dict)
    assert isinstance(capabilities, list)
    memory = dict(incoming)
    peer, report_id = memory["peer"], memory["report_id"]
    assert type(peer) is int and isinstance(report_id, str)
    radio = observation.get("radio")
    messages = radio.get("messages", []) if isinstance(radio, dict) else []
    assert isinstance(messages, list)
    can_send = isinstance(radio, dict) and "radio.transmit" in capabilities

    def received(kind: str) -> bool:
        return any(
            isinstance(message, dict)
            and message.get("sender") == peer
            and message.get("payload") == {"kind": kind, "id": report_id}
            for message in messages
        )

    actions: list[JsonValue] = []
    outgoing = None
    if memory["role"] == "base":
        if received("departure"):
            # Count the job once, but answer every copy in case the ACK was lost.
            if memory.get("counted_id") != report_id:
                count = memory["departures"]
                assert type(count) is int
                memory.update(counted_id=report_id, departures=count + 1)
            outgoing = "ack"
    else:
        # Walk out and back on a fixed route, independently of the radio.
        if "grid.move" in capabilities and (tick < 4 or 5 <= tick < 9):
            dx = 1 if tick < 4 else -1
            actions.append({"action": "move", "arguments": {"dx": dx, "dy": 0}})

        if memory["status"] == "waiting":
            sends, due = memory["sends"], memory["due"]
            assert type(sends) is int and type(due) is int
            # Check the inbox first, even on the last deadline.
            if sends and received("ack"):
                memory["status"] = "confirmed"
            elif tick >= due:
                if sends >= MAX_SENDS:
                    memory["status"] = "unconfirmed"
                elif can_send:
                    outgoing = "departure"
                    memory.update(sends=sends + 1, due=tick + ROUND_TRIP)

    if outgoing and can_send:
        payload: dict[str, JsonValue] = {"kind": outgoing, "id": report_id}
        actions.append({"action": "transmit", "arguments": {"recipient": peer, "payload": payload}})
    return {"protocol_version": 5, "actions": actions, "memory": memory}


if __name__ == "__main__":
    request = json.load(sys.stdin)
    # Optional demonstration fault. Exit before returning any actions or memory.
    if sys.argv[1:] == [f"--fail-at={request['tick']}"]:
        sys.exit(1)
    json.dump(decide(request), sys.stdout)
