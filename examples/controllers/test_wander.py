"""Exercise the player example as standalone software over its wire boundary."""

import json
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

CONTROLLER = Path(__file__).with_name("wander.py")


def run_controller(
    directory: Path,
    *,
    memory: object = None,
    position: object = None,
    outcomes: object = None,
    capabilities: object = None,
) -> dict[str, object]:
    request = {
        "protocol_version": 3,
        "tick": 8,
        "entity_id": 4,
        "observation": {
            "position": position,
            "previous_outcomes": outcomes or [],
        },
        "capabilities": ["grid.move"] if capabilities is None else capabilities,
        "memory": memory,
    }
    # -S disables site packages as well as -I's user/site-path isolation.
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(CONTROLLER)],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        cwd=directory,
        check=True,
        timeout=5,
    )
    assert not result.stderr
    assert len(result.stdout.splitlines()) == 1
    return cast(dict[str, object], json.loads(result.stdout))


def move(dx: int, dy: int) -> list[dict[str, object]]:
    return [{"action": "move", "arguments": {"dx": dx, "dy": dy}}]


def test_remembered_heading_controls_fresh_processes(tmp_path: Path) -> None:
    initial = run_controller(tmp_path, position={"x": 2, "y": 3})
    assert initial["actions"] == move(1, 0)
    assert initial["memory"] == {"heading": 0, "visited": [[2, 3]]}
    resumed = run_controller(
        tmp_path,
        position={"x": 2, "y": 4},
        memory={"heading": 1, "visited": [[2, 3]]},
    )
    assert resumed["actions"] == move(0, 1)
    continuation = run_controller(tmp_path, position={"x": 2, "y": 5}, memory=resumed["memory"])
    assert continuation["actions"] == move(0, 1)


def test_rejected_move_turns_but_success_or_other_action_does_not(tmp_path: Path) -> None:
    memory = {"heading": 0, "visited": [[2, 3]]}
    blocked = run_controller(
        tmp_path,
        position={"x": 2, "y": 3},
        memory=memory,
        outcomes=[{"index": 0, "action": "move", "status": "rejected", "reason": "blocked"}],
    )
    assert blocked["actions"] == move(0, 1)
    assert blocked["diagnostics"]
    applied = run_controller(
        tmp_path,
        position={"x": 3, "y": 3},
        memory=memory,
        outcomes=[{"index": 0, "action": "move", "status": "applied", "reason": None}],
    )
    assert applied["actions"] == move(1, 0)
    unrelated = run_controller(
        tmp_path,
        position={"x": 2, "y": 3},
        memory=memory,
        outcomes=[
            {"index": 0, "action": "future", "status": "rejected", "reason": "invalid_action"}
        ],
    )
    assert unrelated["actions"] == move(1, 0)


def test_observed_revisit_turns_once_and_memory_is_bounded(tmp_path: Path) -> None:
    memory = {"heading": 3, "visited": [[x, 2] for x in range(8)]}
    unseen = run_controller(tmp_path, position={"x": 8, "y": 2}, memory=memory)
    assert unseen["actions"] == move(0, -1)
    assert unseen["memory"] == {"heading": 3, "visited": [[x, 2] for x in range(1, 9)]}
    revisited = run_controller(tmp_path, position={"x": 3, "y": 2}, memory=memory)
    assert revisited["actions"] == move(1, 0)
    also_rejected = run_controller(
        tmp_path,
        position={"x": 3, "y": 2},
        memory=memory,
        outcomes=[{"index": 0, "action": "move", "status": "rejected", "reason": "blocked"}],
    )
    assert also_rejected["actions"] == revisited["actions"]


@pytest.mark.parametrize(
    ("position", "capabilities"),
    [(None, ["grid.move"]), ({"x": 1, "y": 2}, []), (None, [])],
)
def test_waits_without_position_or_capability(
    tmp_path: Path, position: object, capabilities: object
) -> None:
    result = run_controller(tmp_path, position=position, capabilities=capabilities)
    assert result["actions"] == []


def test_unrecognized_initial_memory_resets_safely(tmp_path: Path) -> None:
    for memory in (None, ["old format"], {"heading": "north", "visited": "invalid"}):
        result = run_controller(tmp_path, position={"x": 1, "y": 2}, memory=memory)
        assert result["actions"] == move(1, 0)
        assert result["memory"] == {"heading": 0, "visited": [[1, 2]]}
