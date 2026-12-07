"""Version-five radio messages are bounded, recipient-local observations."""

from copy import deepcopy
from typing import cast

import pytest

from axium_protocol import (
    MAX_RADIO_PAYLOAD_BYTES,
    MAX_RADIO_PAYLOAD_DEPTH,
    MAX_SAFE_INTEGER,
    PROTOCOL_VERSION,
    JsonValue,
    ProtocolError,
    Request,
    Response,
    decode_json,
    decode_request,
    decode_response,
    encode_radio_payload,
    encode_request,
    encode_response,
    validate_request,
)


def request() -> Request:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "tick": 5,
        "entity_id": 1,
        "observation": {
            "position": {"x": 2, "y": 2},
            "previous_outcomes": [],
            "radio": {
                "range": 3,
                "messages": [
                    {"sender": 3, "sent_tick": 3, "payload": {"report": [1, "雪", True]}},
                    {"sender": 2, "sent_tick": 3, "payload": None},
                ],
            },
        },
        "capabilities": ["radio.transmit"],
        "memory": None,
    }


def test_radio_roundtrip_preserves_trace_order_and_arbitrary_json_values() -> None:
    incoming = request()
    assert decode_request(encode_request(incoming)) == incoming
    incoming["observation"]["radio"]["messages"] = []
    incoming["tick"] = 0
    assert decode_request(encode_request(incoming)) == incoming
    payloads: tuple[JsonValue, ...] = (None, True, 0, -1, 1.5, "", [], {"n": [None]})
    for payload in payloads:
        assert decode_json(encode_radio_payload(payload)) == payload


@pytest.mark.parametrize("version", [1, 2, 3, 4, 6, True, 5.0])
def test_other_protocol_versions_are_rejected(version: object) -> None:
    incoming = cast(dict[str, object], request())
    incoming["protocol_version"] = version
    with pytest.raises(ProtocolError, match="Unsupported"):
        encode_request(incoming)
    with pytest.raises(ProtocolError, match="Unsupported"):
        encode_response({"protocol_version": version, "actions": [], "memory": None})


@pytest.mark.parametrize("mutation", ["no_capability", "no_position", "no_view"])
def test_radio_view_requires_own_hardware_and_position(mutation: str) -> None:
    incoming = request()
    if mutation == "no_capability":
        incoming["capabilities"] = []
    elif mutation == "no_position":
        incoming["observation"]["position"] = None
    else:
        del incoming["observation"]["radio"]
    with pytest.raises(ProtocolError, match="capability and position"):
        validate_request(incoming)
    incoming = request()
    incoming["observation"]["position"] = None
    del incoming["observation"]["radio"]
    assert validate_request(incoming) == incoming


@pytest.mark.parametrize("radius", [0, -1, True, 1.5, MAX_SAFE_INTEGER + 1])
def test_radio_range_is_a_positive_safe_integer(radius: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["radio"])["range"] = radius
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize(
    "field,value",
    [
        ("sender", 0),
        ("sender", True),
        ("sender", 1),
        ("sender", 2),
        ("sender", MAX_SAFE_INTEGER + 1),
        ("sent_tick", -1),
        ("sent_tick", True),
        ("sent_tick", 2),
        ("sent_tick", 4),
        ("sent_tick", 5),
        ("recipient", 1),
        ("position", {"x": 3, "y": 3}),
        ("payload", "x" * 1023),
    ],
)
def test_radio_envelopes_reject_invalid_or_privileged_fields(field: str, value: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["radio"]["messages"][0])[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize("field", ["sender", "sent_tick", "payload"])
def test_received_envelopes_require_all_fields(field: str) -> None:
    incoming = request()
    del cast(dict[str, object], incoming["observation"]["radio"]["messages"][0])[field]
    with pytest.raises(ProtocolError):
        validate_request(incoming)


def test_duplicate_messages_and_extra_topology_are_rejected() -> None:
    incoming = request()
    incoming["observation"]["radio"]["messages"].append(
        deepcopy(incoming["observation"]["radio"]["messages"][0])
    )
    with pytest.raises(ProtocolError, match="unique"):
        validate_request(incoming)
    for field, value in (("connected", True), ("neighbors", [2, 3]), ("pending", [])):
        incoming = request()
        cast(dict[str, object], incoming["observation"]["radio"])[field] = value
        with pytest.raises(ProtocolError):
            validate_request(incoming)


def test_payload_limits_count_canonical_utf8_bytes_and_depth() -> None:
    assert len(encode_radio_payload("x" * 1022).encode()) == MAX_RADIO_PAYLOAD_BYTES
    assert len(encode_radio_payload("雪" * 340 + "xx").encode()) == MAX_RADIO_PAYLOAD_BYTES
    for payload in ("x" * 1023, "雪" * 341, "\n" * 512):
        with pytest.raises(ProtocolError, match="bytes"):
            encode_radio_payload(payload)
    assert encode_radio_payload({"z": 1, "a": [2]}) == '{"a":[2],"z":1}'
    nested: JsonValue = None
    for _ in range(MAX_RADIO_PAYLOAD_DEPTH):
        nested = [nested]
    assert decode_json(encode_radio_payload(nested)) == nested
    with pytest.raises(ProtocolError, match="depth"):
        encode_radio_payload([nested])
    cyclic: list[object] = []
    cyclic.append(cyclic)
    with pytest.raises(ProtocolError, match="depth"):
        encode_radio_payload(cyclic)


@pytest.mark.parametrize(
    "payload",
    [float("nan"), float("inf"), MAX_SAFE_INTEGER + 1, "\ud800", {1: 2}, (1, 2)],
)
def test_radio_payloads_use_normal_json_interoperability_rules(payload: object) -> None:
    with pytest.raises(ProtocolError):
        encode_radio_payload(payload)


def test_action_payload_bounds_remain_a_rules_rejection_not_a_whole_response_failure() -> None:
    response: Response = {
        "protocol_version": PROTOCOL_VERSION,
        "actions": [{"action": "transmit", "arguments": {"recipient": 2, "payload": "x" * 1023}}],
        "memory": {"attempted": True},
    }
    assert decode_response(encode_response(response)) == response
