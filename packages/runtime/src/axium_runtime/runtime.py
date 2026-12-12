"""A fresh POSIX subprocess and bounded JSON exchange for each invocation."""

import math
import os
import selectors
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from typing import IO

from axium_protocol import (
    PROTOCOL_VERSION,
    Action,
    Observation,
    ProtocolError,
    Request,
    decode_json,
    decode_response,
    encode_json,
    encode_request,
)


@dataclass(frozen=True)
class Software:
    """Caller-supplied provenance and argv, not a verified build identity."""

    identity: str
    version: str
    command: tuple[str, ...]

    def __post_init__(self) -> None:
        for label, value in (("identity", self.identity), ("version", self.version)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"software {label} must be a nonempty string")
        if not isinstance(self.command, tuple) or not self.command:
            raise ValueError("software command must be a nonempty tuple")
        if any(not isinstance(arg, str) or not arg or "\0" in arg for arg in self.command):
            raise ValueError("software command arguments must be nonempty strings without NUL")


@dataclass(frozen=True)
class Deployment:
    """One entity's immutable instance memory, serialized to prevent aliasing."""

    entity_id: int
    software: Software
    memory_json: str = "null"

    def __post_init__(self) -> None:
        if type(self.entity_id) is not int or not 0 < self.entity_id <= 2**53 - 1:
            raise ValueError("entity_id must be a positive JSON-safe integer")
        if not isinstance(self.software, Software):
            raise ValueError("software must be a Software definition")
        if not isinstance(self.memory_json, str):
            raise ValueError("memory_json must be JSON text")
        object.__setattr__(self, "memory_json", encode_json(decode_json(self.memory_json)))


@dataclass(frozen=True)
class ExecutionLimits:
    """Operational byte/deadline bounds, outside the logical simulation clock."""

    timeout_seconds: float = 1.0
    max_request_bytes: int = 1_048_576
    max_stdout_bytes: int = 1_048_576
    max_stderr_bytes: int = 65_536

    def __post_init__(self) -> None:
        timeout = self.timeout_seconds
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, int | float)
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout_seconds must be finite and positive")
        for value in (self.max_request_bytes, self.max_stdout_bytes, self.max_stderr_bytes):
            if type(value) is not int or value <= 0:
                raise ValueError("byte limits must be positive integers")


@dataclass(frozen=True)
class Diagnostic:
    """Runtime or controller information, separate from authoritative events."""

    code: str
    message: str


@dataclass(frozen=True)
class Invocation:
    """A provisional result; only the caller can commit replacement memory."""

    replacement: Deployment
    actions: tuple[Action, ...]
    diagnostics: tuple[Diagnostic, ...]
    succeeded: bool


@dataclass(frozen=True)
class _Exchange:
    stdout: bytes
    stderr: bytes
    returncode: int | None
    failure: Diagnostic | None


_DEFAULT_LIMITS = ExecutionLimits()


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS can return EPERM when the leader is already a zombie.
        # Popen.kill polls first and still stops a live child before wait.
        process.kill()


def _exchange(
    process: subprocess.Popen[bytes], request: bytes, limits: ExecutionLimits, deadline: float
) -> _Exchange:
    """Drain bounded output while writing; always terminate and reap the child."""
    assert process.stdin is not None and process.stdout is not None and process.stderr is not None
    streams = (process.stdin, process.stdout, process.stderr)
    stdout = bytearray()
    stderr = bytearray()
    offset = 0
    returncode = None
    failure = None
    group_stopped = False
    with selectors.DefaultSelector() as selector:

        def close(stream: IO[bytes]) -> None:
            selector.unregister(stream)
            stream.close()

        try:
            for stream, events in (
                (process.stdin, selectors.EVENT_WRITE),
                (process.stdout, selectors.EVENT_READ),
                (process.stderr, selectors.EVENT_READ),
            ):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, events)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    failure = Diagnostic(
                        "deadline_exceeded", "controller execution deadline exceeded"
                    )
                    break
                returncode = process.poll()
                if returncode is not None and not group_stopped:
                    # Descendants may retain pipes after the leader exits. Stop
                    # its group immediately, then drain already-written output.
                    _kill_group(process)
                    group_stopped = True
                    if not process.stdin.closed:
                        close(process.stdin)
                if returncode is not None and not selector.get_map():
                    break
                for key, _ in selector.select(min(remaining, 0.01)):
                    ready = key.fileobj
                    if ready is process.stdin:
                        try:
                            offset += os.write(
                                process.stdin.fileno(), request[offset : offset + 65_536]
                            )
                        except BrokenPipeError:
                            close(process.stdin)
                        except BlockingIOError:
                            continue
                        else:
                            if offset == len(request):
                                close(process.stdin)
                    else:
                        output, limit = (
                            (stdout, limits.max_stdout_bytes)
                            if ready is process.stdout
                            else (stderr, limits.max_stderr_bytes)
                        )
                        try:
                            chunk = os.read(key.fd, min(65_536, limit - len(output) + 1))
                        except BlockingIOError:
                            continue
                        if not chunk:
                            close(process.stdout if ready is process.stdout else process.stderr)
                        elif len(output) + len(chunk) > limit:
                            output.extend(chunk[: limit - len(output)])
                            name = "stdout" if ready is process.stdout else "stderr"
                            failure = Diagnostic(
                                "output_limit", f"controller {name} exceeded its byte limit"
                            )
                            break
                        else:
                            output.extend(chunk)
                if failure is not None:
                    break
        finally:
            if not group_stopped:
                _kill_group(process)
            process.wait()
            for stream in streams:
                stream.close()
    return _Exchange(bytes(stdout), bytes(stderr), returncode, failure)


def execute(
    deployment: Deployment,
    tick: int,
    observation: Observation,
    capabilities: tuple[str, ...],
    limits: ExecutionLimits = _DEFAULT_LIMITS,
) -> Invocation:
    """Invoke trusted software; return proposed actions and provisional memory.

    Successful memory applies even when the authority later rejects actions,
    but the caller must discard it if the simulation tick fails. Failed
    invocations retain the old deployment and propose no actions. Configuration
    and invalid requests raise; controller/process failures return diagnostics.

    Supported on POSIX (macOS/Linux). A disposable working directory and minimal
    environment reduce accidental coupling, but do not isolate files, network,
    CPU, or descendants which escape the process group. Process-group cleanup
    is best effort; deadlines cannot bound uninterruptible OS process creation
    or cleanup.
    """
    if os.name != "posix":
        raise NotImplementedError("controller subprocess execution requires POSIX")
    request: Request = {
        "protocol_version": PROTOCOL_VERSION,
        "tick": tick,
        "entity_id": deployment.entity_id,
        "observation": observation,
        "capabilities": list(capabilities),
        "memory": decode_json(deployment.memory_json),
    }
    encoded = encode_request(request)
    if len(encoded) > limits.max_request_bytes:
        return Invocation(
            deployment,
            (),
            (Diagnostic("request_limit", "controller request exceeded its byte limit"),),
            False,
        )
    deadline = time.monotonic() + limits.timeout_seconds
    directory = tempfile.TemporaryDirectory(prefix="axium-controller-")
    cleanup_failure = None
    try:
        try:
            process = subprocess.Popen(
                deployment.software.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=directory.name,
                env={"PATH": os.defpath},
                shell=False,
                start_new_session=True,
                bufsize=0,
            )
        except OSError as error:
            return Invocation(deployment, (), (Diagnostic("launch_failed", str(error)),), False)
        exchange = _exchange(process, encoded, limits, deadline)
    finally:
        try:
            directory.cleanup()
        except OSError as error:
            # An escaped descendant may still be writing in this directory.
            cleanup_failure = Diagnostic("cleanup_failed", str(error))
    diagnostics = (
        (Diagnostic("stderr", exchange.stderr.decode("utf-8", errors="replace")),)
        if exchange.stderr
        else ()
    )
    failure = exchange.failure or cleanup_failure
    if failure is None and exchange.returncode != 0:
        failure = Diagnostic("crashed", f"controller exited with status {exchange.returncode}")
    if failure is not None:
        return Invocation(deployment, (), (failure, *diagnostics), False)
    try:
        response = decode_response(exchange.stdout)
    except ProtocolError as error:
        return Invocation(
            deployment, (), (Diagnostic("malformed_output", str(error)), *diagnostics), False
        )
    replacement = Deployment(
        deployment.entity_id, deployment.software, encode_json(response["memory"])
    )
    messages = tuple(
        Diagnostic("controller_message", message) for message in response.get("diagnostics", [])
    )
    return Invocation(replacement, tuple(response["actions"]), (*diagnostics, *messages), True)
