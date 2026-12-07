"""Fresh-process recovery with existing autonomous combat and manufacturing."""

import os
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from axium_persistence import SoftwareUnavailable, Store, hash_session, hash_snapshot
from axium_persistence.session import advance
from axium_protocol import decode_json
from axium_rules.combat import WRECKAGE
from axium_rules.radio import RADIO
from axium_rules.resources import STORAGE, Storage
from axium_rules.spatial import CAMERA
from examples.combat_grid import BASE_ID, EXPEDITION_ID, GUARD_ID, memory
from examples.combat_grid import make_session as make_combat_session
from examples.persistence_grid import (
    POSTCOMMIT_EXIT,
    PRECOMMIT_EXIT,
    Demonstration,
    recover_without_controllers,
    run_child,
    run_demonstration,
)
from examples.resource_grid import make_session as make_resource_session
from examples.resource_grid import total_matter


@pytest.fixture(scope="module")
def demonstration(tmp_path_factory: pytest.TempPathFactory) -> Demonstration:
    return run_demonstration(tmp_path_factory.mktemp("durable-combat") / "session.sqlite")


def test_fresh_processes_cross_both_commit_boundaries(demonstration: Demonstration) -> None:
    processes = demonstration.processes
    assert [item.mode for item in processes] == [
        "initialize",
        "crash-before",
        "crash-after",
        "continue",
    ]
    assert all(item.pid != os.getpid() for item in processes)
    assert [item.returncode for item in processes] == [0, PRECOMMIT_EXIT, POSTCOMMIT_EXIT, 0]
    assert [item.published_tick for item in processes] == [2, 2, 2, 32]
    assert demonstration.checkpoint.snapshot.world.tick == 2
    assert demonstration.after_rollback == demonstration.checkpoint
    assert demonstration.after_unpublished_commit.snapshot.world.tick == 3
    assert demonstration.recovered.snapshot.world.tick == 32


def test_pending_delivery_and_damage_survive_without_duplication(
    demonstration: Demonstration,
) -> None:
    checkpoint = demonstration.checkpoint
    world = checkpoint.snapshot.world.data
    assert len(world.pending_messages) == 1
    worker = world.get_entity(EXPEDITION_ID)
    assert worker is not None
    assert worker.get_component(RADIO) is not None
    assert worker.get_operational_component(RADIO) is None
    pending = world.pending_messages[0]
    recovered = demonstration.after_unpublished_commit.snapshot.world.data
    assert not recovered.pending_messages
    assert recovered.received_messages == (pending,)
    assert recovered == demonstration.uninterrupted.turns[2].result.world.data
    # The same delivery must not appear in another committed tick, including
    # after the next restart. The full final Session comparison also covers
    # the base software's dated receipt and message-derived private memory.
    later = demonstration.uninterrupted.turns[3:]
    assert all(pending not in turn.result.world.data.received_messages for turn in later)
    assert demonstration.recovered == demonstration.uninterrupted.session


def test_structural_remains_and_retired_controller_do_not_revive(
    demonstration: Demonstration,
) -> None:
    recovered = demonstration.after_unpublished_commit
    world = recovered.snapshot.world.data
    guard = world.get_entity(GUARD_ID)
    worker = world.get_entity(EXPEDITION_ID)
    assert guard is not None and worker is not None
    assert guard.get_component(WRECKAGE) is not None
    assert worker.get_component(CAMERA) is not None
    assert worker.get_operational_component(CAMERA) is None
    assert {item.entity_id for item in recovered.deployments} == {BASE_ID, EXPEDITION_ID}
    assert memory(recovered, GUARD_ID) is None
    assert memory(demonstration.recovered, GUARD_ID) is None
    assert (
        world.next_entity_id
        == demonstration.checkpoint.snapshot.world.data.next_entity_id
        == demonstration.recovered.snapshot.world.data.next_entity_id
    )
    final_guard = demonstration.recovered.snapshot.world.data.get_entity(GUARD_ID)
    assert final_guard is not None
    remains = final_guard.get_component(WRECKAGE)
    assert remains is not None and remains.amount == 0
    assert demonstration.uninterrupted.metrics.recovered == 2


def test_private_memories_outcomes_and_hashes_continue_with_same_deployments(
    demonstration: Demonstration,
) -> None:
    recovered = demonstration.recovered
    expected = demonstration.uninterrupted.session
    assert recovered.deployments == expected.deployments
    assert recovered.previous_events == expected.previous_events
    assert recovered.snapshot.random_state == expected.snapshot.random_state
    base = memory(recovered, BASE_ID)
    expedition = memory(recovered, EXPEDITION_ID)
    assert base is not None and expedition is not None and base != expedition
    assert "reports" in base and "losses" in expedition
    # Decoding one private memory produces no mutable alias to the durable
    # session or another controller's continuation.
    base["probe"] = "only this decoded value"
    assert "probe" not in (memory(recovered, BASE_ID) or {})
    assert "probe" not in (memory(recovered, EXPEDITION_ID) or {})
    assert hash_session(recovered) == hash_session(expected)
    assert hash_snapshot(recovered.snapshot) == hash_snapshot(expected.snapshot)
    assert demonstration.uninterrupted.metrics.delivered == 4
    assert demonstration.uninterrupted.metrics.repair_matter == 2


def test_unpublished_manufacture_preserves_allocator_resources_and_previous_outcome(
    tmp_path: Path,
) -> None:
    initial, registry = make_resource_session()
    # Fund the existing recipe twice, so losing its prior outcome would
    # wrongly manufacture again. Keep only the base program active; the
    # existing worker and newly manufactured hardware remain ordinary bodies.
    world = initial.snapshot.world.data.replace_component(BASE_ID, STORAGE.make(Storage(12, 40)))
    initial = replace(
        initial,
        snapshot=replace(initial.snapshot, world=replace(initial.snapshot.world, data=world)),
        deployments=initial.deployments[:1],
    )
    first = advance(initial, registry)
    second = advance(first.session, registry)
    assert any(item.event.kind == "manufactured" for item in first.result.events)
    path = tmp_path / "manufacture.sqlite"
    with Store.create(path, initial, registry, checkpoint_interval=3):
        pass
    lost = run_child("crash-after", path, ruleset="resource")
    assert lost.published_tick == 0 and lost.returncode == POSTCOMMIT_EXIT
    recovered_first = recover_without_controllers(path, registry)
    assert recovered_first == first.session
    continued = run_child("continue", path, ruleset="resource", end_tick=2)
    assert continued.published_tick == 2
    recovered = recover_without_controllers(path, registry)
    assert recovered == second.session
    assert recovered.snapshot.world.data.next_entity_id == world.next_entity_id + 1
    assert len(recovered.snapshot.world.data.entities) == len(world.entities) + 1
    assert total_matter(recovered.snapshot.world.data) + 6 == total_matter(world)
    base = recovered.snapshot.world.data.get_entity(BASE_ID)
    assert base is not None and base.get_component(STORAGE) == Storage(6, 40)
    assert decode_json(recovered.deployments[0].memory_json) == {"built": 1, "limit": 1}


def test_missing_software_allows_fresh_process_replay_but_blocks_all_invocations(
    tmp_path: Path,
) -> None:
    initial, registry = make_combat_session("destroy")
    # Pin a disposable copy, never alter installed or repository software.
    source = Path(initial.deployments[0].software.command[3])
    script = tmp_path / "combat_controller.py"
    script.write_bytes(source.read_bytes())
    initial = replace(
        initial,
        deployments=tuple(
            replace(
                deployment,
                software=replace(
                    deployment.software,
                    command=(
                        *deployment.software.command[:3],
                        str(script),
                        *deployment.software.command[4:],
                    ),
                ),
            )
            for deployment in initial.deployments
        ),
    )
    path = tmp_path / "missing-software.sqlite"
    with Store.create(path, initial, registry) as store:
        store.advance()
        committed = store.session
    script.unlink()
    # This child additionally rejects any Popen call during open/replay.
    evidence = run_child("replay", path)
    assert evidence.published_tick == 1 and evidence.returncode == 0
    with Store.open(path, registry) as reopened:
        assert reopened.session == committed
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected invocation")):
            with pytest.raises(SoftwareUnavailable):
                reopened.advance()
        assert reopened.session == committed
        assert reopened.replay() == committed.snapshot
