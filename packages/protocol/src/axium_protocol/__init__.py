"""Versioned controller messages, independent of authoritative simulation types.

Messages use JSON-compatible Python values. Validation rejects unknown fields,
nonfinite floats, integers outside JavaScript's exact range and Unicode
surrogates. Root values have depth zero; nested values may reach depth 64.
Transport byte limits belong to the runtime, not this schema.
"""

import json
import math
from typing import Literal, NotRequired, TypedDict, cast

PROTOCOL_VERSION = 1
MAX_SAFE_INTEGER = 2**53 - 1
MAX_JSON_DEPTH = 64

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]


class Position(TypedDict):
    x: int
    y: int


class Outcome(TypedDict):
    index: int
    action: str
    status: Literal["applied", "rejected"]
    reason: Literal["blocked", "unavailable", "invalid_action"] | None


class Observation(TypedDict):
    position: Position | None
    previous_outcomes: list[Outcome]


class Action(TypedDict):
    action: str
    arguments: dict[str, JsonValue]


class Request(TypedDict):
    protocol_version: int
    tick: int
    entity_id: int
    observation: Observation
    capabilities: list[str]
    memory: JsonValue


class Response(TypedDict):
    protocol_version: int
    actions: list[Action]
    memory: JsonValue
    diagnostics: NotRequired[list[str]]


class ProtocolError(ValueError):
    """Malformed JSON or a message that does not satisfy this protocol version."""


def _validate_json(value: object, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise ProtocolError(f"JSON nesting exceeds depth {MAX_JSON_DEPTH}")
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        if not -MAX_SAFE_INTEGER <= value <= MAX_SAFE_INTEGER:
            raise ProtocolError("JSON integer is outside the interoperable range")
    elif type(value) is float:
        if not math.isfinite(value):
            raise ProtocolError("JSON numbers must be finite")
    elif type(value) is str:
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise ProtocolError("JSON strings must contain valid Unicode") from error
    elif type(value) is list:
        for item in value:
            _validate_json(item, depth + 1)
    elif type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ProtocolError("JSON object keys must be strings")
            _validate_json(key, depth)
            _validate_json(item, depth + 1)
    else:
        raise ProtocolError("Value is not a JSON type")


def _object(value: JsonValue, name: str) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise ProtocolError(f"{name} must be an object")
    return value


def _fields(
    value: dict[str, JsonValue],
    required: set[str],
    optional: set[str] | None = None,
) -> None:
    if not required <= value.keys() or value.keys() - required - (optional or set()):
        raise ProtocolError("Object has missing or unknown fields")


def _array(value: JsonValue, name: str) -> list[JsonValue]:
    if not isinstance(value, list):
        raise ProtocolError(f"{name} must be an array")
    return value


def _nonempty_string(value: JsonValue, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ProtocolError(f"{name} must be a nonempty string")
    return value


def _integer(value: JsonValue, name: str, minimum: int | None = None) -> None:
    if type(value) is not int or (minimum is not None and value < minimum):
        raise ProtocolError(f"{name} must be an integer in its permitted range")


def _version(value: JsonValue) -> None:
    if type(value) is not int or value != PROTOCOL_VERSION:
        raise ProtocolError("Unsupported protocol_version")


def validate_request(value: object) -> Request:
    """Validate a complete request tree, returning the caller-owned dictionary."""
    _validate_json(value)
    request = _object(cast(JsonValue, value), "request")
    _fields(
        request,
        {"protocol_version", "tick", "entity_id", "observation", "capabilities", "memory"},
    )
    _version(request["protocol_version"])
    _integer(request["tick"], "tick", 0)
    _integer(request["entity_id"], "entity_id", 1)
    capabilities = [
        _nonempty_string(capability, "capability")
        for capability in _array(request["capabilities"], "capabilities")
    ]
    if len(set(capabilities)) != len(capabilities):
        raise ProtocolError("capabilities must be unique")
    observation = _object(request["observation"], "observation")
    _fields(observation, {"position", "previous_outcomes"})
    if observation["position"] is not None:
        position = _object(observation["position"], "position")
        _fields(position, {"x", "y"})
        _integer(position["x"], "x")
        _integer(position["y"], "y")
    for item in _array(observation["previous_outcomes"], "previous_outcomes"):
        outcome = _object(item, "outcome")
        _fields(outcome, {"index", "action", "status", "reason"})
        _integer(outcome["index"], "index", 0)
        _nonempty_string(outcome["action"], "action")
        status, reason = outcome["status"], outcome["reason"]
        if status == "applied" and reason is None:
            continue
        if status == "rejected" and reason in ("blocked", "unavailable", "invalid_action"):
            continue
        raise ProtocolError("outcome status and reason are inconsistent or unknown")
    return cast(Request, value)


def validate_response(value: object) -> Response:
    """Validate structure; action names and argument semantics belong to rules."""
    _validate_json(value)
    response = _object(cast(JsonValue, value), "response")
    _fields(response, {"protocol_version", "actions", "memory"}, {"diagnostics"})
    _version(response["protocol_version"])
    for item in _array(response["actions"], "actions"):
        action = _object(item, "action")
        _fields(action, {"action", "arguments"})
        _nonempty_string(action["action"], "action")
        _object(action["arguments"], "arguments")
    if "diagnostics" in response:
        for diagnostic in _array(response["diagnostics"], "diagnostics"):
            if not isinstance(diagnostic, str):
                raise ProtocolError("diagnostics must contain strings")
    return cast(Response, value)


def _unique_object(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError("JSON object contains a duplicate key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ProtocolError(f"Invalid JSON number: {value}")


def decode_json(value: bytes | str) -> JsonValue:
    """Read one strict JSON value, rejecting duplicate keys and trailing data."""
    try:
        if isinstance(value, bytes):
            value = value.decode("utf-8")
        if not isinstance(value, str):
            raise ProtocolError("Encoded JSON must be UTF-8 bytes or text")
        result: object = json.loads(
            value, object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
        _validate_json(result)
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, ProtocolError):
            raise
        raise ProtocolError("Malformed JSON") from error
    return cast(JsonValue, result)


def encode_json(value: object) -> str:
    """Encode validated JSON with sorted keys and no insignificant whitespace."""
    _validate_json(value)
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def decode_request(value: bytes | str) -> Request:
    return validate_request(decode_json(value))


def decode_response(value: bytes | str) -> Response:
    return validate_response(decode_json(value))


def encode_request(value: object) -> bytes:
    return (encode_json(validate_request(value)) + "\n").encode("utf-8")


def encode_response(value: object) -> bytes:
    return (encode_json(validate_response(value)) + "\n").encode("utf-8")
