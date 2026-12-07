"""Resource-loop acceptance through real standalone subprocess controllers."""

import sys
from dataclasses import replace
from random import Random

import pytest

from axium_protocol import JsonValue, decode_json
from axium_rules import ActionEffect, Entity, RulesWorld
from axium_rules.controller import observe
from axium_rules.resources import BATTERY, DEPOSIT, STORAGE, Deposit, Storage, make_registry
from axium_rules.spatial import CAMERA, POSITION, Move, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Invocation, Software
from examples import controller_grid, resource_grid
from examples.controller_grid import Session, advance, replay
from examples.resource_grid import (
    BASE_ID,
    TICKS,
    WORKER_ID,
    Trial,
    deploy_new_units,
    home_memory,
    make_session,
    remembered_cells,
    run_trial,
    total_energy,
    total_matter,
)


@pytest.fixture(scope="module")
def trials() -> tuple[Trial, Trial]:
    return run_trial("safe"), run_trial("reckless")


def memory(session: Session, actor: int = WORKER_ID) -> dict[str, JsonValue]:
    deployment = next(item for item in session.deployments if item.entity_id == actor)
    result = decode_json(deployment.memory_json)
    assert isinstance(result, dict)
    return result


def replace_world(session: Session, world: RulesWorld) -> Session:
    return replace(
        session,
        snapshot=replace(session.snapshot, world=replace(session.snapshot.world, data=world)),
    )


def test_matched_safe_gathering_expands_and_reckless_expedition_strands(
    trials: tuple[Trial, Trial],
) -> None:
    safe, reckless = trials
    assert safe.initial.snapshot == reckless.initial.snapshot
    assert safe.initial.deployments[0] == reckless.initial.deployments[0]
    assert safe.initial.deployments[1].software == reckless.initial.deployments[1].software
    assert memory(safe.initial) == {
        "home": {"entity_id": 1, "position": {"x": 1, "y": 7}},
        "policy": "safe",
    }
    assert "cells" not in memory(safe.initial) and "deposits" not in memory(safe.initial)
    assert safe.metrics.matter_delivered >= 6
    assert safe.metrics.successful_returns >= 3
    assert safe.metrics.manufactured_units == 1
    assert safe.metrics.child_actions > 1
    assert safe.metrics.stranded_units == safe.metrics.failed_actions == 0
    assert reckless.metrics.matter_delivered == reckless.metrics.successful_returns == 0
    assert reckless.metrics.stranded_units == 1
    assert reckless.metrics.manufactured_units == 0
    assert safe.session.snapshot.world.tick == reckless.session.snapshot.world.tick == TICKS
    # The poor policy stops proposing movement at zero energy. The failed
    # expedition remains visible in the stranded metric, without fake failures.
    assert reckless.metrics.failed_actions == 0
    initial_worker = reckless.session.snapshot.world.data.get_entity(WORKER_ID)
    assert initial_worker is not None
    battery = initial_worker.get_component(BATTERY)
    assert battery is not None and battery.charge == 0


def test_entire_demo_balances_matter_and_energy_including_newborns(
    trials: tuple[Trial, Trial],
) -> None:
    for trial in trials:
        supplied = built = spent = 0
        for turn in trial.turns:
            for stamped in turn.result.events:
                kind, fields = stamped.event.kind, dict(stamped.event.fields)
                if kind in ("charged", "energy_spent"):
                    amount = fields["amount"]
                    assert type(amount) is int
                    if kind == "charged":
                        supplied += amount
                    else:
                        spent += amount
                if kind == "manufactured":
                    matter = fields["matter"]
                    assert type(matter) is int
                    built += matter
            assert total_matter(turn.result.world.data) + built == total_matter(
                trial.initial.snapshot.world.data
            )
            assert total_energy(turn.result.world.data) + spent == (
                total_energy(trial.initial.snapshot.world.data) + supplied
            )


def test_manufactured_unit_is_idle_until_explicit_next_tick_deployment(
    trials: tuple[Trial, Trial],
) -> None:
    safe, _ = trials
    index, creation = next(
        (index, turn)
        for index, turn in enumerate(safe.turns)
        if any(event.event.kind == "manufactured" for event in turn.result.events)
    )
    assert [deployment.entity_id for deployment in creation.session.deployments] == [1, 2]
    child = creation.result.world.data.get_entity(4)
    assert child is not None
    battery = child.get_component(BATTERY)
    assert battery is not None and battery.charge == 0
    assert all(
        dict(stamped.event.fields).get("actor") != child.id for stamped in creation.result.events
    )
    deployed = deploy_new_units(creation, "safe")
    assert deployed.deployments[-1].entity_id == child.id
    assert deployed.deployments[-1].memory_json == home_memory("safe")
    assert memory(deployed, child.id) != memory(deployed, WORKER_ID)
    # Re-reading a committed event cannot create a duplicate deployment.
    assert deploy_new_units(replace(creation, session=deployed), "safe") == deployed
    after = safe.turns[index + 1]
    assert any(
        stamped.event.kind == "charged" and dict(stamped.event.fields)["actor"] == child.id
        for stamped in after.result.events
    )
    assert any(
        stamped.event.kind == "moved" and dict(stamped.event.fields)["entity"] == child.id
        for turn in safe.turns[index + 2 :]
        for stamped in turn.result.events
    )
    # The new instance learns a small local map; it never inherits its parent's.
    assert len(remembered_cells(after.session, child.id)) < len(
        remembered_cells(after.session, WORKER_ID)
    )


def test_resource_replay_and_continuation_include_manufacturing_allocation(
    trials: tuple[Trial, Trial], monkeypatch: pytest.MonkeyPatch
) -> None:
    safe, _ = trials
    registry = make_registry()
    creation_index = next(
        i
        for i, turn in enumerate(safe.turns)
        if any(stamped.event.kind == "manufactured" for stamped in turn.result.events)
    )
    for index in (5, creation_index, creation_index + 1):
        continuation = deploy_new_units(safe.turns[index], "safe")
        assert advance(continuation, registry) == safe.turns[index + 1]

    def forbidden(*args: object, **kwargs: object) -> Invocation:
        raise AssertionError("replay must not invoke software")

    monkeypatch.setattr(controller_grid, "execute", forbidden)
    for trial in trials:
        assert (
            replay(
                trial.initial.snapshot,
                registry,
                tuple((turn.inputs, turn.result) for turn in trial.turns),
            )
            == trial.session.snapshot
        )


def test_late_trusted_failure_rolls_back_manufacture_ids_resources_rng_and_memory() -> None:
    start, registry = make_session()
    world = start.snapshot.world.data.replace_component(BASE_ID, STORAGE.make(Storage(6, 40)))
    world = world.replace_component(WORKER_ID, POSITION.make(Position(3, 7)))
    start = replace_world(start, world)
    before = start
    move = next(action for action in registry.actions if action.key == "move")

    def fail_after_spawn(
        candidate: RulesWorld, actor: Entity, args: Move, rng: Random
    ) -> ActionEffect:
        # The lower-ID factory has already spent matter and allocated a child
        # inside the private candidate. None of that may survive this failure.
        assert candidate.get_entity(4) is not None
        base = candidate.get_entity(BASE_ID)
        assert base is not None and base.get_component(STORAGE) == Storage(0, 40)
        rng.randrange(1000)
        raise RuntimeError("trusted movement failed after manufacturing")

    broken = replace(
        registry,
        actions=tuple(
            replace(action, apply=fail_after_spawn) if action is move else action
            for action in registry.actions
        ),
    )
    with pytest.raises(RuntimeError, match="after manufacturing"):
        advance(start, broken)
    assert start == before
    assert start.snapshot.world.data.next_entity_id == 4
    assert start.deployments[1].memory_json == home_memory("safe")
    assert advance(start, registry) == advance(before, registry)


PROBE = Software(
    "resource-request-probe",
    "1",
    (
        sys.executable,
        "-I",
        "-S",
        "-c",
        """
import json, sys
request = json.load(sys.stdin)
request.pop('memory')
json.dump({'protocol_version': 3,
           'actions': [{'action': 'extract', 'arguments': {'target': 3}}],
           'memory': request, 'diagnostics': [json.dumps(request, sort_keys=True)]}, sys.stdout)
""",
    ),
)


@pytest.mark.parametrize("hidden_change", ["quantity", "absence"])
def test_hidden_resources_do_not_change_runtime_memory_outcomes_or_diagnostics(
    hidden_change: str,
) -> None:
    one, registry = make_session()
    one = replace(one, deployments=(Deployment(WORKER_ID, PROBE),))
    world = one.snapshot.world.data
    if hidden_change == "quantity":
        world = world.replace_component(3, DEPOSIT.make(Deposit(98765)))
    else:
        world = replace(
            world, entities=tuple(entity for entity in world.entities if entity.id != 3)
        )
    two = replace_world(one, world)
    for _ in range(2):
        a, b = advance(one, registry), advance(two, registry)
        assert a.session.deployments == b.session.deployments
        assert a.diagnostics == b.diagnostics
        assert observe(a.result.world, WORKER_ID, a.result.events) == observe(
            b.result.world, WORKER_ID, b.result.events
        )
        assert observe(a.result.world, WORKER_ID, a.result.events)["previous_outcomes"] == [
            {"index": 0, "action": "extract", "status": "rejected", "reason": "unavailable"}
        ]
        one, two = a.session, b.session


def test_gatherer_memory_is_not_refreshed_when_authoritative_map_and_deposit_change(
    trials: tuple[Trial, Trial],
) -> None:
    safe, _ = trials
    start = safe.session
    before = memory(start)
    world = start.snapshot.world.data.remove_component(WORKER_ID, CAMERA.key)
    world = world.replace_component(3, DEPOSIT.make(Deposit(0)))
    terrain = world.terrain
    assert terrain is not None
    cells = list(terrain.traversable)
    cells[7 * terrain.size + 10] = False
    world = replace(world, terrain=GridTerrain(terrain.size, tuple(cells)))
    start = replace_world(start, world)
    # Invoke only this instance; the scenario edit is not a gameplay mutation.
    start = replace(
        start,
        deployments=tuple(
            deployment for deployment in start.deployments if deployment.entity_id == WORKER_ID
        ),
    )
    turn = advance(start, make_registry())
    after = memory(turn.session)
    assert after["cells"] == before["cells"]
    assert after["deposits"] == before["deposits"]
    assert "camera" not in observe(turn.result.world, WORKER_ID)
    assert any(
        cell["position"] == {"x": 10, "y": 7} and cell["traversable"]
        for cell in remembered_cells(turn.session)
    )


def test_executable_output_labels_authority_knowledge_and_metrics(
    trials: tuple[Trial, Trial], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    safe, reckless = trials
    monkeypatch.setattr(
        resource_grid, "run_trial", lambda policy: safe if policy == "safe" else reckless
    )
    resource_grid.main()
    output = capsys.readouterr().out
    assert "DEVELOPER metrics" in output
    assert "DEVELOPER authoritative map" in output
    assert "CONTROLLER currently visible" in output
    assert "CONTROLLER remembered" in output
    assert "Both accepted-input traces replayed" in output
    assert "not a general fleet traffic solution" in output
