"""Real subprocess encounter, accounting, observation-driven objectives and replay."""

from dataclasses import replace

import pytest

from axium_protocol import decode_json
from axium_rules.combat import STRUCTURE, WEAPON, WRECKAGE, make_registry
from axium_rules.spatial import WALKING
from examples.combat_grid import (
    BASE_ID,
    EXPEDITION_ID,
    GUARD_ID,
    TICKS,
    Trial,
    make_session,
    memory,
    run_trial,
)
from examples.controller_grid import advance


@pytest.fixture(scope="module")
def trials() -> dict[str, Trial]:
    return {
        "avoid": run_trial("avoid"),
        "incapacitate": run_trial("incapacitate"),
        "destroy": run_trial("destroy"),
        "lethal": run_trial("destroy", lethal=True),
    }


def test_comparison_changes_only_player_policy() -> None:
    avoid, _ = make_session("avoid")
    incapacitate, _ = make_session("incapacitate")
    destroy, _ = make_session("destroy")
    assert avoid.snapshot == incapacitate.snapshot == destroy.snapshot
    for other in (incapacitate, destroy):
        assert avoid.deployments[0] == other.deployments[0]
        assert avoid.deployments[2] == other.deployments[2]
        assert (
            replace(avoid.deployments[1], memory_json=other.deployments[1].memory_json)
            == other.deployments[1]
        )
        first = decode_json(avoid.deployments[1].memory_json)
        second = decode_json(other.deployments[1].memory_json)
        assert isinstance(first, dict) and isinstance(second, dict)
        assert {key: value for key, value in first.items() if key != "policy"} == {
            key: value for key, value in second.items() if key != "policy"
        }


def test_avoidance_preserves_hardware_but_does_not_collect_material(
    trials: dict[str, Trial],
) -> None:
    trial = trials["avoid"]
    data = trial.metrics
    assert data.expedition_survived and data.guard_structurally_intact
    assert not data.expedition_losses and not data.guard_losses
    assert data.delivered == data.recovered == data.extracted == 0
    own = memory(trial.session, EXPEDITION_ID)
    assert own is not None and own["retreated_from_contact"] is True and own["mode"] == "complete"


def test_incapacitation_collects_without_structural_destruction(trials: dict[str, Trial]) -> None:
    trial = trials["incapacitate"]
    data = trial.metrics
    assert data.expedition_survived and data.guard_structurally_intact and data.delivered > 0
    guard = trial.session.snapshot.world.data.get_entity(GUARD_ID)
    assert guard is not None and guard.get_component(STRUCTURE) is not None
    assert guard.get_component(WEAPON) is not None and guard.get_component(WALKING) is not None
    assert guard.get_operational_component(WEAPON) is None
    assert guard.get_operational_component(WALKING) is None
    assert not data.retired_deployments and {"walking", "weapon"} <= set(data.guard_losses)
    assert data.physical_actions_without_radio > 0 and "radio" in data.expedition_losses


def test_blind_radio_damaged_unit_recovers_and_returns_then_repairs(
    trials: dict[str, Trial],
) -> None:
    trial = trials["destroy"]
    data = trial.metrics
    assert data.expedition_survived and not data.guard_structurally_intact
    assert data.recovered == 2 and data.delivered == 4
    assert data.physical_actions_without_camera > 0 and data.physical_actions_without_radio > 0
    assert {"camera", "radio"} <= set(data.expedition_losses)
    assert {"grid.camera", "radio.transmit"} <= set(data.expedition_capabilities)
    assert data.repair_matter == 2 and data.retired_deployments == (GUARD_ID,)
    guard = trial.session.snapshot.world.data.get_entity(GUARD_ID)
    assert guard is not None
    wreck = guard.get_component(WRECKAGE)
    assert wreck is not None and wreck.amount == 0
    own = memory(trial.session, EXPEDITION_ID)
    base = memory(trial.session, BASE_ID)
    assert own is not None and base is not None
    assert isinstance(own["losses"], dict) and {"camera", "radio"} <= own["losses"].keys()
    reports = base["reports"]
    assert isinstance(reports, dict)
    report = reports[str(EXPEDITION_ID)]
    assert isinstance(report, dict) and isinstance(report["report"], dict)
    payload = report["report"]
    assert isinstance(payload["losses"], dict) and {"camera", "radio"} <= payload["losses"].keys()


def test_structural_loss_retires_player_but_emitted_information_survives(
    trials: dict[str, Trial],
) -> None:
    trial = trials["lethal"]
    data = trial.metrics
    assert not data.expedition_survived and data.guard_structurally_intact
    assert data.retired_deployments == (EXPEDITION_ID,)
    assert memory(trial.session, EXPEDITION_ID) is None
    assert trial.session.snapshot.world.tick == TICKS
    # Observation 1 produced the final transmission and the fatal mutual
    # exchange. That envelope must survive the sender's destruction.
    assert data.report_tick == 1 and data.report_age is not None and data.report_age > 10
    assert data.energy_dissipated > 0
    assert (
        trial.session.snapshot.world.data.next_entity_id
        == trial.initial.snapshot.world.data.next_entity_id
    )
    base = memory(trial.session, BASE_ID)
    assert base is not None and "destroyed" not in str(base)


def test_complete_session_continuation_reproduces_damaged_memory_and_repairs(
    trials: dict[str, Trial],
) -> None:
    trial = trials["destroy"]
    registry = make_registry()
    current = trial.turns[2].session
    for expected in trial.turns[3:16]:
        actual = advance(current, registry)
        assert actual == expected
        current = actual.session


def test_each_trial_keeps_input_snapshots_and_one_physical_action(trials: dict[str, Trial]) -> None:
    for trial in trials.values():
        assert trial.initial.snapshot.world.tick == 0
        assert all(turn.inputs.start.tick + 1 == turn.result.world.tick for turn in trial.turns)
        for turn in trial.turns:
            applied: set[int] = set()
            for stamped in turn.result.events:
                fields = dict(stamped.event.fields)
                if (
                    stamped.event.kind == "action_outcome"
                    and fields.get("status") == "applied"
                    and fields.get("action") != "transmit"
                ):
                    actor = fields["actor"]
                    assert type(actor) is int and actor not in applied
                    applied.add(actor)
