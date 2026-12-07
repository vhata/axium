"""Real subprocess lifecycle and atomic publication through structural loss."""

import sys
from dataclasses import replace
from typing import cast

import pytest

from axium_engine import Simulation, TickEvent, WorldState
from axium_protocol import JsonValue, Observation, decode_json, encode_json
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.combat import STRUCTURE, WEAPON, WRECKAGE, Structure, Weapon, make_registry
from axium_rules.controller import observe as real_observe
from axium_rules.radio import RADIO, Radio
from axium_rules.resources import BATTERY, CARGO, Battery, Cargo
from axium_rules.spatial import CAMERA, POSITION, WALKING, Camera, Position, Walking
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Invocation, Software
from examples import controller_grid
from examples.controller_grid import Session, advance, replay

PROBE = Software(
    "combat-session-probe",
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
memory['calls'] += 1
memory['last_view'] = request['observation']
memory['last_capabilities'] = request['capabilities']
memory['received'].extend(request['observation'].get('radio', {}).get('messages', []))
actions = memory['initial_actions'] if request['tick'] == 0 else []
json.dump({'protocol_version': 5, 'actions': actions, 'memory': memory}, sys.stdout)
""",
    ),
)


def session(
    *, mutual: bool = True, target_component: str = "structure"
) -> tuple[Session, Registry]:
    registry = make_registry()
    world = RulesWorld(terrain=GridTerrain(5, (True,) * 25))
    for x in (1, 2):
        world, _ = world.create_entity(
            (
                POSITION.make(Position(x, 1)),
                WALKING.make(Walking()),
                CAMERA.make(Camera(3)),
                RADIO.make(Radio(3)),
                BATTERY.make(Battery(20, 20)),
                CARGO.make(Cargo(x, 5)),
                WEAPON.make(Weapon(2)),
                STRUCTURE.make(Structure()),
            )
        )
    world, _ = world.create_entity((POSITION.make(Position(0, 1)), RADIO.make(Radio(3))))
    sim: Simulation[RulesWorld, PreparedTick] = Simulation(
        world,
        seed=21,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    instructions: list[list[dict[str, JsonValue]]] = [
        [{"action": "attack", "arguments": {"target": 2, "component": target_component}}],
        [
            {"action": "attack", "arguments": {"target": 1, "component": "structure"}}
            if mutual
            else {"action": "move", "arguments": {"dx": 0, "dy": 1}},
            {"action": "transmit", "arguments": {"recipient": 3, "payload": "observed danger"}},
        ],
        [],
    ]
    deployments = tuple(
        Deployment(
            actor,
            PROBE,
            encode_json(
                {
                    "calls": 0,
                    "received": [],
                    "initial_actions": actions,
                    "private": f"instance-{actor}",
                }
            ),
        )
        for actor, actions in enumerate(instructions, 1)
    )
    return Session(sim.snapshot(), deployments), registry


def memory(deployment: Deployment) -> dict[str, JsonValue]:
    value = decode_json(deployment.memory_json)
    assert isinstance(value, dict)
    return value


def test_mutual_destruction_retires_memories_and_final_send_survives() -> None:
    initial, registry = session()
    first = advance(initial, registry)
    assert [item.entity_id for item in first.session.deployments] == [3]
    for actor, amount in ((1, 1), (2, 2)):
        entity = first.result.world.data.get_entity(actor)
        assert entity is not None
        wreckage = entity.get_component(WRECKAGE)
        assert wreckage is not None and wreckage.amount == amount
    assert first.result.world.data.next_entity_id == initial.snapshot.world.data.next_entity_id
    assert [message.sender for message in first.result.world.data.pending_messages] == [2]
    second = advance(first.session, registry)
    assert len(second.result.world.data.received_messages) == 1
    third = advance(second.session, registry)
    assert memory(third.session.deployments[0])["received"] == [
        {"sender": 2, "sent_tick": 0, "payload": "observed danger"},
    ]
    assert all(memory(item)["calls"] == 0 for item in initial.deployments)
    assert "instance-1" not in third.session.deployments[0].memory_json
    assert "instance-2" not in third.session.deployments[0].memory_json


def test_world_continues_when_every_controller_is_destroyed() -> None:
    initial, registry = session()
    initial = replace(initial, deployments=initial.deployments[:2])
    first = advance(initial, registry)
    assert first.session.deployments == ()
    second = advance(first.session, registry)
    assert second.session.snapshot.world.tick == 2
    assert second.session.deployments == ()


@pytest.mark.parametrize("target_component", ["radio", "camera", "walking", "weapon"])
def test_component_loss_preserves_local_execution_and_admitted_movement(
    target_component: str,
) -> None:
    initial, registry = session(mutual=False, target_component=target_component)
    first = advance(initial, registry)
    assert [item.entity_id for item in first.session.deployments] == [1, 2, 3]
    entity = first.result.world.data.get_entity(2)
    assert entity is not None and entity.get_component(POSITION) == Position(2, 2)
    second = advance(first.session, registry)
    retained = memory(second.session.deployments[1])
    assert retained["calls"] == 2
    capability = {
        "radio": "radio.transmit",
        "camera": "grid.camera",
        "walking": "grid.move",
        "weapon": "combat.attack",
    }[target_component]
    assert capability not in cast(list[JsonValue], retained["last_capabilities"])
    if target_component in ("radio", "camera", "weapon"):
        assert target_component not in cast(dict[str, JsonValue], retained["last_view"])


def test_retirement_and_damage_roll_back_when_surviving_projection_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    initial, registry = session()
    expected = advance(initial, registry)

    def fail_after_damage(
        world: WorldState[RulesWorld], actor: int, events: tuple[TickEvent, ...] = ()
    ) -> Observation:
        if world.tick == 1:
            assert actor == 3
            remains = world.data.get_entity(1)
            assert remains is not None and remains.get_component(WRECKAGE) is not None
            raise RuntimeError("projection after structural failure")
        return real_observe(world, actor, events)

    with monkeypatch.context() as patch:
        patch.setattr(controller_grid, "observe", fail_after_damage)
        with pytest.raises(RuntimeError, match="projection after structural failure"):
            advance(initial, registry)
    assert initial.snapshot.world.tick == 0
    assert len(initial.deployments) == 3
    assert all(memory(item)["calls"] == 0 for item in initial.deployments)
    assert advance(initial, registry) == expected


def test_destruction_trace_replay_and_session_continuation(monkeypatch: pytest.MonkeyPatch) -> None:
    initial, registry = session()
    current = initial
    turns = []
    for _ in range(4):
        turn = advance(current, registry)
        turns.append(turn)
        current = turn.session
    assert advance(turns[0].session, registry) == turns[1]

    def forbidden(*args: object, **kwargs: object) -> Invocation:
        raise AssertionError("accepted-input replay executed software")

    monkeypatch.setattr(controller_grid, "execute", forbidden)
    assert (
        replay(initial.snapshot, registry, tuple((turn.inputs, turn.result) for turn in turns))
        == current.snapshot
    )
    assert (
        replay(
            turns[0].session.snapshot,
            registry,
            tuple((turn.inputs, turn.result) for turn in turns[1:]),
        )
        == current.snapshot
    )
