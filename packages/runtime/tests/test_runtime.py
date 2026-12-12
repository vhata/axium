"""Known local subprocess fixtures; none is untrusted controller software."""

import errno
import json
import math
import os
import sys
import tempfile
import time
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import cast

import pytest

from axium_protocol import Observation, ProtocolError, decode_json, encode_request
from axium_runtime import Deployment, ExecutionLimits, Software, execute

OBSERVATION: Observation = {"position": {"x": 2, "y": 3}, "previous_outcomes": []}
VALID_RESPONSE = '{"protocol_version":5,"actions":[],"memory":null}'


def software(source: str) -> Software:
    return Software("test-controller", "1", (sys.executable, "-c", source))


def emit(output: str) -> Software:
    return software(f"import sys; sys.stdin.read(); sys.stdout.write({output!r})")


def test_successful_memory_is_provisional_and_instances_are_independent() -> None:
    controller = software(
        "import json, sys\n"
        "request = json.load(sys.stdin)\n"
        "request['memory']['count'] += 1\n"
        "print(json.dumps({'protocol_version': 5, 'actions': [{'action': 'grid.move', "
        "'arguments': {'direction': 'east'}}], 'memory': request['memory'], "
        "'diagnostics': ['decided to move']}))\n"
    )
    first = Deployment(1, controller, '{ "count" : 4 }')
    second = Deployment(2, controller, '{"count":20}')
    result = execute(first, 10, OBSERVATION, ("grid.move",))
    other = execute(second, 10, OBSERVATION, ("grid.move",))
    assert result.succeeded and other.succeeded
    assert first.software is second.software
    assert first.memory_json == '{"count":4}'
    assert second.memory_json == '{"count":20}'
    assert result.replacement.memory_json == '{"count":5}'
    assert other.replacement.memory_json == '{"count":21}'
    assert result.actions == ({"action": "grid.move", "arguments": {"direction": "east"}},)
    assert [(item.code, item.message) for item in result.diagnostics] == [
        ("controller_message", "decided to move")
    ]
    # Retrying the old deployment is fresh; accepting the replacement advances memory.
    assert execute(first, 10, OBSERVATION, ()).replacement.memory_json == '{"count":5}'
    assert execute(result.replacement, 11, OBSERVATION, ()).replacement.memory_json == '{"count":6}'
    with pytest.raises(FrozenInstanceError):
        first.memory_json = "null"  # type: ignore[misc]


def test_protocol_contains_bound_identity_tick_observations_and_capabilities() -> None:
    controller = software(
        "import json, sys; request = json.load(sys.stdin); "
        "print(json.dumps({'protocol_version': 5, 'actions': [], 'memory': request}))"
    )
    result = execute(Deployment(17, controller), 8, OBSERVATION, ("grid.move",))
    assert result.succeeded
    assert decode_json(result.replacement.memory_json) == {
        "protocol_version": 5,
        "entity_id": 17,
        "tick": 8,
        "observation": OBSERVATION,
        "capabilities": ["grid.move"],
        "memory": None,
    }


def test_non_python_executable_uses_same_transport() -> None:
    controller = Software(
        "shell-fixture", "1", ("/bin/sh", "-c", f"cat >/dev/null; printf '%s' '{VALID_RESPONSE}'")
    )
    assert execute(Deployment(1, controller), 0, OBSERVATION, ()).succeeded


@pytest.mark.parametrize(
    "output",
    [
        "",
        "not JSON",
        VALID_RESPONSE + VALID_RESPONSE,
        VALID_RESPONSE.replace('"protocol_version":5', '"protocol_version":1'),
        VALID_RESPONSE.replace('"protocol_version":5', '"protocol_version":3'),
        VALID_RESPONSE.replace('"protocol_version":5', '"protocol_version":4'),
        '{"protocol_version":5,"actions":[],"memory":null,"entity_id":99}',
        '{"protocol_version":5,"actions":[{"action":"grid.move","arguments":{},"entity_id":99}],"memory":null}',
        '{"protocol_version":5,"actions":[],"memory":NaN}',
    ],
)
def test_malformed_responses_discard_actions_and_memory(output: str) -> None:
    deployment = Deployment(1, emit(output), '{"old":true}')
    result = execute(deployment, 0, OBSERVATION, ())
    assert not result.succeeded
    assert result.replacement is deployment and not result.actions
    assert result.diagnostics[0].code == "malformed_output"


def test_invalid_utf8_is_malformed_output() -> None:
    result = execute(
        Deployment(1, software("import os; os.write(1, b'\\xff')")), 0, OBSERVATION, ()
    )
    assert not result.succeeded
    assert result.diagnostics[0].code == "malformed_output"


def test_nonzero_exit_discards_even_valid_response_and_preserves_stderr() -> None:
    deployment = Deployment(
        1, software(f"import sys; print({VALID_RESPONSE!r}); sys.stderr.write('oops'); sys.exit(7)")
    )
    result = execute(deployment, 0, OBSERVATION, ())
    assert result.replacement is deployment and not result.succeeded
    assert result.diagnostics[0].code == "crashed"
    assert "7" in result.diagnostics[0].message
    assert (result.diagnostics[1].code, result.diagnostics[1].message) == ("stderr", "oops")


def test_launch_failure_returns_diagnostic(tmp_path: Path) -> None:
    deployment = Deployment(1, Software("missing", "1", (str(tmp_path / "absent"),)))
    result = execute(deployment, 0, OBSERVATION, ())
    assert not result.succeeded and result.replacement is deployment
    assert result.diagnostics[0].code == "launch_failed"


@pytest.mark.parametrize("memory", ["null", json.dumps("x" * 500_000)])
def test_deadline_covers_controller_ignoring_stdin(memory: str) -> None:
    deployment = Deployment(1, software("import time; time.sleep(10)"), memory)
    started = time.monotonic()
    result = execute(deployment, 0, OBSERVATION, (), ExecutionLimits(timeout_seconds=0.2))
    elapsed = time.monotonic() - started
    assert not result.succeeded and result.replacement is deployment
    assert result.diagnostics[0].code == "deadline_exceeded"
    assert elapsed < 3, "a nonreading child must not hold up stdin or process cleanup"


def test_deadline_covers_child_that_closes_pipes_but_keeps_running() -> None:
    deployment = Deployment(
        1, software("import os, time; os.close(0); os.close(1); os.close(2); time.sleep(10)")
    )
    result = execute(deployment, 0, OBSERVATION, (), ExecutionLimits(timeout_seconds=0.2))
    assert result.diagnostics[0].code == "deadline_exceeded"


@pytest.mark.parametrize("descriptor", [1, 2])
def test_output_flood_is_bounded_while_reading(descriptor: int) -> None:
    deployment = Deployment(
        1, software(f"import os\nwhile True: os.write({descriptor}, b'x' * 65536)")
    )
    result = execute(
        deployment,
        0,
        OBSERVATION,
        (),
        ExecutionLimits(max_stdout_bytes=1024, max_stderr_bytes=1024),
    )
    assert not result.succeeded and not result.actions and result.replacement is deployment
    assert result.diagnostics[0].code == "output_limit"
    assert all(len(item.message) <= 1024 for item in result.diagnostics)


def test_exited_leader_at_output_limit_is_reaped(monkeypatch: pytest.MonkeyPatch) -> None:
    groups: list[int] = []

    def exited_group(pid: int, sig: int) -> None:
        # macOS can report EPERM for a group with only a zombie leader.
        groups.append(pid)
        raise PermissionError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(os, "killpg", exited_group)
    deployment = Deployment(1, software("import os; os.write(1, b'x' * 2000); os._exit(0)"))
    result = execute(deployment, 0, OBSERVATION, (), ExecutionLimits(max_stdout_bytes=1024))
    assert not result.succeeded and not result.actions and result.replacement is deployment
    assert result.diagnostics[0].code == "output_limit"
    (leader,) = groups
    with pytest.raises(ChildProcessError):
        os.waitpid(leader, os.WNOHANG)


def test_working_directory_cleanup_failure_discards_the_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cleanup = tempfile.TemporaryDirectory.cleanup

    def directory_busy(directory: tempfile.TemporaryDirectory[str]) -> None:
        # Simulate a writer outliving the controller without leaking files or a process.
        cleanup(directory)
        raise OSError(errno.ENOTEMPTY, "Directory not empty")

    monkeypatch.setattr(tempfile.TemporaryDirectory, "cleanup", directory_busy)
    deployment = Deployment(1, emit(VALID_RESPONSE), '{"old":true}')
    result = execute(deployment, 0, OBSERVATION, ())
    assert not result.succeeded and not result.actions and result.replacement is deployment
    assert result.diagnostics[0].code == "cleanup_failed"


def test_exact_output_byte_limit_is_allowed() -> None:
    result = execute(
        Deployment(1, emit(VALID_RESPONSE)),
        0,
        OBSERVATION,
        (),
        ExecutionLimits(max_stdout_bytes=len(VALID_RESPONSE)),
    )
    assert result.succeeded


def test_request_limit_fails_without_launching() -> None:
    deployment = Deployment(1, Software("missing", "1", ("/does/not/exist",)))
    result = execute(deployment, 0, OBSERVATION, (), ExecutionLimits(max_request_bytes=1))
    assert not result.succeeded and result.replacement is deployment
    assert result.diagnostics[0].code == "request_limit"


@pytest.mark.parametrize("excess_bytes", [0, 1])
def test_memory_that_fits_in_a_response_can_block_later_requests(excess_bytes: int) -> None:
    limits = ExecutionLimits()
    capabilities = ("grid.move",)
    # Size the ASCII memory so the request without outcomes just fits or is one byte over.
    envelope = encode_request(
        {
            "protocol_version": 5,
            "tick": 2,
            "entity_id": 1,
            "observation": OBSERVATION,
            "capabilities": list(capabilities),
            "memory": "",
        }
    )
    size = limits.max_request_bytes - len(envelope) + excess_bytes
    controller = software(
        "import json, sys\n"
        "request = json.load(sys.stdin)\n"
        f"memory = 'x' * {size} if request['memory'] is None else None\n"
        "move = {'action': 'move', 'arguments': {'dx': 1, 'dy': 0}}\n"
        "print(json.dumps({'protocol_version': 5, 'actions': [move], 'memory': memory}))"
    )
    first = execute(Deployment(1, controller), 0, OBSERVATION, capabilities, limits)
    assert first.succeeded and first.replacement.memory_json == json.dumps("x" * size)
    blocked: Observation = {
        **OBSERVATION,
        "previous_outcomes": [
            {"index": 0, "action": "move", "status": "rejected", "reason": "blocked"}
        ],
    }
    skipped = execute(first.replacement, 1, blocked, capabilities, limits)
    assert not skipped.succeeded and not skipped.actions
    assert skipped.diagnostics[0].code == "request_limit"
    assert skipped.replacement is first.replacement

    # With no actions submitted, the previous outcome falls out of the next observation.
    retry = execute(skipped.replacement, 2, OBSERVATION, capabilities, limits)
    if excess_bytes:
        assert not retry.succeeded and not retry.actions
        assert retry.diagnostics[0].code == "request_limit"
        assert retry.replacement is first.replacement
    else:
        assert retry.succeeded and retry.replacement.memory_json == "null"


def test_success_retains_bounded_stderr_without_treating_it_as_protocol() -> None:
    result = execute(
        Deployment(
            1,
            software(
                f"import sys; print({VALID_RESPONSE!r}); sys.stderr.buffer.write(b'notice\\xff')"
            ),
        ),
        0,
        OBSERVATION,
        (),
    )
    assert result.succeeded
    assert result.diagnostics[0].code == "stderr"
    assert result.diagnostics[0].message == "notice\ufffd"


def test_process_environment_omits_ambient_secrets_and_cwd_is_disposable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AXIUM_TEST_SECRET", "do not forward")
    monkeypatch.setenv("PYTHONPATH", "/host/private/modules")
    controller = software(
        "import json, os; print(json.dumps({'protocol_version': 5, 'actions': [], "
        "'memory': {'cwd': os.getcwd(), 'env': dict(os.environ)}}))"
    )
    result = execute(Deployment(1, controller), 0, OBSERVATION, ())
    memory = json.loads(result.replacement.memory_json)
    assert result.succeeded
    assert "AXIUM_TEST_SECRET" not in memory["env"]
    assert "PYTHONPATH" not in memory["env"]
    assert memory["env"]["PATH"] == os.defpath
    assert not Path(memory["cwd"]).exists()


@pytest.mark.parametrize("leader_exits", [True, False])
def test_cleanup_stops_descendants_even_after_successful_leader_exit(
    tmp_path: Path, leader_exits: bool
) -> None:
    pidfile = tmp_path / "pids.json"
    heartbeat = tmp_path / "heartbeat"
    child_source = (
        "import time\n"
        f"with open({str(heartbeat)!r}, 'ab', buffering=0) as stream:\n"
        "    for _ in range(1000):\n"
        "        stream.write(b'.')\n"
        "        time.sleep(0.01)\n"
    )
    controller = software(
        "import json, os, subprocess, sys, time\n"
        f"child = subprocess.Popen([sys.executable, '-c', {child_source!r}])\n"
        f"while not os.path.exists({str(heartbeat)!r}): time.sleep(0.005)\n"
        f"with open({str(pidfile)!r}, 'w') as stream: json.dump([os.getpid(), child.pid], stream)\n"
        f"print({VALID_RESPONSE!r}, flush=True)\n" + ("" if leader_exits else "time.sleep(10)\n")
    )
    result = execute(
        Deployment(1, controller), 0, OBSERVATION, (), ExecutionLimits(timeout_seconds=1)
    )
    assert result.succeeded is leader_exits
    if not leader_exits:
        assert result.diagnostics[0].code == "deadline_exceeded"
    leader, _ = json.loads(pidfile.read_text())
    with pytest.raises(ChildProcessError):
        os.waitpid(leader, os.WNOHANG)  # The runtime already reaped its direct child.
    # Verify our known descendant has stopped, without global process inspection
    # or assuming the OS reaper has already collected an orphaned zombie.
    time.sleep(0.05)
    stopped_size = heartbeat.stat().st_size
    assert stopped_size > 0
    time.sleep(0.1)
    assert heartbeat.stat().st_size == stopped_size


@pytest.mark.parametrize("value", [True, 0, -1, 2**53])
def test_entity_identity_requires_positive_safe_integer(value: object) -> None:
    with pytest.raises(ValueError):
        Deployment(cast(int, value), emit(VALID_RESPONSE))


@pytest.mark.parametrize("value", [True, 0, -1, math.inf, math.nan])
def test_deadline_configuration_is_positive_finite_number(value: object) -> None:
    with pytest.raises(ValueError):
        ExecutionLimits(timeout_seconds=cast(float, value))


@pytest.mark.parametrize("value", [True, 0, -1, 1.5])
def test_byte_limit_configuration_is_positive_integer(value: object) -> None:
    for name in ("max_request_bytes", "max_stdout_bytes", "max_stderr_bytes"):
        with pytest.raises(ValueError):
            ExecutionLimits(**{name: cast(int, value)})


@pytest.mark.parametrize("value", [(), ("",), ("bad\0arg",), ["python"]])
def test_command_is_nonempty_immutable_argv(value: object) -> None:
    with pytest.raises(ValueError):
        Software("fixture", "1", cast(tuple[str, ...], value))


def test_identity_version_and_memory_configuration_are_validated() -> None:
    with pytest.raises(ValueError):
        Software("", "1", ("/bin/true",))
    with pytest.raises(ValueError):
        Software("fixture", " ", ("/bin/true",))
    with pytest.raises(ProtocolError):
        Deployment(1, emit(VALID_RESPONSE), "NaN")


def test_invalid_trusted_request_raises_instead_of_reporting_controller_failure() -> None:
    with pytest.raises(ProtocolError):
        execute(Deployment(1, emit(VALID_RESPONSE)), -1, OBSERVATION, ())
