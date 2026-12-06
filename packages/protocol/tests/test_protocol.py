"""Controller message contracts without authoritative package imports."""

import ast
from copy import deepcopy
from pathlib import Path
from typing import cast

import pytest

import axium_protocol
from axium_protocol import (
    MAX_JSON_DEPTH,
    MAX_SAFE_INTEGER,
    PROTOCOL_VERSION,
    JsonValue,
    Observation,
    ProtocolError,
    Request,
    Response,
    decode_json,
    decode_request,
    decode_response,
    encode_json,
    encode_request,
    encode_response,
    validate_request,
    validate_response,
)


def request() -> Request:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "tick": 7,
        "entity_id": 2,
        "observation": {
            "position": {"x": 1, "y": -2},
            "previous_outcomes": [
                {"index": 0, "action": "move", "status": "applied", "reason": None},
                {"index": 1, "action": "move", "status": "rejected", "reason": "blocked"},
            ],
        },
        "capabilities": ["grid.move"],
        "memory": {"trail": [[1, -2]], "enabled": True, "label": "雪", "weight": 1.5},
    }


def response() -> Response:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "actions": [{"action": "move", "arguments": {"dx": 1, "dy": 0}}],
        "memory": {"steps": 1},
        "diagnostics": ["moving east"],
    }


def test_message_roundtrips() -> None:
    before = deepcopy(request())
    assert decode_request(encode_request(before)) == before
    assert decode_request(encode_request(before).decode("utf-8")) == before
    assert before == request()
    assert decode_response(encode_response(response())) == response()


def test_minimal_messages_and_unknown_proposals() -> None:
    incoming = request()
    incoming["observation"] = {"position": None, "previous_outcomes": []}
    incoming["capabilities"] = []
    incoming["memory"] = None
    assert validate_request(incoming) == incoming
    outgoing: Response = {"protocol_version": 1, "actions": [], "memory": None}
    assert validate_response(outgoing) == outgoing
    outgoing["actions"] = [
        {"action": "future.action", "arguments": {"arbitrary": [None, True, {"nested": 1}]}},
        {"action": "move", "arguments": {"dx": 999, "dy": "bad game argument"}},
    ]
    assert decode_response(encode_response(outgoing)) == outgoing


def test_json_memory_canonicalization_and_boundaries() -> None:
    value: JsonValue = {"z": [None, True, False, 1.5], "a": {"雪": "☀"}}
    assert encode_json(value) == '{"a":{"雪":"☀"},"z":[null,true,false,1.5]}'
    assert decode_json(encode_json(value)) == value
    for integer in (-MAX_SAFE_INTEGER, MAX_SAFE_INTEGER):
        assert decode_json(encode_json(integer)) == integer
    nested: JsonValue = None
    for _ in range(MAX_JSON_DEPTH):
        nested = [nested]
    assert decode_json(encode_json(nested)) == nested
    with pytest.raises(ProtocolError, match="depth"):
        encode_json([nested])
    with pytest.raises(ProtocolError, match="depth"):
        decode_json("[" * (MAX_JSON_DEPTH + 1) + "0" + "]" * (MAX_JSON_DEPTH + 1))


@pytest.mark.parametrize(
    "encoded",
    [
        b"\xff",
        '{"a":1,"a":2}',
        '{"a":{"b":1,"b":2}}',
        "NaN",
        "Infinity",
        "-Infinity",
        "1e400",
        '"\\ud800"',
        '"\\udfff"',
        '{"\\ud800":0}',
        "{} {}",
        "",
        "[1,]",
        "[" * 2000 + "]" * 2000,
        str(MAX_SAFE_INTEGER + 1),
        "9" * 5000,
    ],
)
def test_malformed_json_is_a_protocol_error(encoded: bytes | str) -> None:
    with pytest.raises(ProtocolError):
        decode_json(encoded)


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        MAX_SAFE_INTEGER + 1,
        -MAX_SAFE_INTEGER - 1,
        "\ud800",
        {"\udfff": 1},
        {1: "bad key"},
        (1, 2),
        b"bytes",
        {1, 2},
        object(),
    ],
)
def test_invalid_programmatic_values_are_rejected_everywhere(value: object) -> None:
    with pytest.raises(ProtocolError):
        encode_json(value)
    incoming = cast(dict[str, object], request())
    incoming["memory"] = {"nested": [value]}
    with pytest.raises(ProtocolError):
        validate_request(incoming)
    outgoing = cast(dict[str, object], response())
    outgoing["memory"] = {"nested": [value]}
    with pytest.raises(ProtocolError):
        validate_response(outgoing)


def test_cyclic_programmatic_memory_is_a_protocol_error() -> None:
    memory: list[object] = []
    memory.append(memory)
    with pytest.raises(ProtocolError, match="depth"):
        encode_json(memory)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("protocol_version", 2),
        ("protocol_version", True),
        ("protocol_version", 1.0),
        ("tick", -1),
        ("tick", True),
        ("tick", 1.0),
        ("entity_id", 0),
        ("entity_id", False),
        ("entity_id", "1"),
        ("capabilities", ["grid.move", "grid.move"]),
        ("capabilities", [""]),
        ("capabilities", [None]),
        ("capabilities", "grid.move"),
        ("observation", None),
        ("authoritative_world", {}),
    ],
)
def test_invalid_request_fields(field: str, value: object) -> None:
    incoming = cast(dict[str, object], request())
    incoming[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize(
    "observation",
    [
        {"position": {"x": True, "y": 0}, "previous_outcomes": []},
        {"position": {"x": 1.0, "y": 0}, "previous_outcomes": []},
        {"position": {"x": 0}, "previous_outcomes": []},
        {"position": {"x": 0, "y": 0, "terrain": []}, "previous_outcomes": []},
        {"position": None, "previous_outcomes": {}, "map": []},
        {"position": None, "previous_outcomes": {}},
        {"position": None, "previous_outcomes": [], "other_entities": []},
    ],
)
def test_invalid_observations(observation: object) -> None:
    incoming = cast(dict[str, object], request())
    incoming["observation"] = observation
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("index", -1),
        ("index", False),
        ("action", ""),
        ("status", "unknown"),
        ("reason", "impassable_terrain"),
        ("reason", None),
        ("entity_id", 99),
    ],
)
def test_invalid_outcomes(field: str, value: object) -> None:
    incoming = request()
    outcome = cast(dict[str, object], incoming["observation"]["previous_outcomes"][1])
    outcome[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)
    applied = request()
    applied["observation"]["previous_outcomes"][0]["reason"] = "blocked"
    with pytest.raises(ProtocolError):
        validate_request(applied)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("protocol_version", 0),
        ("protocol_version", True),
        ("actions", {}),
        ("actions", [None]),
        ("actions", [{"action": "", "arguments": {}}]),
        ("actions", [{"action": "move", "arguments": []}]),
        ("actions", [{"action": "move"}]),
        ("actions", [{"action": "move", "arguments": {}, "actor": 999}]),
        ("actions", [{"action": "move", "arguments": {}, "entity_id": 999}]),
        ("actions", [{"action": "move", "arguments": {}, "tick": 7}]),
        ("diagnostics", "message"),
        ("diagnostics", [1]),
        ("entity_id", 999),
        ("tick", 7),
    ],
)
def test_invalid_responses(field: str, value: object) -> None:
    outgoing = cast(dict[str, object], response())
    outgoing[field] = value
    with pytest.raises(ProtocolError):
        validate_response(outgoing)


def test_missing_required_fields_and_nonobject_messages() -> None:
    for key in request():
        incoming = dict(request())
        del incoming[key]
        with pytest.raises(ProtocolError):
            validate_request(incoming)
    for key in ("protocol_version", "actions", "memory"):
        outgoing = dict(response())
        del outgoing[key]
        with pytest.raises(ProtocolError):
            validate_response(outgoing)
    nonobjects: list[object] = [None, [], "text", True]
    for value in nonobjects:
        with pytest.raises(ProtocolError):
            validate_request(value)
        with pytest.raises(ProtocolError):
            validate_response(value)


def test_protocol_has_no_authoritative_imports() -> None:
    source = Path(axium_protocol.__file__).read_text()
    imports = {
        name
        for node in ast.walk(ast.parse(source))
        for name in (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else []
        )
    }
    assert not {name.split(".")[0] for name in imports} & {
        "axium_engine",
        "axium_rules",
        "axium_runtime",
    }


def test_outcome_reasons_are_coarse_and_observation_is_own_state_only() -> None:
    observation: Observation = {
        "position": None,
        "previous_outcomes": [
            {"index": 0, "action": "move", "status": "rejected", "reason": "unavailable"},
            {"index": 1, "action": "unknown", "status": "rejected", "reason": "invalid_action"},
        ],
    }
    incoming = request()
    incoming["observation"] = observation
    assert decode_request(encode_request(incoming))["observation"] == observation
