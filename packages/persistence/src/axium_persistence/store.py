"""Single-owner SQLite ticks with verified retained history and atomic publication."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import TracebackType
from typing import cast

from axium_engine import Simulation, Snapshot
from axium_persistence.codec import (
    FORMAT_VERSION,
    JSON,
    PersistenceError,
    array,
    canonical,
    decode_deployments,
    decode_events,
    decode_inputs,
    decode_session,
    digest,
    encode_deployments,
    encode_events,
    encode_inputs,
    encode_session,
    hash_session,
    hash_snapshot,
    integer,
    obj,
    parse,
    string,
    validate_session,
    version,
)
from axium_persistence.identity import (
    check_registry,
    decode_pins,
    implementation_identity,
    pin,
    pins_value,
    select_pins,
    software_key,
    verify_pins,
)
from axium_persistence.session import Session, Turn, advance
from axium_protocol import PROTOCOL_VERSION, decode_response
from axium_rules import ActionIntent, PreparedTick, Registry, RulesWorld
from axium_rules.controller import bind_actions
from axium_runtime import Deployment, ExecutionLimits

SCHEMA_VERSION = 1
DEFAULT_LIMITS = ExecutionLimits()


class StaleSession(PersistenceError):
    """Another owner committed; reopen before invoking any further software."""


class RecoveryRequired(PersistenceError):
    """Commit publication is uncertain; close and reopen the database."""


def _connection(path: Path, *, create: bool = False) -> sqlite3.Connection:
    # URI mode=rw prevents accidental creation on recovery typos.
    connection = sqlite3.connect(
        path.resolve().as_uri() + "?mode=rw", uri=True, isolation_level=None
    )
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA synchronous=FULL")
    if create:
        connection.execute("PRAGMA journal_mode=DELETE")
    return connection


def _checkpoint(session: Session, pins: dict[str, JSON]) -> JSON:
    return {
        "version": FORMAT_VERSION,
        "session": encode_session(session),
        "artifacts": pins_value(select_pins(session.deployments, pins)),
    }


def _origin_hash(config: JSON, checkpoint_hash: str) -> str:
    return digest({"version": FORMAT_VERSION, "config": config, "checkpoint_hash": checkpoint_hash})


def _invocations(turn: Turn) -> JSON:
    values: list[JSON] = []
    for entity_id, invocation in turn.invocations:
        values.append(
            {
                "entity_id": entity_id,
                "succeeded": invocation.succeeded,
                "replacement": encode_deployments((invocation.replacement,)),
                "actions": cast(JSON, list(invocation.actions)),
                "diagnostics": [
                    {"code": diagnostic.code, "message": diagnostic.message}
                    for diagnostic in invocation.diagnostics
                ],
            }
        )
    return values


def _check_continuation(
    record: dict[str, JSON],
    before: Session,
    after: Session,
    registry: Registry,
    inputs: PreparedTick,
) -> None:
    starting = decode_deployments(record["starting_deployments"])
    validate_session(replace(before, deployments=starting), registry)
    invocations = array(record["invocations"])
    if len(invocations) != len(starting):
        raise PersistenceError("invocation roster differs from starting deployments")
    replacements = []
    intents: list[ActionIntent] = []
    for deployment, raw in zip(starting, invocations, strict=True):
        invocation = obj(raw, "entity_id succeeded replacement actions diagnostics")
        if (
            integer(invocation["entity_id"], 1) != deployment.entity_id
            or type(invocation["succeeded"]) is not bool
        ):
            raise PersistenceError("invalid invocation identity or success flag")
        replacement = decode_deployments(invocation["replacement"])
        if (
            len(replacement) != 1
            or replacement[0].entity_id != deployment.entity_id
            or replacement[0].software != deployment.software
        ):
            raise PersistenceError("invocation cannot change deployment identity")
        # Reuse protocol validation for proposals and the private replacement
        # memory. This does not invoke software or expose authority to players.
        try:
            response = decode_response(
                canonical(
                    {
                        "protocol_version": PROTOCOL_VERSION,
                        "actions": invocation["actions"],
                        "memory": cast(JSON, json.loads(replacement[0].memory_json)),
                    }
                )
            )
        except ValueError as error:
            raise PersistenceError("invalid invocation response record") from error
        if not invocation["succeeded"] and (response["actions"] or replacement[0] != deployment):
            raise PersistenceError("failed invocation changed memory or proposed actions")
        for diagnostic in array(invocation["diagnostics"]):
            data = obj(diagnostic, "code message")
            if not string(data["code"]):
                raise PersistenceError("empty diagnostic code")
            string(data["message"])
        replacements.append(replacement[0])
        intents.extend(bind_actions(registry, deployment.entity_id, tuple(response["actions"])))
    expected = registry.prepare(before.snapshot.world, tuple(intents))
    if expected != inputs:
        raise PersistenceError("accepted inputs differ from recorded controller proposals")
    survivors = tuple(
        deployment
        for deployment in replacements
        if (entity := after.snapshot.world.data.get_entity(deployment.entity_id)) is not None
        and not any(component.key == "wreckage" for component in entity.components)
    )
    if survivors != after.deployments:
        raise PersistenceError(
            "controller continuation differs from invocation records or lifecycle"
        )


class Store:
    """Trusted session owner; .session is replaced only after durable commit.

    All history is retained. Opening verifies every accepted-input transition
    and every continuation/checkpoint hash from the initial checkpoint, never
    invoking controllers. Database queries are internal developer operations.
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        registry: Registry,
        config: dict[str, JSON],
        session: Session,
        pins: dict[str, JSON],
        head_hash: str,
    ) -> None:
        self._connection = connection
        self._registry = registry
        self._config = config
        self._session = session
        self._pins = pins
        self._head_hash = head_hash
        self._closed = False
        self._needs_recovery = False

    @property
    def session(self) -> Session:
        return self._session

    @classmethod
    def create(
        cls, path: str | Path, session: Session, registry: Registry, *, checkpoint_interval: int = 5
    ) -> Store:
        check_registry(registry)
        integer(checkpoint_interval, 1)
        validate_session(session, registry)
        pins = {
            software_key(deployment.software): pin(deployment.software)
            for deployment in session.deployments
        }
        config: dict[str, JSON] = {
            "version": FORMAT_VERSION,
            "schema_version": SCHEMA_VERSION,
            "ruleset_version": registry.version,
            "protocol_version": PROTOCOL_VERSION,
            "implementation": implementation_identity(),
            "origin_tick": session.snapshot.world.tick,
            "checkpoint_interval": checkpoint_interval,
        }
        initial = _checkpoint(session, pins)
        initial_hash = digest(initial)
        origin_hash = _origin_hash(config, initial_hash)
        target = Path(path)
        # Never replace an existing database, including an empty or corrupt one.
        descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        connection = _connection(target, create=True)
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE metadata (id INTEGER PRIMARY KEY CHECK(id=1), "
                "config TEXT NOT NULL, origin_hash TEXT NOT NULL, "
                "head_tick INTEGER NOT NULL, head_hash TEXT NOT NULL) STRICT"
            )
            connection.execute(
                "CREATE TABLE checkpoints (tick INTEGER PRIMARY KEY, "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            connection.execute(
                "CREATE TABLE journal (tick INTEGER PRIMARY KEY, "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            connection.execute("PRAGMA user_version=1")
            connection.execute(
                "INSERT INTO metadata VALUES (1,?,?,?,?)",
                (canonical(config), origin_hash, session.snapshot.world.tick, origin_hash),
            )
            connection.execute(
                "INSERT INTO checkpoints VALUES (?,?,?)",
                (session.snapshot.world.tick, canonical(initial), initial_hash),
            )
            connection.commit()
        except BaseException:
            connection.rollback()
            connection.close()
            raise
        return cls(connection, registry, config, session, pins, origin_hash)

    @classmethod
    def open(cls, path: str | Path, registry: Registry) -> Store:
        check_registry(registry)
        connection = _connection(Path(path))
        try:
            connection.execute("BEGIN")
            config, session, pins, head_hash = cls._recover(connection, registry)
            connection.commit()
        except BaseException:
            connection.close()
            raise
        return cls(connection, registry, config, session, pins, head_hash)

    @staticmethod
    def _recover(
        connection: sqlite3.Connection, registry: Registry
    ) -> tuple[dict[str, JSON], Session, dict[str, JSON], str]:
        if connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            raise PersistenceError("unsupported SQLite schema version; explicit migration required")
        rows = connection.execute(
            "SELECT config, origin_hash, head_tick, head_hash FROM metadata WHERE id=1"
        ).fetchall()
        if len(rows) != 1:
            raise PersistenceError("missing session metadata")
        config_text, origin_hash, head_tick, head_hash = rows[0]
        config = obj(
            parse(config_text),
            "version schema_version ruleset_version protocol_version "
            "implementation origin_tick checkpoint_interval",
        )
        version(config["version"])
        if (
            integer(config["schema_version"]) != SCHEMA_VERSION
            or integer(config["protocol_version"]) != PROTOCOL_VERSION
            or config["ruleset_version"] != registry.version
        ):
            raise PersistenceError("unsupported schema, protocol or ruleset version")
        if config["implementation"] != implementation_identity():
            raise PersistenceError(
                "implementation identity changed; migration or original installation required"
            )
        origin = integer(config["origin_tick"], 0)
        cadence = integer(config["checkpoint_interval"], 1)
        integer(head_tick, origin)
        checkpoints = {
            tick: (payload, checksum)
            for tick, payload, checksum in connection.execute(
                "SELECT tick,payload,hash FROM checkpoints ORDER BY tick"
            )
        }
        if origin not in checkpoints:
            raise PersistenceError("missing initial checkpoint")
        initial_text, checksum = checkpoints[origin]
        initial = obj(parse(initial_text), "version session artifacts")
        version(initial["version"])
        if digest(initial) != checksum or _origin_hash(config, checksum) != origin_hash:
            raise PersistenceError("initial checkpoint hash mismatch")
        session = decode_session(initial["session"], registry)
        if session.snapshot.world.tick != origin:
            raise PersistenceError("initial checkpoint tick mismatch")
        pins = decode_pins(initial["artifacts"])
        if select_pins(session.deployments, pins) != pins:
            raise PersistenceError("initial artifacts differ from active roster")
        known_pins = dict(pins)
        expected_checkpoints = {origin}
        prior = origin_hash
        for tick, text, checksum in connection.execute(
            "SELECT tick,payload,hash FROM journal ORDER BY tick"
        ):
            if type(tick) is not int or tick != session.snapshot.world.tick + 1:
                raise PersistenceError("journal ticks are not contiguous")
            record = obj(
                parse(text),
                "version tick previous_hash inputs events snapshot_hash session_hash "
                "starting_deployments deployments invocations artifacts checkpoint",
            )
            version(record["version"])
            if (
                integer(record["tick"], 0) != tick
                or record["previous_hash"] != prior
                or digest(record) != checksum
            ):
                raise PersistenceError("journal hash chain mismatch")
            if (
                type(record["checkpoint"]) is not bool
                or (tick - origin) % cadence == 0
                and not record["checkpoint"]
            ):
                raise PersistenceError("required checkpoint cadence violated")
            inputs = decode_inputs(record["inputs"], session.snapshot, registry)
            simulation = Simulation.from_snapshot(
                session.snapshot, ruleset_version=registry.version, transition=registry.transition
            )
            result = simulation.step((inputs,))
            events = decode_events(record["events"], tick)
            if (
                canonical(encode_events(result.events)) != canonical(record["events"])
                or hash_snapshot(simulation.snapshot()) != record["snapshot_hash"]
            ):
                raise PersistenceError("authoritative replay differs from committed history")
            after = Session(
                simulation.snapshot(), decode_deployments(record["deployments"]), events
            )
            validate_session(after, registry)
            if hash_session(after) != record["session_hash"]:
                raise PersistenceError("controller continuation hash mismatch")
            _check_continuation(record, session, after, registry, inputs)
            record_pins = decode_pins(record["artifacts"])
            starting = decode_deployments(record["starting_deployments"])
            if select_pins(starting, record_pins) != record_pins:
                raise PersistenceError("invoked deployments differ from artifact roster")
            for key in known_pins.keys() & record_pins.keys():
                if known_pins[key] != record_pins[key]:
                    raise PersistenceError(
                        "software bytes changed without an explicit identity change"
                    )
            known_pins.update(record_pins)
            pins = select_pins(after.deployments, record_pins)
            session = after
            if record["checkpoint"]:
                expected_checkpoints.add(tick)
                if tick not in checkpoints:
                    raise PersistenceError("missing committed checkpoint")
                text, checkpoint_hash = checkpoints[tick]
                checkpoint = parse(text)
                if digest(checkpoint) != checkpoint_hash or checkpoint_hash != digest(
                    _checkpoint(session, pins)
                ):
                    raise PersistenceError("checkpoint differs from verified history")
            prior = checksum
        if (
            set(checkpoints) != expected_checkpoints
            or session.snapshot.world.tick != head_tick
            or prior != head_hash
        ):
            raise PersistenceError(
                "database head, checkpoint set or retained journal is incomplete"
            )
        return config, session, known_pins, prior

    def _available(self) -> None:
        if self._closed:
            raise PersistenceError("store is closed")
        if self._needs_recovery:
            raise RecoveryRequired("close and reopen after uncertain commit publication")

    def verify_software(self) -> None:
        """Verify active artifact pins without invocation or world mutation."""
        self._available()
        verify_pins(self.session.deployments, self._pins)

    def advance(
        self,
        limits: ExecutionLimits = DEFAULT_LIMITS,
        *,
        deployments: tuple[Deployment, ...] | None = None,
        checkpoint: bool = False,
        fault: Callable[[str], None] | None = None,
    ) -> Turn:
        """Commit one staged tick. Fault callbacks are trusted test hooks.

        before_commit runs after SQL writes but before COMMIT; after_commit
        runs after COMMIT but before replacing .session. Any commit-attempt
        error requires reopening, because publication may be ambiguous.
        """
        self._available()
        if type(checkpoint) is not bool:
            raise ValueError("checkpoint must be boolean")
        connection = self._connection
        commit_attempted = False
        connection.execute("BEGIN IMMEDIATE")
        try:
            current = connection.execute(
                "SELECT head_tick,head_hash FROM metadata WHERE id=1"
            ).fetchone()
            if current != (self.session.snapshot.world.tick, self._head_hash):
                raise StaleSession("session head advanced; reopen before continuing")
            starting = (
                self.session
                if deployments is None
                else replace(
                    self.session,
                    deployments=tuple(sorted(deployments, key=lambda item: item.entity_id)),
                )
            )
            validate_session(starting, self._registry)
            pins = dict(self._pins)
            for deployment in starting.deployments:
                key = software_key(deployment.software)
                if key not in pins:
                    pins[key] = pin(deployment.software)
            pins = select_pins(starting.deployments, pins)
            verify_pins(starting.deployments, pins)
            turn = advance(starting, self._registry, limits)
            validate_session(turn.session, self._registry)
            tick = turn.session.snapshot.world.tick
            cadence = integer(self._config["checkpoint_interval"], 1)
            checkpoint = (
                checkpoint or (tick - integer(self._config["origin_tick"], 0)) % cadence == 0
            )
            record: dict[str, JSON] = {
                "version": FORMAT_VERSION,
                "tick": tick,
                "previous_hash": self._head_hash,
                "inputs": encode_inputs(turn.inputs, self.session.snapshot),
                "events": encode_events(turn.result.events),
                "snapshot_hash": hash_snapshot(turn.session.snapshot),
                "session_hash": hash_session(turn.session),
                "starting_deployments": encode_deployments(starting.deployments),
                "deployments": encode_deployments(turn.session.deployments),
                "invocations": _invocations(turn),
                "artifacts": pins_value(pins),
                "checkpoint": checkpoint,
            }
            # Validate the exact journal representation before any durable write.
            inputs = decode_inputs(record["inputs"], self.session.snapshot, self._registry)
            _check_continuation(record, self.session, turn.session, self._registry, inputs)
            record_hash = digest(record)
            connection.execute(
                "INSERT INTO journal VALUES (?,?,?)", (tick, canonical(record), record_hash)
            )
            next_pins = dict(self._pins)
            next_pins.update(pins)
            if checkpoint:
                payload = _checkpoint(turn.session, next_pins)
                connection.execute(
                    "INSERT INTO checkpoints VALUES (?,?,?)",
                    (tick, canonical(payload), digest(payload)),
                )
            connection.execute(
                "UPDATE metadata SET head_tick=?, head_hash=? WHERE id=1", (tick, record_hash)
            )
            if fault is not None:
                fault("before_commit")
            commit_attempted = True
            connection.commit()
            if fault is not None:
                fault("after_commit")
        except BaseException:
            if commit_attempted:
                self._needs_recovery = True
            try:
                connection.rollback()
            except sqlite3.Error:
                self._needs_recovery = True
            raise
        self._session = turn.session
        self._pins = next_pins
        self._head_hash = record_hash
        return turn

    def replay(self) -> Snapshot[RulesWorld]:
        """Verify all retained authoritative and continuation records, no software."""
        self._available()
        self._connection.execute("BEGIN")
        try:
            _, session, _, _ = self._recover(self._connection, self._registry)
            return session.snapshot
        finally:
            self._connection.rollback()

    def close(self) -> None:
        if not self._closed:
            self._connection.close()
            self._closed = True

    def __enter__(self) -> Store:
        self._available()
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
