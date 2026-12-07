"""Version-one closed durable DTOs; no Python module names or object loading.

Canonical JSON is UTF-8, sorted keys, no whitespace, finite floats, distinct
JSON integer/boolean types, and no Unicode normalization. Array order matters.
Hashes are SHA-256 of b"axium-durable-json-v1\\0" plus these exact bytes.
This is a same-Python encoding contract, not a cross-language number standard.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from random import Random
from typing import Any, cast

from axium_engine import Event, Snapshot, TickEvent, WorldState
from axium_persistence.session import Session
from axium_rules import ActionIntent, ActionOutcome, PreparedTick, Registry, RulesWorld
from axium_rules.actions import ValidatedAction
from axium_rules.combat import (
    Attack,
    Protection,
    Recover,
    Recovery,
    Repair,
    RepairComponent,
    Structure,
    Weapon,
    Wreckage,
)
from axium_rules.illustrative import Add, Counter, Label, Rename
from axium_rules.messages import RadioMessage
from axium_rules.radio import Radio, Transmit
from axium_rules.resources import (
    Battery,
    Cargo,
    Charge,
    Charger,
    Deliver,
    Deposit,
    Extract,
    Extractor,
    Fabricator,
    Manufacture,
    Storage,
)
from axium_rules.spatial import Camera, Move, Nonblocking, Position, Walking
from axium_rules.state import Component, Entity
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software

FORMAT_VERSION = 1

type JSON = None | bool | int | float | str | list[JSON] | dict[str, JSON]


class PersistenceError(ValueError):
    """Unsupported or inconsistent durable state; never an action rejection."""


def _check_json(value: object, depth: int = 0) -> None:
    if depth > 64:
        raise PersistenceError("durable JSON nesting exceeds 64")
    if value is None or type(value) in (bool, int):
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) is str:
        value.encode("utf-8", errors="strict")
        return
    if type(value) is list:
        for item in value:
            _check_json(item, depth + 1)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise PersistenceError("JSON object keys must be strings")
            _check_json(key, depth + 1)
            _check_json(item, depth + 1)
        return
    raise PersistenceError("unsupported durable JSON value")


def canonical(value: JSON) -> str:
    try:
        _check_json(value)
        return json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise PersistenceError("invalid durable JSON") from error


def _pairs(pairs: list[tuple[str, JSON]]) -> dict[str, JSON]:
    result: dict[str, JSON] = {}
    for key, value in pairs:
        if key in result:
            raise PersistenceError("duplicate JSON key")
        result[key] = value
    return result


def parse(text: str) -> JSON:
    try:
        value: JSON = json.loads(text, object_pairs_hook=_pairs)
        if canonical(value) != text:
            raise PersistenceError("durable JSON must use canonical encoding")
        return value
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise PersistenceError("invalid or noncanonical durable JSON") from error


def digest(value: JSON) -> str:
    return hashlib.sha256(b"axium-durable-json-v1\0" + canonical(value).encode("utf-8")).hexdigest()


def obj(value: JSON, keys: str) -> dict[str, JSON]:
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise PersistenceError(f"expected exact fields: {keys}")
    return value


def array(value: JSON) -> list[JSON]:
    if not isinstance(value, list):
        raise PersistenceError("expected array")
    return value


def integer(value: JSON, minimum: int | None = None, maximum: int | None = None) -> int:
    if type(value) is not int:
        raise PersistenceError("expected integer, not boolean or float")
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise PersistenceError("integer outside durable field bounds")
    return value


def string(value: JSON) -> str:
    if type(value) is not str:
        raise PersistenceError("expected string")
    return value


def version(value: JSON) -> None:
    if integer(value) != FORMAT_VERSION:
        raise PersistenceError("unsupported durable format version; migration required")


@dataclass(frozen=True)
class Payload:
    constructor: type[Any]
    fields: tuple[tuple[str, type[int] | type[str]], ...] = ()


# Closed types and fields, independent of dataclass reflection or import names.
PAYLOADS = {
    "position": Payload(Position, (("x", int), ("y", int))),
    "walking": Payload(Walking),
    "nonblocking": Payload(Nonblocking),
    "camera": Payload(Camera, (("range", int),)),
    "battery": Payload(Battery, (("charge", int), ("capacity", int))),
    "cargo": Payload(Cargo, (("amount", int), ("capacity", int))),
    "extractor": Payload(Extractor),
    "deposit": Payload(Deposit, (("amount", int),)),
    "storage": Payload(Storage, (("amount", int), ("capacity", int))),
    "charger": Payload(Charger, (("rate", int),)),
    "fabricator": Payload(Fabricator),
    "radio": Payload(Radio, (("range", int),)),
    "structure": Payload(Structure),
    "weapon": Payload(Weapon, (("range", int), ("damage", int), ("energy_cost", int))),
    "protection": Payload(Protection),
    "recovery": Payload(Recovery),
    "repair": Payload(Repair),
    "wreckage": Payload(Wreckage, (("amount", int),)),
    "label": Payload(Label, (("text", str),)),
    "counter": Payload(Counter, (("value", int),)),
}
ARGUMENTS = {
    "move": Payload(Move, (("dx", int), ("dy", int))),
    "extract": Payload(Extract, (("target", int),)),
    "deliver": Payload(Deliver, (("target", int), ("amount", int))),
    "charge": Payload(Charge, (("target", int),)),
    "manufacture": Payload(Manufacture, (("dx", int), ("dy", int))),
    "transmit": Payload(Transmit, (("recipient", int), ("payload_json", str))),
    "attack": Payload(Attack, (("target", int), ("component", str))),
    "recover": Payload(Recover, (("target", int), ("amount", int))),
    "repair": Payload(RepairComponent, (("target", int), ("component", str))),
    "add_counter": Payload(Add, (("amount", int),)),
    "rename": Payload(Rename, (("text", str),)),
}


def _encode_payload(spec: Payload, value: object) -> JSON:
    if type(value) is not spec.constructor:
        raise PersistenceError("unsupported payload type")
    result: dict[str, JSON] = {}
    for name, field_type in spec.fields:
        item = getattr(value, name)
        if type(item) is not field_type:
            raise PersistenceError("invalid payload field type")
        result[name] = item
    return result


def _decode_payload(spec: Payload, value: JSON) -> object:
    data = obj(value, " ".join(name for name, _ in spec.fields))
    arguments = {
        name: integer(data[name]) if field_type is int else string(data[name])
        for name, field_type in spec.fields
    }
    try:
        return spec.constructor(**arguments)
    except (ValueError, TypeError) as error:
        raise PersistenceError("invalid payload fields") from error


def encode_world(world: RulesWorld) -> JSON:
    entities: list[JSON] = []
    for entity in world.entities:
        components: list[JSON] = []
        for component in entity.components:
            if component.key not in PAYLOADS:
                raise PersistenceError("unsupported component key")
            components.append(
                {
                    "key": component.key,
                    "payload": _encode_payload(PAYLOADS[component.key], component.value),
                    "integrity": component.integrity,
                    "maximum": component.max_integrity,
                }
            )
        entities.append({"id": entity.id, "components": components})
    terrain: JSON = None
    if world.terrain is not None:
        terrain = {
            "kind": "square-grid-v1",
            "size": world.terrain.size,
            "traversable": list(world.terrain.traversable),
        }
    return {
        "version": FORMAT_VERSION,
        "entities": entities,
        "next_entity_id": world.next_entity_id,
        "terrain": terrain,
        "pending": [_encode_message(message) for message in world.pending_messages],
        "received": [_encode_message(message) for message in world.received_messages],
    }


def _encode_message(message: RadioMessage) -> JSON:
    return {
        "sender": message.sender,
        "recipient": message.recipient,
        "sent_tick": message.sent_tick,
        "delivery_tick": message.delivery_tick,
        "payload_json": message.payload_json,
    }


def _decode_message(value: JSON) -> RadioMessage:
    data = obj(value, "sender recipient sent_tick delivery_tick payload_json")
    return RadioMessage(
        integer(data["sender"], 1),
        integer(data["recipient"], 1),
        integer(data["sent_tick"], 0),
        integer(data["delivery_tick"], 0),
        string(data["payload_json"]),
    )


def decode_world(value: JSON, registry: Registry) -> RulesWorld:
    data = obj(value, "version entities next_entity_id terrain pending received")
    version(data["version"])
    entities = []
    try:
        for item in array(data["entities"]):
            entity = obj(item, "id components")
            components = []
            for raw in array(entity["components"]):
                component = obj(raw, "key payload integrity maximum")
                key = string(component["key"])
                if key not in PAYLOADS:
                    raise PersistenceError("unsupported component key")
                components.append(
                    Component(
                        key,
                        _decode_payload(PAYLOADS[key], component["payload"]),
                        integer(component["integrity"], 0),
                        integer(component["maximum"], 1),
                    )
                )
            entities.append(Entity(integer(entity["id"], 1), tuple(components)))
        terrain = None
        if data["terrain"] is not None:
            raw_terrain = obj(data["terrain"], "kind size traversable")
            if raw_terrain["kind"] != "square-grid-v1":
                raise PersistenceError("unsupported terrain kind")
            cells = array(raw_terrain["traversable"])
            if any(type(cell) is not bool for cell in cells):
                raise PersistenceError("terrain cells must be booleans")
            terrain = GridTerrain(integer(raw_terrain["size"], 1), tuple(cast(list[bool], cells)))
        world = RulesWorld(
            tuple(entities),
            integer(data["next_entity_id"], 1),
            terrain,
            tuple(_decode_message(item) for item in array(data["pending"])),
            tuple(_decode_message(item) for item in array(data["received"])),
        )
        registry.check_world(world)
        return world
    except (ValueError, TypeError) as error:
        raise PersistenceError("invalid durable world") from error


def encode_snapshot(snapshot: Snapshot[RulesWorld]) -> JSON:
    rng_version, words, gaussian = snapshot.random_state
    if not isinstance(words, tuple):
        raise PersistenceError("invalid RNG state")
    return {
        "version": FORMAT_VERSION,
        "tick": snapshot.world.tick,
        "world": encode_world(snapshot.world.data),
        "seed": snapshot.seed,
        "ruleset_version": snapshot.ruleset_version,
        "rng": {
            "algorithm": "python-mt19937",
            "version": cast(int, rng_version),
            "words": list(cast(tuple[int, ...], words)),
            "gaussian": cast(float | None, gaussian),
        },
    }


def decode_snapshot(value: JSON, registry: Registry) -> Snapshot[RulesWorld]:
    data = obj(value, "version tick world seed ruleset_version rng")
    version(data["version"])
    if data["ruleset_version"] != registry.version:
        raise PersistenceError("unsupported ruleset version")
    tick = integer(data["tick"], 0)
    rng = obj(data["rng"], "algorithm version words gaussian")
    if rng["algorithm"] != "python-mt19937" or integer(rng["version"]) != 3:
        raise PersistenceError("unsupported RNG version")
    words = array(rng["words"])
    if len(words) != 625:
        raise PersistenceError("invalid MT19937 state length")
    state = (
        3,
        tuple(integer(word, 0, 2**32 - 1) for word in words[:-1]) + (integer(words[-1], 0, 624),),
        rng["gaussian"],
    )
    if rng["gaussian"] is not None and (
        type(rng["gaussian"]) is not float or not math.isfinite(rng["gaussian"])
    ):
        raise PersistenceError("invalid Gaussian continuation")
    Random().setstate(state)
    world = decode_world(data["world"], registry)
    if any(message.delivery_tick != tick + 1 for message in world.pending_messages) or any(
        message.delivery_tick != tick for message in world.received_messages
    ):
        raise PersistenceError("message cohorts do not match checkpoint tick")
    return Snapshot(WorldState(tick, world), integer(data["seed"]), registry.version, state)


def hash_snapshot(snapshot: Snapshot[RulesWorld]) -> str:
    return digest(encode_snapshot(snapshot))


def encode_events(events: tuple[TickEvent, ...]) -> JSON:
    return [
        {
            "tick": item.tick,
            "index": item.index,
            "kind": item.event.kind,
            "fields": [[key, value] for key, value in item.event.fields],
        }
        for item in events
    ]


def decode_events(value: JSON, tick: int) -> tuple[TickEvent, ...]:
    events = []
    for index, raw in enumerate(array(value)):
        data = obj(raw, "tick index kind fields")
        if integer(data["tick"], 0) != tick or integer(data["index"], 0) != index:
            raise PersistenceError("events are not in contiguous tick order")
        fields = []
        for raw_field in array(data["fields"]):
            field = array(raw_field)
            if len(field) != 2 or isinstance(field[1], dict | list):
                raise PersistenceError("invalid scalar event field")
            fields.append((string(field[0]), field[1]))
        kind = string(data["kind"])
        if not kind:
            raise PersistenceError("event kind must not be empty")
        events.append(TickEvent(tick, index, Event(kind, tuple(fields))))
    if tick == 0 and events:
        raise PersistenceError("genesis cannot have previous outcomes")
    return tuple(events)


def encode_software(software: Software) -> JSON:
    return {
        "identity": software.identity,
        "version": software.version,
        "command": list(software.command),
    }


def decode_software(value: JSON) -> Software:
    data = obj(value, "identity version command")
    try:
        return Software(
            string(data["identity"]),
            string(data["version"]),
            tuple(string(argument) for argument in array(data["command"])),
        )
    except ValueError as error:
        raise PersistenceError("invalid software identity") from error


def encode_deployments(deployments: tuple[Deployment, ...]) -> JSON:
    return [
        {
            "entity_id": deployment.entity_id,
            "software": encode_software(deployment.software),
            "memory_json": deployment.memory_json,
        }
        for deployment in deployments
    ]


def decode_deployments(value: JSON) -> tuple[Deployment, ...]:
    deployments = []
    for raw in array(value):
        data = obj(raw, "entity_id software memory_json")
        memory = string(data["memory_json"])
        try:
            deployment = Deployment(
                integer(data["entity_id"], 1), decode_software(data["software"]), memory
            )
        except ValueError as error:
            raise PersistenceError("invalid controller memory") from error
        if deployment.memory_json != memory:
            raise PersistenceError("controller memory must be canonical protocol JSON")
        deployments.append(deployment)
    ids = tuple(deployment.entity_id for deployment in deployments)
    if ids != tuple(sorted(set(ids))):
        raise PersistenceError("deployments must be unique and sorted")
    return tuple(deployments)


def encode_session(session: Session) -> JSON:
    return {
        "version": FORMAT_VERSION,
        "snapshot": encode_snapshot(session.snapshot),
        "deployments": encode_deployments(session.deployments),
        "previous_events": encode_events(session.previous_events),
    }


def validate_session(session: Session, registry: Registry) -> None:
    # Decode the closed representation to enforce every persisted invariant.
    decoded = decode_session(encode_session(session), registry)
    if decoded != session:
        raise PersistenceError("session has no lossless durable representation")


def decode_session(value: JSON, registry: Registry) -> Session:
    data = obj(value, "version snapshot deployments previous_events")
    version(data["version"])
    snapshot = decode_snapshot(data["snapshot"], registry)
    deployments = decode_deployments(data["deployments"])
    for deployment in deployments:
        entity = snapshot.world.data.get_entity(deployment.entity_id)
        if entity is None or any(component.key == "wreckage" for component in entity.components):
            raise PersistenceError("deployment references missing or retired entity")
    return Session(
        snapshot, deployments, decode_events(data["previous_events"], snapshot.world.tick)
    )


def hash_session(session: Session) -> str:
    return digest(encode_session(session))


def encode_inputs(batch: PreparedTick, start: Snapshot[RulesWorld]) -> JSON:
    if batch.start != start.world or batch.ruleset_version != start.ruleset_version:
        raise PersistenceError("accepted inputs do not match starting state")
    entries: list[JSON] = []
    for entry in batch.entries:
        if isinstance(entry, ActionOutcome):
            if entry.status != "rejected" or not entry.reason:
                raise PersistenceError("prepared outcomes must be sanitized rejections")
            entries.append(
                {
                    "kind": "rejected",
                    "index": entry.index,
                    "actor": entry.actor,
                    "action": entry.action,
                    "reason": entry.reason,
                }
            )
        else:
            intent = entry.intent
            if intent.action == "remove_counter" and intent.arguments is None:
                arguments: JSON = None
            elif intent.action in ARGUMENTS:
                arguments = _encode_payload(ARGUMENTS[intent.action], intent.arguments)
            else:
                raise PersistenceError("unsupported durable action")
            entries.append(
                {
                    "kind": "accepted",
                    "index": entry.index,
                    "actor": intent.actor,
                    "action": intent.action,
                    "arguments": arguments,
                }
            )
    return {
        "version": FORMAT_VERSION,
        "start_tick": start.world.tick,
        "start_hash": hash_snapshot(start),
        "ruleset_version": start.ruleset_version,
        "entries": entries,
    }


def decode_inputs(value: JSON, start: Snapshot[RulesWorld], registry: Registry) -> PreparedTick:
    data = obj(value, "version start_tick start_hash ruleset_version entries")
    version(data["version"])
    if (
        integer(data["start_tick"], 0) != start.world.tick
        or data["start_hash"] != hash_snapshot(start)
        or data["ruleset_version"] != registry.version
    ):
        raise PersistenceError("journal inputs do not match verified starting state")
    entries: list[ValidatedAction | ActionOutcome] = []
    for index, item in enumerate(array(data["entries"])):
        if not isinstance(item, dict):
            raise PersistenceError("invalid action entry")
        if item.get("kind") == "accepted":
            entry = obj(item, "kind index actor action arguments")
            action = string(entry["action"])
            if action == "remove_counter" and entry["arguments"] is None:
                arguments = None
            elif action in ARGUMENTS:
                arguments = _decode_payload(ARGUMENTS[action], entry["arguments"])
            else:
                raise PersistenceError("unknown accepted action")
            if action not in {definition.key for definition in registry.actions}:
                raise PersistenceError("accepted action outside ruleset")
            entries.append(
                ValidatedAction(index, ActionIntent(integer(entry["actor"], 1), action, arguments))
            )
        elif item.get("kind") == "rejected":
            entry = obj(item, "kind index actor action reason")
            actor = None if entry["actor"] is None else integer(entry["actor"], 1)
            action_name = None if entry["action"] is None else string(entry["action"])
            reason = string(entry["reason"])
            if not reason:
                raise PersistenceError("rejection reason must not be empty")
            entries.append(ActionOutcome(index, actor, action_name, "rejected", reason))
        else:
            raise PersistenceError("unknown accepted input entry kind")
        if integer(entry["index"], 0) != index:
            raise PersistenceError("accepted input indices must be contiguous")
    return PreparedTick(start.world, registry.version, tuple(entries))
