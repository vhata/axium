"""Real subprocesses demonstrate useful behavior across a simulated partition."""

from dataclasses import replace

import pytest

from axium_protocol import decode_json, encode_json
from axium_rules.controller import observe
from axium_rules.spatial import POSITION
from examples.communication_grid import (
    BASE_ID,
    EXPEDITION_ID,
    TICKS,
    Trial,
    make_session,
    memory,
    run_trial,
)
from examples.controller_grid import advance, replay


@pytest.fixture(scope="module")
def trials() -> tuple[Trial, Trial]:
    return run_trial("resilient"), run_trial("wait")


def test_matched_world_and_software_differ_only_in_onboard_fallback() -> None:
    resilient, _ = make_session("resilient")
    waiting, _ = make_session("wait")
    assert resilient.snapshot == waiting.snapshot
    assert resilient.deployments[0] == waiting.deployments[0]
    assert resilient.deployments[1].software == waiting.deployments[1].software
    resilient_memory = memory(resilient, EXPEDITION_ID)
    waiting_memory = memory(waiting, EXPEDITION_ID)
    assert resilient_memory.pop("policy") == "resilient"
    assert waiting_memory.pop("policy") == "wait"
    assert resilient_memory == waiting_memory


def test_resilient_returns_cargo_while_contact_dependent_policy_deadlocks(
    trials: tuple[Trial, Trial],
) -> None:
    resilient, waiting = trials
    assert resilient.session.snapshot.world.tick == waiting.session.snapshot.world.tick == TICKS
    assert resilient.metrics.delivered > 0 and resilient.metrics.final_cargo == 0
    assert resilient.metrics.final_mode == "complete" and resilient.metrics.final_energy == 24
    assert resilient.metrics.recontacts == 1
    assert waiting.metrics.delivered == 0 and waiting.metrics.final_cargo > 0
    assert waiting.metrics.final_mode == "wait_contact" and waiting.metrics.final_energy > 0
    assert waiting.metrics.recontacts == 0
    assert waiting.metrics.ticks_out_of_range > resilient.metrics.ticks_out_of_range > 0


def test_collection_and_transmission_coexist_before_contact_loss(
    trials: tuple[Trial, Trial],
) -> None:
    resilient, _ = trials
    found = False
    for frame, turn in zip(resilient.frames, resilient.turns, strict=True):
        outcomes = [
            dict(event.event.fields)
            for event in turn.result.events
            if event.event.kind == "action_outcome"
        ]
        names = {
            item["action"]
            for item in outcomes
            if item["actor"] == EXPEDITION_ID and item["status"] == "applied"
        }
        if frame.in_range and {"extract", "transmit"} <= names:
            found = True
    assert found


def test_base_telemetry_stales_while_worker_moves_using_onboard_fallback(
    trials: tuple[Trial, Trial],
) -> None:
    resilient, waiting = trials
    stale = [frame for frame in resilient.frames if frame.base_status == "missing"]
    assert len(stale) >= 2
    assert len({frame.base_report_tick for frame in stale}) == 1
    assert all(frame.base_report_age is not None and frame.base_report_age > 6 for frame in stale)
    assert len({frame.position for frame in stale}) > 1
    assert resilient.metrics.disconnected_actions > 0
    assert resilient.metrics.first_detected_loss is not None
    assert resilient.metrics.first_missing_report is not None
    assert waiting.metrics.disconnected_actions == 0
    assert all(
        frame.expedition_mode == "wait_contact" for frame in waiting.frames if frame.contact_lost
    )


def test_base_has_no_camera_or_magic_remote_fields_and_receives_retained_discoveries(
    trials: tuple[Trial, Trial],
) -> None:
    resilient, _ = trials
    original_view = observe(resilient.initial.snapshot.world, BASE_ID)
    assert set(original_view) == {"position", "previous_outcomes", "storage", "radio", "hardware"}
    assert {part["component"] for part in original_view["hardware"]} == {
        "charger",
        "nonblocking",
        "position",
        "radio",
        "storage",
    }
    assert original_view["radio"]["messages"] == []
    base = memory(resilient.session, BASE_ID)
    assert "cells" not in base and "connected" not in base
    reports = base["reports"]
    assert isinstance(reports, dict)
    last = reports[str(EXPEDITION_ID)]
    assert isinstance(last, dict) and isinstance(last["report"], dict)
    report = last["report"]
    assert report["recontacts"] == 1 and report["losses"] == 1
    assert isinstance(report["discovery"], dict)
    discovery = report["discovery"]
    assert discovery["entity_id"] == 4  # The distant deposit discovered beyond range.
    assert type(discovery["seen_tick"]) is int and type(last["observed_tick"]) is int
    assert discovery["seen_tick"] < last["observed_tick"]
    cells = memory(resilient.session, EXPEDITION_ID)["cells"]
    assert isinstance(cells, list)
    assert report["known_cells"] == len(cells)


def test_pending_and_received_snapshots_continue_with_independent_memories(
    trials: tuple[Trial, Trial],
) -> None:
    trial, _ = trials
    _, registry = make_session()
    pending = trial.turns[0].session
    received = trial.turns[1].session
    assert pending.snapshot.world.data.pending_messages
    assert not pending.snapshot.world.data.received_messages
    assert received.snapshot.world.data.received_messages
    assert advance(pending, registry) == trial.turns[1]
    assert advance(received, registry) == trial.turns[2]
    final = replay(
        received.snapshot, registry, tuple((turn.inputs, turn.result) for turn in trial.turns[2:])
    )
    assert final == trial.session.snapshot
    base, expedition = pending.deployments
    assert base.memory_json != expedition.memory_json
    assert memory(pending, BASE_ID)["reports"] == {}
    assert (
        memory(received, BASE_ID)["reports"] == {}
    )  # Delivered but not processed until next invocation.


def test_fallback_does_not_depend_on_a_developer_render_or_peer_memory() -> None:
    initial, registry = make_session()
    for _ in range(16):
        initial = advance(initial, registry).session
    assert memory(initial, EXPEDITION_ID)["contact_lost"] is True
    before_position = initial.snapshot.world.data.get_entity(EXPEDITION_ID)
    assert before_position is not None
    # A different base's private memory cannot alter this currently disconnected unit.
    base, expedition = initial.deployments
    altered = replace(
        initial, deployments=(replace(base, memory_json=encode_json({"peers": []})), expedition)
    )
    original_turn, altered_turn = advance(initial, registry), advance(altered, registry)
    assert original_turn.session.deployments[1] == altered_turn.session.deployments[1]
    after = altered_turn.session.snapshot.world.data.get_entity(EXPEDITION_ID)
    assert after is not None and after.get_component(POSITION) != before_position.get_component(
        POSITION
    )
    assert decode_json(expedition.memory_json) == memory(initial, EXPEDITION_ID)
