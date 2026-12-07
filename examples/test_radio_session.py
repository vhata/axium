"""Real independent subprocesses and transactional radio/session continuation."""

import sys
from dataclasses import replace
from typing import cast

import pytest

from axium_engine import Simulation, TickEvent, WorldState
from axium_protocol import JsonValue, Observation, decode_json, encode_json
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.controller import observe as real_observe
from axium_rules.radio import RADIO, Radio, make_registry
from axium_rules.spatial import POSITION, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Invocation, Software
from examples import controller_grid
from examples.controller_grid import Session, advance, replay

PROBE = Software(
    "radio-probe",
    "1",
    (
        sys.executable,
        "-I",
        "-S",
        "-c",
        """
import json, sys
request = json.load(sys.stdin)
memory = request['memory']
memory['runs'] += 1
memory['received'].extend(request['observation']['radio']['messages'])
memory['last_tick'] = request['tick']
actions = []
if request['tick'] == 0 and memory['peer'] is not None:
    actions.append({'action': 'transmit', 'arguments': {
        'recipient': memory['peer'], 'payload': {'label': memory['label']}}})
json.dump({'protocol_version': 4, 'actions': actions, 'memory': memory}, sys.stdout)
""",
    ),
)


def session() -> tuple[Session, Registry]:
    registry = make_registry()
    world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
    for x in range(3):
        world, _ = world.create_entity((POSITION.make(Position(x, 0)), RADIO.make(Radio(3))))
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=91, ruleset_version=registry.version, transition=registry.transition
    )
    deployments = tuple(
        Deployment(
            actor,
            PROBE,
            encode_json(
                {"label": label, "peer": peer, "runs": runs, "received": [], "last_tick": None}
            ),
        )
        for actor, label, peer, runs in (
            (1, "base", 2, 0),
            (2, "scout", 1, 10),
            (3, "other", None, 20),
        )
    )
    return Session(simulation.snapshot(), deployments), registry


def memory(deployment: Deployment) -> dict[str, JsonValue]:
    value = decode_json(deployment.memory_json)
    assert isinstance(value, dict)
    return value


def test_independent_memories_and_recipient_only_delivery_in_real_processes() -> None:
    start, registry = session()
    current = start
    for tick in range(1, 5):
        current = advance(current, registry).session
        memories = [memory(deployment) for deployment in current.deployments]
        assert [item["runs"] for item in memories] == [tick, tick + 10, tick + 20]
        assert [item["last_tick"] for item in memories] == [tick - 1] * 3
        if tick <= 2:
            assert [item["received"] for item in memories] == [[], [], []]
        else:
            assert memories[0]["received"] == [
                {"sender": 2, "sent_tick": 0, "payload": {"label": "scout"}}
            ]
            assert memories[1]["received"] == [
                {"sender": 1, "sent_tick": 0, "payload": {"label": "base"}}
            ]
            assert memories[2]["received"] == []
    assert [memory(deployment)["runs"] for deployment in start.deployments] == [0, 10, 20]
    assert not current.snapshot.world.data.pending_messages
    assert not current.snapshot.world.data.received_messages


@pytest.mark.parametrize("checkpoint_tick", [1, 2])
def test_session_continuation_and_accepted_input_replay_include_both_message_cohorts(
    monkeypatch: pytest.MonkeyPatch, checkpoint_tick: int
) -> None:
    initial, registry = session()
    current = initial
    turns = []
    for _ in range(4):
        turn = advance(current, registry)
        turns.append(turn)
        current = turn.session
    checkpoint = turns[checkpoint_tick - 1].session
    state = checkpoint.snapshot.world.data
    assert bool(state.pending_messages) == (checkpoint_tick == 1)
    assert bool(state.received_messages) == (checkpoint_tick == 2)
    assert advance(checkpoint, registry) == turns[checkpoint_tick]

    def forbidden(*args: object, **kwargs: object) -> Invocation:
        raise AssertionError("authoritative replay must not invoke controllers")

    monkeypatch.setattr(controller_grid, "execute", forbidden)
    assert (
        replay(
            checkpoint.snapshot,
            registry,
            tuple((turn.inputs, turn.result) for turn in turns[checkpoint_tick:]),
        )
        == current.snapshot
    )


def test_failed_next_projection_rolls_back_delivery_memories_and_outcomes_then_retries_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial, registry = session()
    checkpoint = advance(initial, registry).session
    expected = advance(checkpoint, registry)
    assert checkpoint.snapshot.world.data.pending_messages
    assert expected.session.snapshot.world.data.received_messages

    def fail_after_delivery(
        world: WorldState[RulesWorld], entity: int, events: tuple[TickEvent, ...] = ()
    ) -> Observation:
        view = real_observe(world, entity, events)
        if world.tick == 2:
            assert view["radio"]["messages"]
            raise RuntimeError("failed radio projection")
        return view

    with monkeypatch.context() as patch:
        patch.setattr(controller_grid, "observe", fail_after_delivery)
        with pytest.raises(RuntimeError, match="failed radio projection"):
            advance(checkpoint, registry)
    assert checkpoint.snapshot.world.tick == 1
    assert checkpoint.snapshot.world.data.pending_messages
    assert not checkpoint.snapshot.world.data.received_messages
    assert [memory(deployment)["runs"] for deployment in checkpoint.deployments] == [1, 11, 21]
    retried = advance(checkpoint, registry)
    assert retried == expected
    committed = advance(retried.session, registry).session
    assert len(cast(list[JsonValue], memory(committed.deployments[0])["received"])) == 1


def test_invocation_failure_keeps_private_memory_but_does_not_retain_an_inbox_forever() -> None:
    initial, registry = session()
    checkpoint = advance(advance(initial, registry).session, registry).session
    assert checkpoint.snapshot.world.data.received_messages
    original = checkpoint.deployments[0]
    crash = Software("crash", "1", (sys.executable, "-I", "-c", "raise SystemExit(3)"))
    failed = replace(original, software=crash)
    checkpoint = replace(checkpoint, deployments=(failed, *checkpoint.deployments[1:]))
    turn = advance(checkpoint, registry)
    assert turn.session.snapshot.world.tick == 3
    assert turn.session.deployments[0] is failed
    assert turn.session.deployments[0].memory_json == original.memory_json
    assert memory(turn.session.deployments[1])["received"]
    assert not turn.session.snapshot.world.data.received_messages
    restored = replace(turn.session, deployments=(original, *turn.session.deployments[1:]))
    assert memory(advance(restored, registry).session.deployments[0])["received"] == []


def test_old_protocol_instance_fails_without_interrupting_others_or_granting_messages() -> None:
    start, registry = session()
    old = Software(
        "old-controller",
        "3",
        (
            sys.executable,
            "-I",
            "-c",
            'print(\'{"protocol_version":3,"actions":[],"memory":"replace"}\')',
        ),
    )
    failed = replace(start.deployments[0], software=old)
    start = replace(start, deployments=(failed, *start.deployments[1:]))
    turn = advance(start, registry)
    assert turn.session.snapshot.world.tick == 1
    assert turn.session.deployments[0] is failed
    assert [message.sender for message in turn.session.snapshot.world.data.pending_messages] == [2]
    assert memory(turn.session.deployments[1])["runs"] == 11
    assert [(actor, diagnostic.code) for actor, diagnostic in turn.diagnostics] == [
        (1, "malformed_output")
    ]
