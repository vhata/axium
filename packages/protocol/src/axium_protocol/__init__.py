"""Versioned controller messages, independent of authoritative simulation types.

Messages use JSON-compatible Python values. Validation rejects unknown fields,
nonfinite floats, integers outside JavaScript's exact range and Unicode
surrogates. Root values have depth zero; nested values may reach depth 64.
Transport byte limits belong to the runtime, not this schema.
"""

import json
import math
from typing import Literal, NotRequired, TypedDict, cast

PROTOCOL_VERSION = 5
MAX_SAFE_INTEGER = 2**53 - 1
MAX_JSON_DEPTH = 64
MAX_RADIO_PAYLOAD_BYTES = 1024
MAX_RADIO_PAYLOAD_DEPTH = 8

# These are public wire names, not a registry or component serialization API.
# Only the deliberately identifiable outer hardware is exposed on other entities.
VISIBLE_COMPONENT_KEYS = ("camera", "radio", "structure", "walking", "weapon")
OWN_COMPONENT_KEYS = (
    "battery",
    "camera",
    "cargo",
    "charger",
    "deposit",
    "extractor",
    "fabricator",
    "nonblocking",
    "position",
    "protection",
    "radio",
    "recovery",
    "repair",
    "storage",
    "structure",
    "walking",
    "weapon",
    "wreckage",
)
_HARDWARE_CAPABILITIES = {
    "battery": "resource.charge",
    "camera": "grid.camera",
    "cargo": "resource.deliver",
    "extractor": "resource.extract",
    "fabricator": "resource.manufacture",
    "radio": "radio.transmit",
    "recovery": "combat.recover",
    "repair": "combat.repair",
    "walking": "grid.move",
    "weapon": "combat.attack",
}

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]


class Position(TypedDict):
    x: int
    y: int


class Outcome(TypedDict):
    index: int
    action: str
    status: Literal["applied", "rejected"]
    reason: Literal["blocked", "unavailable", "invalid_action"] | None


class VisibleCell(TypedDict):
    position: Position
    traversable: bool


class ComponentCondition(TypedDict):
    component: str
    integrity: int
    maximum: int
    functional: bool


type ServiceName = Literal["charging", "deposit", "manufacturing", "recovery", "repair", "storage"]


class VisibleEntity(TypedDict):
    entity_id: int
    position: Position
    blocking: NotRequired[Literal[False]]
    services: NotRequired[list[ServiceName]]
    hardware: NotRequired[list[ComponentCondition]]


class CameraView(TypedDict):
    range: int
    cells: list[VisibleCell]
    entities: list[VisibleEntity]


class BatteryState(TypedDict):
    charge: int
    capacity: int


class MaterialState(TypedDict):
    amount: int
    capacity: int


class DepositState(TypedDict):
    amount: int


class ChargerState(TypedDict):
    rate: int


class WeaponState(TypedDict):
    range: int
    damage: int
    energy_cost: int


class RepairContact(TypedDict):
    hardware: list[ComponentCondition]


class NearbyEntity(TypedDict):
    entity_id: int
    position: Position
    deposit: NotRequired[DepositState]
    storage: NotRequired[MaterialState]
    charger: NotRequired[ChargerState]
    recovery: NotRequired[DepositState]
    repair: NotRequired[RepairContact]


class ReceivedMessage(TypedDict):
    sender: int
    sent_tick: int
    payload: JsonValue


class RadioView(TypedDict):
    range: int
    messages: list[ReceivedMessage]


class Observation(TypedDict):
    position: Position | None
    previous_outcomes: list[Outcome]
    camera: NotRequired[CameraView]
    battery: NotRequired[BatteryState]
    cargo: NotRequired[MaterialState]
    storage: NotRequired[MaterialState]
    nearby: NotRequired[list[NearbyEntity]]
    radio: NotRequired[RadioView]
    hardware: NotRequired[list[ComponentCondition]]
    weapon: NotRequired[WeaponState]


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


def _validate_json(value: object, depth: int = 0, *, max_depth: int = MAX_JSON_DEPTH) -> None:
    if depth > max_depth:
        raise ProtocolError(f"JSON nesting exceeds depth {max_depth}")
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
            _validate_json(item, depth + 1, max_depth=max_depth)
    elif type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ProtocolError("JSON object keys must be strings")
            _validate_json(key, depth, max_depth=max_depth)
            _validate_json(item, depth + 1, max_depth=max_depth)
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


def _position(value: JsonValue) -> tuple[int, int]:
    position = _object(value, "position")
    _fields(position, {"x", "y"})
    _integer(position["x"], "x")
    _integer(position["y"], "y")
    return cast(int, position["x"]), cast(int, position["y"])


def _hardware(
    value: JsonValue,
    allowed: tuple[str, ...],
    capabilities: list[str] | None = None,
) -> None:
    previous = ""
    for item in _array(value, "hardware"):
        condition = _object(item, "component condition")
        _fields(condition, {"component", "integrity", "maximum", "functional"})
        key = _nonempty_string(condition["component"], "component")
        if key not in allowed:
            raise ProtocolError("unknown or private component condition")
        if key <= previous:
            raise ProtocolError("hardware conditions must be unique and sorted")
        _integer(condition["integrity"], "integrity", 0)
        _integer(condition["maximum"], "maximum integrity", 1)
        integrity = cast(int, condition["integrity"])
        if integrity > cast(int, condition["maximum"]):
            raise ProtocolError("integrity exceeds maximum")
        functional = condition["functional"]
        if type(functional) is not bool or functional != (integrity > 0):
            raise ProtocolError("functional state must match component integrity")
        capability = _HARDWARE_CAPABILITIES.get(key)
        if capabilities is not None and capability is not None:
            if functional != (capability in capabilities):
                raise ProtocolError("own hardware condition must match operational capability")
        previous = key


def _camera(value: JsonValue, origin: tuple[int, int], actor: int) -> None:
    camera = _object(value, "camera")
    _fields(camera, {"range", "cells", "entities"})
    _integer(camera["range"], "camera range", 1)
    radius = cast(int, camera["range"])
    cells: dict[tuple[int, int], bool] = {}
    previous_cell: tuple[int, int] | None = None
    for item in _array(camera["cells"], "cells"):
        cell = _object(item, "cell")
        _fields(cell, {"position", "traversable"})
        x, y = _position(cell["position"])
        if x < 0 or y < 0 or max(abs(x - origin[0]), abs(y - origin[1])) > radius:
            raise ProtocolError("camera cell is outside its coordinate range")
        if previous_cell is not None and (y, x) <= previous_cell:
            raise ProtocolError("camera cells must be unique and in row-major order")
        if type(cell["traversable"]) is not bool:
            raise ProtocolError("traversable must be a boolean")
        cells[x, y] = cell["traversable"]
        previous_cell = y, x
    if not cells.get(origin, False):
        raise ProtocolError("camera must include its traversable origin")
    previous_id = 0
    for item in _array(camera["entities"], "entities"):
        entity = _object(item, "visible entity")
        _fields(entity, {"entity_id", "position"}, {"blocking", "services", "hardware"})
        _integer(entity["entity_id"], "entity_id", 1)
        entity_id = cast(int, entity["entity_id"])
        position = _position(entity["position"])
        if entity_id <= previous_id or entity_id == actor:
            raise ProtocolError("visible entity IDs must be ordered, unique and exclude self")
        if not cells.get(position, False):
            raise ProtocolError("visible entity must occupy a visible floor cell")
        if "blocking" in entity and entity["blocking"] is not False:
            raise ProtocolError("blocking may only be false; omission means true")
        if "services" in entity:
            services = _array(entity["services"], "services")
            allowed = ("charging", "deposit", "manufacturing", "recovery", "repair", "storage")
            if not services or any(service not in allowed for service in services):
                raise ProtocolError("unknown or empty visible services")
            if services != sorted(set(cast(list[str], services))):
                raise ProtocolError("visible services must be unique and sorted")
        if "hardware" in entity:
            _hardware(entity["hardware"], VISIBLE_COMPONENT_KEYS)
        previous_id = entity_id


def _capacity(value: JsonValue, quantity: str) -> None:
    state = _object(value, "capacity state")
    _fields(state, {quantity, "capacity"})
    _integer(state[quantity], quantity, 0)
    _integer(state["capacity"], "capacity", 1)
    if cast(int, state[quantity]) > cast(int, state["capacity"]):
        raise ProtocolError("quantity exceeds capacity")


def _nearby(value: JsonValue, origin: tuple[int, int], actor: int, capabilities: list[str]) -> None:
    previous_id = 0
    for item in _array(value, "nearby"):
        entity = _object(item, "nearby entity")
        _fields(
            entity,
            {"entity_id", "position"},
            {"deposit", "storage", "charger", "recovery", "repair"},
        )
        _integer(entity["entity_id"], "entity_id", 1)
        entity_id = cast(int, entity["entity_id"])
        if entity_id <= previous_id or entity_id == actor:
            raise ProtocolError("nearby entity IDs must be ordered, unique and exclude self")
        x, y = _position(entity["position"])
        if x < 0 or y < 0 or abs(x - origin[0]) + abs(y - origin[1]) > 1:
            raise ProtocolError("nearby entity must be within interaction distance")
        if entity.keys() == {"entity_id", "position"}:
            raise ProtocolError("nearby entity must expose an accessible interaction")
        for field, capability in (
            ("deposit", "resource.extract"),
            ("storage", "resource.deliver"),
            ("charger", "resource.charge"),
            ("recovery", "combat.recover"),
            ("repair", "combat.repair"),
        ):
            if field in entity and capability not in capabilities:
                raise ProtocolError("nearby resource data requires corresponding hardware")
        if "deposit" in entity:
            deposit = _object(entity["deposit"], "deposit")
            _fields(deposit, {"amount"})
            _integer(deposit["amount"], "deposit amount", 0)
        if "storage" in entity:
            _capacity(entity["storage"], "amount")
        if "charger" in entity:
            charger = _object(entity["charger"], "charger")
            _fields(charger, {"rate"})
            _integer(charger["rate"], "charger rate", 1)
        if "recovery" in entity:
            recovery = _object(entity["recovery"], "recovery")
            _fields(recovery, {"amount"})
            _integer(recovery["amount"], "recoverable matter", 0)
        if "repair" in entity:
            repair = _object(entity["repair"], "repair")
            _fields(repair, {"hardware"})
            _hardware(repair["hardware"], VISIBLE_COMPONENT_KEYS)
        previous_id = entity_id


def _radio(value: JsonValue, actor: int, tick: int) -> None:
    radio = _object(value, "radio")
    _fields(radio, {"range", "messages"})
    _integer(radio["range"], "radio range", 1)
    senders: set[int] = set()
    for item in _array(radio["messages"], "radio messages"):
        message = _object(item, "received message")
        _fields(message, {"sender", "sent_tick", "payload"})
        _integer(message["sender"], "sender", 1)
        _integer(message["sent_tick"], "sent_tick", 0)
        sender = cast(int, message["sender"])
        if sender == actor or sender in senders:
            raise ProtocolError("received messages must have unique senders and exclude self")
        if cast(int, message["sent_tick"]) + 2 != tick:
            raise ProtocolError("received message does not belong to this delivery tick")
        encode_radio_payload(message["payload"])
        senders.add(sender)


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
    _fields(
        observation,
        {"position", "previous_outcomes"},
        {"camera", "battery", "cargo", "storage", "nearby", "radio", "hardware", "weapon"},
    )
    if observation["position"] is not None:
        _position(observation["position"])
    if "hardware" in observation:
        _hardware(observation["hardware"], OWN_COMPONENT_KEYS, capabilities)
    if ("weapon" in observation) != ("combat.attack" in capabilities):
        raise ProtocolError("weapon metadata must match operational attack capability")
    if "weapon" in observation:
        weapon = _object(observation["weapon"], "weapon")
        _fields(weapon, {"range", "damage", "energy_cost"})
        _integer(weapon["range"], "weapon range", 1)
        _integer(weapon["damage"], "weapon damage", 1)
        _integer(weapon["energy_cost"], "weapon energy cost", 1)
    has_camera = "grid.camera" in capabilities and observation["position"] is not None
    if ("camera" in observation) != has_camera:
        raise ProtocolError("camera view requires camera capability and position")
    if has_camera:
        _camera(
            observation["camera"],
            _position(observation["position"]),
            cast(int, request["entity_id"]),
        )
    has_radio = "radio.transmit" in capabilities and observation["position"] is not None
    if ("radio" in observation) != has_radio:
        raise ProtocolError("radio view requires radio capability and position")
    if has_radio:
        _radio(observation["radio"], cast(int, request["entity_id"]), cast(int, request["tick"]))
    for field, capability, quantity in (
        ("battery", "resource.charge", "charge"),
        ("cargo", "resource.deliver", "amount"),
    ):
        if (field in observation) != (capability in capabilities):
            raise ProtocolError("own resource state must match its hardware capability")
        if field in observation:
            _capacity(observation[field], quantity)
    if "storage" in observation:
        _capacity(observation["storage"], "amount")
    if "nearby" in observation:
        if observation["position"] is None:
            raise ProtocolError("nearby interactions require own position")
        _nearby(
            observation["nearby"],
            _position(observation["position"]),
            cast(int, request["entity_id"]),
            capabilities,
        )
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


def encode_radio_payload(value: object) -> str:
    """Encode one bounded gameplay payload; root depth is zero.

    The allowance counts canonical UTF-8 bytes, including JSON punctuation
    and string escaping. General controller transport limits remain separate.
    """
    _validate_json(value, max_depth=MAX_RADIO_PAYLOAD_DEPTH)
    encoded = encode_json(value)
    if len(encoded.encode("utf-8")) > MAX_RADIO_PAYLOAD_BYTES:
        raise ProtocolError(f"radio payload exceeds {MAX_RADIO_PAYLOAD_BYTES} bytes")
    return encoded


def decode_request(value: bytes | str) -> Request:
    return validate_request(decode_json(value))


def decode_response(value: bytes | str) -> Response:
    return validate_response(decode_json(value))


def encode_request(value: object) -> bytes:
    return (encode_json(validate_request(value)) + "\n").encode("utf-8")


def encode_response(value: object) -> bytes:
    return (encode_json(validate_response(value)) + "\n").encode("utf-8")
