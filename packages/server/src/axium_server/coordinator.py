"""One local owner thread serializes controller execution, storage and commands."""

from __future__ import annotations

import logging
import math
import sqlite3
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TypedDict, Unpack

from axium_persistence import PersistenceError, SoftwareUnavailable, StaleSession, Store
from axium_rules.combat import make_registry
from axium_server.models import Command, OperationError, State, Status
from axium_server.ownership import InvalidWorldPath, WorldInUse, WorldLease
from axium_server.settings import SettingsError, SettingsStore, validate_interval

_LOG = logging.getLogger(__name__)
_MAX_PENDING = 128


def next_deadline(previous: float, now: float, interval: float) -> float:
    """Keep cadence, skipping every opportunity at or before completion."""
    slots = max(1, math.floor((now - previous) / interval) + 1)
    candidate = previous + slots * interval
    if candidate <= now:
        candidate += interval
    return candidate


@dataclass(frozen=True)
class _Request:
    command: Command
    interval: float | None
    future: Future[Status]


class _Changes(TypedDict, total=False):
    state: State
    committed_tick: int | None
    tick_interval: float | None
    tick_in_progress: bool
    error_code: str | None
    recovery_required: bool


class Coordinator:
    """The sole production owner of one durable world.

    start returns immediately; status remains initializing until recovery
    completes. All command futures complete at a committed boundary. stop
    blocks until the in-flight operation finishes and resources are closed;
    callers must keep it off an HTTP event loop. Failed owners never retry
    controller execution: recover the head, latch failure, then await stop.
    """

    def __init__(self, data_dir: Path, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._data_dir = data_dir.resolve()
        self._database = self._data_dir / "world.sqlite3"
        self._clock = clock
        self._condition = threading.Condition()
        self._status = Status()
        self._queue: deque[_Request] = deque()
        self._thread: threading.Thread | None = None
        self._stop_requested = False
        # Only _run and its callees access these values, on the owner thread.
        self._store: Store | None = None
        self._settings: SettingsStore | None = None
        self._deadline: float | None = None

    def start(self) -> None:
        with self._condition:
            if self._thread is not None or self._stop_requested:
                raise RuntimeError("coordinator cannot be restarted; create a new owner")
            self._thread = threading.Thread(target=self._run, name="axium-world", daemon=False)
            self._thread.start()

    def status(self) -> Status:
        with self._condition:
            return self._status

    def submit(self, command: Command, *, interval: float | None = None) -> Future[Status]:
        future: Future[Status] = Future()
        with self._condition:
            if self._stop_requested or not self._status.ready:
                future.set_exception(OperationError("world_unavailable", 503))
            elif len(self._queue) >= _MAX_PENDING:
                future.set_exception(OperationError("command_queue_full", 503))
            else:
                self._queue.append(_Request(command, interval, future))
                self._condition.notify_all()
        return future

    def stop(self) -> None:
        with self._condition:
            self._stop_requested = True
            self._status = replace(self._status, state="stopping")
            self._reject_pending()
            self._condition.notify_all()
            thread = self._thread
        if thread is not None:
            thread.join()
        self._publish(state="stopped")

    def _publish(self, **changes: Unpack[_Changes]) -> None:
        with self._condition:
            if (state := changes.get("state")) is not None:
                changes["state"] = (
                    "stopping" if self._stop_requested and state != "stopped" else state
                )
            self._status = replace(self._status, **changes)
            self._condition.notify_all()

    def _reject_pending(self) -> None:
        while self._queue:
            future = self._queue.popleft().future
            if future.set_running_or_notify_cancel():
                future.set_exception(OperationError("world_unavailable", 503))

    def _run(self) -> None:
        try:
            with WorldLease(self._data_dir):
                try:
                    try:
                        self._open()
                    except BaseException as error:
                        self._fail(error)
                    self._loop()
                finally:
                    self._close()
        except BaseException as error:
            # In particular, never touch settings after losing ownership.
            _LOG.exception("World ownership or initialization failed")
            self._publish(state="failed", error_code=_error_code(error), recovery_required=True)
        finally:
            self._close()
            with self._condition:
                self._reject_pending()
            if self._stop_requested:
                self._publish(state="stopped", tick_in_progress=False)

    def _open(self) -> None:
        self._store = Store.open(self._database, make_registry())
        self._publish(committed_tick=self._store.session.snapshot.world.tick)
        self._settings = SettingsStore(self._database)
        self._store.verify_software()
        value = self._settings.value
        if value.tick_active:
            _LOG.warning("Recovered an interrupted tick; world is paused for operator resume")
            value = replace(value, paused=True, tick_active=False)
            self._settings.save(value)
        self._deadline = None if value.paused else self._clock() + value.interval
        self._publish(state="paused" if value.paused else "running", tick_interval=value.interval)

    def _loop(self) -> None:
        while True:
            request: _Request | None = None
            with self._condition:
                while True:
                    if self._stop_requested:
                        return
                    if self._queue:
                        request = self._queue.popleft()
                        break
                    if self._status.state == "running" and self._deadline is not None:
                        delay = self._deadline - self._clock()
                        if delay <= 0:
                            break
                        self._condition.wait(timeout=delay)
                    else:
                        self._condition.wait()
            if request is not None:
                if not request.future.set_running_or_notify_cancel():
                    continue
                try:
                    result = self._command(request.command, request.interval)
                except OperationError as error:
                    request.future.set_exception(error)
                except BaseException as error:
                    self._fail(error)
                    request.future.set_exception(OperationError("world_failed", 503))
                else:
                    request.future.set_result(result)
            else:
                self._tick()

    def _command(self, command: Command, interval: float | None) -> Status:
        if not self.status().ready:
            raise OperationError("world_unavailable", 503)
        assert self._settings is not None and self._store is not None
        settings = self._settings.value
        if command == "pause":
            if not settings.paused:
                self._settings.save(replace(settings, paused=True))
                self._deadline = None
                self._publish(state="paused")
        elif command == "resume":
            self._store.verify_software()
            if settings.paused:
                self._settings.save(replace(settings, paused=False))
                self._deadline = self._clock() + settings.interval
                self._publish(state="running")
        elif command == "step":
            if not settings.paused:
                raise OperationError("world_not_paused")
            if not self._tick():
                raise OperationError("world_unavailable", 503)
            if self.status().recovery_required:
                raise OperationError("world_failed", 503)
        elif command == "interval":
            try:
                if interval is None:
                    raise ValueError("missing interval")
                validated = validate_interval(interval)
            except ValueError as error:
                raise OperationError("invalid_interval", 422) from error
            if validated != settings.interval:
                self._settings.save(replace(settings, interval=validated))
                if not settings.paused:
                    self._deadline = self._clock() + validated
                self._publish(tick_interval=validated)
        else:
            raise OperationError("unknown_command", 422)
        return self.status()

    def _tick(self) -> bool:
        with self._condition:
            if self._stop_requested:
                return False
            self._publish(tick_in_progress=True)
        assert self._settings is not None and self._store is not None
        try:
            settings = self._settings.value
            self._settings.save(replace(settings, tick_active=True))
            self._store.advance()
            tick = self._store.session.snapshot.world.tick
            # If clearing this marker fails, recovery sees a possibly committed
            # tick and pauses. It never repeats it based on elapsed wall time.
            self._settings.save(replace(settings, tick_active=False))
            self._publish(committed_tick=tick, tick_in_progress=False)
            if self._deadline is not None:
                self._deadline = next_deadline(self._deadline, self._clock(), settings.interval)
        except BaseException as error:
            self._fail(error)
        return True

    def _fail(self, error: BaseException) -> None:
        _LOG.error("World operation failed", exc_info=(type(error), error, error.__traceback__))
        self._deadline = None
        self._publish(
            state="failed",
            error_code=_error_code(error),
            recovery_required=True,
            committed_tick=None,
            tick_in_progress=False,
        )
        # Every failure conservatively discards the owner, including ambiguous
        # commit or post-commit publication failures. Recovery never runs code.
        self._close()
        try:
            self._store = Store.open(self._database, make_registry())
            self._publish(committed_tick=self._store.session.snapshot.world.tick)
            self._settings = SettingsStore(self._database)
            value = replace(self._settings.value, paused=True, tick_active=False)
            self._settings.save(value)
            self._publish(tick_interval=value.interval)
        except BaseException:
            _LOG.exception("Durable head or pause latch could not be recovered")
            # The previous value was committed but may no longer be the head.
            self._publish(committed_tick=None)
        with self._condition:
            self._reject_pending()

    def _close(self) -> None:
        for resource in (self._store, self._settings):
            if resource is not None:
                try:
                    resource.close()
                except BaseException:
                    _LOG.exception("World resource close failed")
        self._store = None
        self._settings = None


def _error_code(error: BaseException) -> str:
    if isinstance(error, WorldInUse):
        return "world_in_use"
    if isinstance(error, SoftwareUnavailable):
        return "software_unavailable"
    if isinstance(error, StaleSession):
        return "stale_owner"
    if isinstance(error, (SettingsError, InvalidWorldPath)):
        return "invalid_initialization"
    if isinstance(error, FileNotFoundError):
        return "initialization_required"
    if isinstance(error, (PersistenceError, sqlite3.Error)):
        return "persistence_failure"
    return "transition_failure"
