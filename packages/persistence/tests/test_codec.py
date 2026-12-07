"""Closed schemas, canonical hashes and nontrivial RNG/session round trips."""

import hashlib
from dataclasses import replace
from random import Random
from typing import cast

import pytest

from axium_engine import Event, Snapshot, TickEvent, WorldState
from axium_persistence import PersistenceError, Session
from axium_persistence.codec import (
    JSON,
    canonical,
    decode_inputs,
    decode_session,
    decode_snapshot,
    decode_world,
    digest,
    encode_inputs,
    encode_session,
    encode_snapshot,
    encode_world,
    hash_session,
    hash_snapshot,
    parse,
)
from axium_rules import ActionIntent, ActionOutcome, PreparedTick, RulesWorld
from axium_rules.actions import ValidatedAction
from axium_rules.combat import (
    PROTECTION,
    RECOVERY,
    REPAIR,
    STRUCTURE,
    WEAPON,
    WRECKAGE,
    Attack,
    Protection,
    Recover,
    Recovery,
    Repair,
    RepairComponent,
    Structure,
    Weapon,
    Wreckage,
    make_registry,
)
from axium_rules.illustrative import COUNTER, LABEL, Add, Counter, Label, Rename
from axium_rules.illustrative import make_registry as illustrative_registry
from axium_rules.messages import RadioMessage
from axium_rules.radio import RADIO, Radio, Transmit
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    EXTRACTOR,
    FABRICATOR,
    STORAGE,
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
from axium_rules.spatial import (
    CAMERA,
    NONBLOCKING,
    POSITION,
    WALKING,
    Camera,
    Move,
    Nonblocking,
    Position,
    Walking,
)
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software


def snapshot() -> Snapshot[RulesWorld]:
    world = RulesWorld(terrain=GridTerrain(4, (True,) * 16))
    world, _ = world.create_entity(
        (
            POSITION.make(Position(0, 0)),
            NONBLOCKING.make(Nonblocking()),
            STORAGE.make(Storage(8, 30)),
            CHARGER.make(Charger(6)),
            FABRICATOR.make(Fabricator()),
            REPAIR.make(Repair()),
            PROTECTION.make(Protection()),
            RADIO.make(Radio(4)),
        )
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(1, 0)),
            WALKING.make(Walking()),
            CAMERA.make(Camera(2), integrity=0),
            BATTERY.make(Battery(12, 24)),
            CARGO.make(Cargo(2, 4)),
            EXTRACTOR.make(Extractor()),
            RADIO.make(Radio(4), integrity=2, max_integrity=3),
            STRUCTURE.make(Structure(), integrity=2, max_integrity=4),
            WEAPON.make(Weapon(2)),
            RECOVERY.make(Recovery()),
        )
    )
    world, _ = world.create_entity(
        (POSITION.make(Position(2, 0)), NONBLOCKING.make(Nonblocking()), DEPOSIT.make(Deposit(7)))
    )
    world, _ = world.create_entity(
        (POSITION.make(Position(3, 0)), NONBLOCKING.make(Nonblocking()), WRECKAGE.make(Wreckage(3)))
    )
    world = replace(
        world,
        next_entity_id=19,
        pending_messages=(RadioMessage(1, 2, 4, 6, '{"a":2}'),),
        received_messages=(RadioMessage(2, 1, 3, 5, "[true,null]"),),
    )
    rng = Random(-(2**90))
    rng.random()
    rng.randrange(10000)
    rng.gauss(0, 1)  # Preserve the nonempty Gaussian cache as well as MT words.
    return Snapshot(WorldState(5, world), -(2**90), "combat-v1", rng.getstate())


def set_path(data: JSON, path: tuple[str | int, ...], replacement: JSON) -> None:
    current = data
    for key in path[:-1]:
        if isinstance(key, str):
            assert isinstance(current, dict)
            current = current[key]
        else:
            assert isinstance(current, list)
            current = current[key]
    last = path[-1]
    if isinstance(last, str):
        assert isinstance(current, dict)
        current[last] = replacement
    else:
        assert isinstance(current, list)
        current[last] = replacement


def test_all_gameplay_payloads_terrain_condition_transport_allocator_and_rng() -> None:
    original = snapshot()
    restored = decode_snapshot(parse(canonical(encode_snapshot(original))), make_registry())
    assert restored == original
    assert restored.world.data.next_entity_id == 19
    expected_rng, continued_rng = Random(), Random()
    expected_rng.setstate(original.random_state)
    continued_rng.setstate(restored.random_state)
    assert [continued_rng.gauss(0, 1), continued_rng.random(), continued_rng.getrandbits(100)] == [
        expected_rng.gauss(0, 1),
        expected_rng.random(),
        expected_rng.getrandbits(100),
    ]
    assert hash_snapshot(restored) == hash_snapshot(original)


def test_illustrative_payloads_and_none_argument_remain_explicit() -> None:
    world, entity = RulesWorld().create_entity(
        (LABEL.make(Label("café")), COUNTER.make(Counter(2**80)))
    )
    registry = illustrative_registry()
    assert decode_world(encode_world(world), registry) == world
    start = Snapshot(WorldState(0, world), 8, registry.version, Random(8).getstate())
    batch = registry.prepare(start.world, (ActionIntent(entity, "remove_counter"),))
    assert decode_inputs(encode_inputs(batch, start), start, registry) == batch


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("version",), 2),
        (("version",), True),
        (("tick",), True),
        (("tick",), -1),
        (("seed",), 2.5),
        (("ruleset_version",), "combat-v2"),
        (("rng", "version"), 2),
        (("rng", "version"), True),
        (("rng", "words"), [1]),
        (("rng", "words", 0), -1),
        (("rng", "words", 0), 2**32),
        (("rng", "words", 624), 625),
        (("rng", "gaussian"), 1),
        (("world", "version"), 9),
        (("world", "next_entity_id"), 4),
        (("world", "entities", 0, "id"), True),
        (("world", "entities", 0, "components", 0, "key"), "arbitrary.module.Class"),
        (("world", "entities", 0, "components", 0, "integrity"), -1),
        (("world", "entities", 0, "components", 0, "maximum"), 0),
        (("world", "entities", 0, "components", 0, "payload", "rate"), True),
        (("world", "terrain", "kind"), "hex"),
        (("world", "terrain", "traversable", 0), 1),
        (("world", "pending", 0, "sent_tick"), 3),
        (("world", "pending", 0, "payload_json"), '{"a": 2}'),
        (("world", "pending", 0, "recipient"), 1),
    ],
)
def test_malformed_snapshot_fields_are_rejected(path: tuple[str | int, ...], value: JSON) -> None:
    data = encode_snapshot(snapshot())
    set_path(data, path, value)
    with pytest.raises((PersistenceError, ValueError)):
        decode_snapshot(data, make_registry())


@pytest.mark.parametrize(
    "text",
    ['{"x":1,"x":2}', '{"a":NaN}', '{"a":Infinity}', '{"a": 1}', "[1]true", '"\\ud800"', "{", " "],
)
def test_ambiguous_invalid_or_noncanonical_json_is_rejected(text: str) -> None:
    with pytest.raises(PersistenceError):
        parse(text)


def test_canonical_encoding_and_domain_hash_contract() -> None:
    data: JSON = {"z": [True, 1, -0.0, None], "a": "é"}
    expected = '{"a":"é","z":[true,1,-0.0,null]}'
    assert canonical(data) == expected
    assert (
        digest(data)
        == hashlib.sha256(b"axium-durable-json-v1\0" + expected.encode("utf-8")).hexdigest()
    )
    assert digest([True]) != digest([1])
    assert digest([0.0]) != digest([-0.0])
    assert digest([1, 2]) != digest([2, 1])
    assert digest({"b": 2, "a": 1}) == digest({"a": 1, "b": 2})
    assert digest("é") != digest("e\u0301")


def test_unknown_fields_entity_order_and_component_order_rejected() -> None:
    data = cast(dict[str, JSON], encode_snapshot(snapshot()))
    data["extra"] = None
    with pytest.raises(PersistenceError):
        decode_snapshot(data, make_registry())
    world_data = cast(dict[str, JSON], encode_world(snapshot().world.data))
    entities = cast(list[JSON], world_data["entities"])
    entities.reverse()
    with pytest.raises(PersistenceError):
        decode_world(world_data, make_registry())
    world_data = cast(dict[str, JSON], encode_world(snapshot().world.data))
    entity_records = cast(list[dict[str, JSON]], world_data["entities"])
    cast(list[JSON], entity_records[0]["components"]).reverse()
    with pytest.raises(PersistenceError):
        decode_world(world_data, make_registry())


def test_prior_events_round_trip_and_validate_tick_and_index() -> None:
    previous = (
        TickEvent(
            5,
            0,
            Event(
                "probe", (("float", 0.125), ("integer", 2**80), ("boolean", False), ("none", None))
            ),
        ),
    )
    session = Session(snapshot(), (), previous)
    assert decode_session(encode_session(session), make_registry()) == session
    assert hash_session(session) != hash_session(replace(session, previous_events=()))
    data = encode_session(session)
    set_path(data, ("previous_events", 0, "tick"), 4)
    with pytest.raises(PersistenceError):
        decode_session(data, make_registry())
    data = encode_session(session)
    set_path(data, ("previous_events", 0, "index"), 1)
    with pytest.raises(PersistenceError):
        decode_session(data, make_registry())


def test_compact_inputs_bind_starting_hash_and_preserve_rejections() -> None:
    start = snapshot()
    registry = make_registry()
    batch = registry.prepare(start.world, (ActionIntent(2, "missing", {"not": "serializable"}),))
    encoded = encode_inputs(batch, start)
    assert "world" not in canonical(encoded)
    assert "not" not in canonical(encoded)
    assert decode_inputs(encoded, start, registry) == batch
    wrong = replace(start, seed=12)
    with pytest.raises(PersistenceError):
        decode_inputs(encoded, wrong, registry)
    data = encode_inputs(batch, start)
    set_path(data, ("entries", 0, "index"), 1)
    with pytest.raises(PersistenceError):
        decode_inputs(data, start, registry)


def test_encoder_rejects_non_rejection_outcome() -> None:
    start = snapshot()
    batch = PreparedTick(start.world, "combat-v1", (ActionOutcome(0, 2, "move", "applied"),))
    with pytest.raises(PersistenceError):
        encode_inputs(batch, start)


@pytest.mark.parametrize(
    ("action", "arguments"),
    [
        ("move", Move(0, 1)),
        ("extract", Extract(4)),
        ("deliver", Deliver(1, 2)),
        ("charge", Charge(1)),
        ("manufacture", Manufacture(1, 0)),
        ("transmit", Transmit(1, '{"hello":true}')),
        ("attack", Attack(1, "radio")),
        ("recover", Recover(4, 1)),
        ("repair", RepairComponent(2, "camera")),
    ],
)
def test_each_accepted_gameplay_argument_has_a_closed_round_trip(
    action: str, arguments: object
) -> None:
    start = snapshot()
    batch = PreparedTick(
        start.world,
        start.ruleset_version,
        (ValidatedAction(0, ActionIntent(2, action, arguments)),),
    )
    assert decode_inputs(encode_inputs(batch, start), start, make_registry()) == batch


@pytest.mark.parametrize(
    ("action", "arguments"), [("add_counter", Add(2)), ("rename", Rename("new label"))]
)
def test_illustrative_arguments_have_explicit_round_trips(action: str, arguments: object) -> None:
    registry = illustrative_registry()
    world, entity = RulesWorld().create_entity((LABEL.make(Label("old")), COUNTER.make(Counter())))
    start = Snapshot(WorldState(0, world), 0, registry.version, Random(0).getstate())
    batch = registry.prepare(start.world, (ActionIntent(entity, action, arguments),))
    assert decode_inputs(encode_inputs(batch, start), start, registry) == batch


@pytest.mark.parametrize("entity_id", [4, 99])
def test_checkpoint_cannot_revive_a_retired_or_missing_deployment(entity_id: int) -> None:
    deployment = Deployment(entity_id, Software("test", "1", ("unused",)))
    session = Session(snapshot(), (deployment,))
    with pytest.raises(PersistenceError, match="missing or retired"):
        decode_session(encode_session(session), make_registry())
