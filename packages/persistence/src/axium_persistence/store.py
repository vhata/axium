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

from axium_engine import Simulation, Snapshot, TickEvent
from axium_persistence.codec import (
    FORMAT_VERSION,
    JSON,
    PersistenceError,
    array,
    canonical,
    check_json,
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
from axium_persistence.epochs import continuity, detached, migration_source
from axium_persistence.identity import (
    changed_components,
    check_registry,
    decode_pins,
    implementation_identity,
    pin,
    pins_value,
    select_pins,
    software_key,
    verify_pins,
)
from axium_persistence.operations import (
    OperationConflict,
    OperationReceipt,
    decode_operation,
)
from axium_persistence.operations import (
    operation_id as validate_operation_id,
)
from axium_persistence.session import Session, Turn, advance
from axium_protocol import PROTOCOL_VERSION, Observation, decode_response
from axium_rules import ActionIntent, PreparedTick, Registry, RulesWorld
from axium_rules.controller import bind_actions
from axium_runtime import Deployment, Diagnostic, ExecutionLimits, Invocation, execute

SCHEMA_VERSION = 3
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


def _checkpoint(session: Session, pins: dict[str, JSON], revision: int) -> dict[str, JSON]:
    return {
        "version": FORMAT_VERSION,
        "revision": revision,
        "session": encode_session(session),
        "artifacts": pins_value(select_pins(session.deployments, pins)),
    }


def _origin_hash(config: JSON, checkpoint_hash: str) -> str:
    return digest({"version": FORMAT_VERSION, "config": config, "checkpoint_hash": checkpoint_hash})


def _execute_for_journal(
    deployment: Deployment,
    tick: int,
    observation: Observation,
    capabilities: tuple[str, ...],
    limits: ExecutionLimits,
) -> Invocation:
    invocation = execute(deployment, tick, observation, capabilities, limits)
    if invocation.actions:
        # Protocol-valid proposals sit two levels deeper in the journal.
        # Check before binding any action or adopting replacement memory.
        try:
            check_json({"invocations": [{"actions": list(invocation.actions)}]})
        except PersistenceError:
            failure = Diagnostic("proposal_limit", "actions exceed the journal nesting limit")
            return Invocation(deployment, (), (failure, *invocation.diagnostics), False)
    return invocation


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
        revision: int,
        operations: dict[str, OperationReceipt],
    ) -> None:
        self._connection = connection
        self._registry = registry
        self._config = config
        self._session = session
        self._pins = pins
        self._head_hash = head_hash
        self._revision = revision
        self._operations = operations
        self._closed = False
        self._needs_recovery = False

    @property
    def session(self) -> Session:
        return self._session

    @property
    def revision(self) -> int:
        """Monotonic committed position, including non-ticking management."""
        return self._revision

    def version_info(self) -> dict[str, JSON]:
        """Short operator diagnostics from verified metadata, never used to accept a world."""
        return {
            "schema_version": self._config["schema_version"],
            "epoch": 0 if self._config["migration"] is None else 1,
            "implementation_fingerprint": digest(self._config["implementation"])[:12],
        }

    @property
    def provenance(self) -> JSON:
        """Privileged migration boundary, or None for an unmigrated origin.

        This records source verification by the migration adapter, not replay
        of the source implementation by this Store.
        """
        return detached(self._config["migration"])

    @property
    def operations(self) -> tuple[OperationReceipt, ...]:
        """Committed public-result receipts in revision order; no journal data."""
        self._available()
        self._check_head()
        return tuple(self._operations.values())

    @classmethod
    def create(
        cls, path: str | Path, session: Session, registry: Registry, *, checkpoint_interval: int = 5
    ) -> Store:
        return cls._create(
            path,
            session,
            registry,
            checkpoint_interval=checkpoint_interval,
            provenance=None,
            historical_pins=[],
            operations=[],
        )

    @classmethod
    def create_migrated(
        cls,
        path: str | Path,
        session: Session,
        registry: Registry,
        *,
        provenance: JSON,
        historical_pins: JSON,
        operations: JSON,
        checkpoint_interval: int = 5,
    ) -> Store:
        """Create a new strict segment from an explicitly verified handoff.

        The trusted migration adapter must approve the source implementation,
        verify its archive and complete civilization, and validate the exact
        conversion. This method preserves and binds the resulting authority
        and inherited continuity without executing historical rules or software.
        """
        if provenance is None:
            raise PersistenceError("migration provenance is required")
        return cls._create(
            path,
            session,
            registry,
            checkpoint_interval=checkpoint_interval,
            provenance=provenance,
            historical_pins=historical_pins,
            operations=operations,
        )

    @classmethod
    def _create(
        cls,
        path: str | Path,
        session: Session,
        registry: Registry,
        *,
        checkpoint_interval: int,
        provenance: JSON,
        historical_pins: JSON,
        operations: JSON,
    ) -> Store:
        check_registry(registry)
        integer(checkpoint_interval, 1)
        validate_session(session, registry)
        provenance = detached(provenance)
        origin_revision = (
            0
            if provenance is None
            else integer(migration_source(provenance, session)["revision"]) + 1
        )
        pins = decode_pins(detached(historical_pins))
        active_pins = {
            software_key(deployment.software): pin(deployment.software)
            for deployment in session.deployments
        }
        for key in pins.keys() & active_pins.keys():
            if pins[key] != active_pins[key]:
                raise PersistenceError("migration changed historical controller artifact bytes")
        pins.update(active_pins)
        inherited: JSON = {"artifacts": pins_value(pins), "operations": detached(operations)}
        pins, receipts = continuity(inherited, provenance, session, origin_revision)
        config: dict[str, JSON] = {
            "version": FORMAT_VERSION,
            "schema_version": SCHEMA_VERSION,
            "ruleset_version": registry.version,
            "protocol_version": PROTOCOL_VERSION,
            "implementation": implementation_identity(),
            "origin_tick": session.snapshot.world.tick,
            "origin_revision": origin_revision,
            "migration": provenance,
            "checkpoint_interval": checkpoint_interval,
        }
        initial = _checkpoint(session, pins, origin_revision)
        initial["continuity"] = inherited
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
                "head_tick INTEGER NOT NULL, head_hash TEXT NOT NULL, "
                "head_revision INTEGER NOT NULL) STRICT"
            )
            connection.execute(
                "CREATE TABLE checkpoints (revision INTEGER PRIMARY KEY, tick INTEGER NOT NULL, "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            connection.execute(
                "CREATE TABLE journal (revision INTEGER PRIMARY KEY, tick INTEGER NOT NULL, "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            connection.execute("PRAGMA user_version=3")
            connection.execute(
                "INSERT INTO metadata VALUES (1,?,?,?,?,?)",
                (
                    canonical(config),
                    origin_hash,
                    session.snapshot.world.tick,
                    origin_hash,
                    origin_revision,
                ),
            )
            connection.execute(
                "INSERT INTO checkpoints VALUES (?,?,?,?)",
                (origin_revision, session.snapshot.world.tick, canonical(initial), initial_hash),
            )
            connection.commit()
        except BaseException:
            connection.rollback()
            connection.close()
            raise
        return cls(
            connection, registry, config, session, pins, origin_hash, origin_revision, receipts
        )

    @classmethod
    def open(
        cls, path: str | Path, registry: Registry, *, _allow_incomplete: bool = False
    ) -> Store:
        check_registry(registry)
        if not _allow_incomplete and os.path.lexists(
            Path(path).resolve().parent / ".upgrade-incomplete"
        ):
            raise PersistenceError("incomplete migration destination; activation is forbidden")
        connection = _connection(Path(path))
        try:
            connection.execute("BEGIN")
            config, session, pins, head_hash, revision, operations = cls._recover(
                connection, registry
            )
            connection.commit()
        except BaseException:
            connection.close()
            raise
        return cls(connection, registry, config, session, pins, head_hash, revision, operations)

    @staticmethod
    def _recover(
        connection: sqlite3.Connection,
        registry: Registry,
        *,
        collect_events: list[TickEvent] | None = None,
    ) -> tuple[dict[str, JSON], Session, dict[str, JSON], str, int, dict[str, OperationReceipt]]:
        schema = connection.execute("PRAGMA user_version").fetchone()[0]
        if schema != SCHEMA_VERSION:
            raise PersistenceError(
                f"unsupported SQLite schema version {schema}; explicit migration required"
            )
        rows = connection.execute(
            "SELECT config, origin_hash, head_tick, head_hash, head_revision "
            "FROM metadata WHERE id=1"
        ).fetchall()
        if len(rows) != 1:
            raise PersistenceError("missing session metadata")
        config_text, origin_hash, head_tick, head_hash, head_revision = rows[0]
        config = obj(
            parse(config_text),
            "version schema_version ruleset_version protocol_version "
            "implementation origin_tick origin_revision migration checkpoint_interval",
        )
        version(config["version"])
        if (
            integer(config["schema_version"]) != SCHEMA_VERSION
            or integer(config["protocol_version"]) != PROTOCOL_VERSION
            or config["ruleset_version"] != registry.version
        ):
            raise PersistenceError("unsupported schema, protocol or ruleset version")
        current = implementation_identity()
        if config["implementation"] != current:
            changes = changed_components(config["implementation"], current)
            raise PersistenceError(
                f"implementation identity changed ({changes}); "
                "migration or original installation required"
            )
        origin = integer(config["origin_tick"], 0)
        origin_revision = integer(config["origin_revision"], 0)
        cadence = integer(config["checkpoint_interval"], 1)
        integer(head_tick, origin)
        integer(head_revision, origin_revision)
        checkpoints = {
            revision: (tick, payload, checksum)
            for revision, tick, payload, checksum in connection.execute(
                "SELECT revision,tick,payload,hash FROM checkpoints ORDER BY revision"
            )
        }
        if origin_revision not in checkpoints:
            raise PersistenceError("missing initial checkpoint")
        initial_tick, initial_text, checksum = checkpoints[origin_revision]
        initial = obj(parse(initial_text), "version revision session artifacts continuity")
        version(initial["version"])
        if integer(initial["revision"], 0) != origin_revision:
            raise PersistenceError("initial revision differs from origin revision")
        if digest(initial) != checksum or _origin_hash(config, checksum) != origin_hash:
            raise PersistenceError("initial checkpoint hash mismatch")
        session = decode_session(initial["session"], registry)
        if initial_tick != origin or session.snapshot.world.tick != origin:
            raise PersistenceError("initial checkpoint tick mismatch")
        pins = decode_pins(initial["artifacts"])
        if select_pins(session.deployments, pins) != pins:
            raise PersistenceError("initial artifacts differ from active roster")
        known_pins, operations = continuity(
            initial["continuity"], config["migration"], session, origin_revision
        )
        if select_pins(session.deployments, known_pins) != pins:
            raise PersistenceError("origin artifact pins differ from inherited bindings")
        expected_checkpoints = {origin_revision}
        prior = origin_hash
        revision = origin_revision
        for row_revision, tick, text, checksum in connection.execute(
            "SELECT revision,tick,payload,hash FROM journal ORDER BY revision"
        ):
            if integer(row_revision, 1) != revision + 1:
                raise PersistenceError("journal revisions are not contiguous")
            record = parse(text)
            if not isinstance(record, dict):
                raise PersistenceError("journal record must be an object")
            kind = record.get("kind")
            if kind == "tick":
                record = obj(
                    record,
                    "version kind revision tick previous_hash inputs events snapshot_hash "
                    "session_hash starting_deployments deployments invocations "
                    "artifacts checkpoint",
                )
            elif kind == "management":
                record = obj(
                    record,
                    "version kind revision tick previous_hash prior_session_hash session_hash "
                    "deployments artifacts operation",
                )
            else:
                raise PersistenceError("unsupported journal operation kind")
            version(record["version"])
            if (
                integer(record["revision"], 1) != row_revision
                or integer(record["tick"], 0) != tick
                or record["previous_hash"] != prior
                or digest(record) != checksum
            ):
                raise PersistenceError("journal hash chain mismatch")
            revision = row_revision
            if kind == "tick":
                if tick != session.snapshot.world.tick + 1:
                    raise PersistenceError("journal ticks are not contiguous")
                if (
                    type(record["checkpoint"]) is not bool
                    or (tick - origin) % cadence == 0
                    and not record["checkpoint"]
                ):
                    raise PersistenceError("required checkpoint cadence violated")
                inputs = decode_inputs(record["inputs"], session.snapshot, registry)
                simulation = Simulation.from_snapshot(
                    session.snapshot,
                    ruleset_version=registry.version,
                    transition=registry.transition,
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
                _check_continuation(record, session, after, registry, inputs)
                starting = decode_deployments(record["starting_deployments"])
                if collect_events is not None:
                    collect_events.extend(events)
            else:
                if tick != session.snapshot.world.tick or record[
                    "prior_session_hash"
                ] != hash_session(session):
                    raise PersistenceError(
                        "management commit changed logical time or starting session"
                    )
                after = replace(session, deployments=decode_deployments(record["deployments"]))
                validate_session(after, registry)
                starting = after.deployments
                receipt = decode_operation(record["operation"], revision, tick)
                if receipt.operation_id in operations:
                    raise PersistenceError("operation ID committed more than once")
                operations[receipt.operation_id] = receipt
            if hash_session(after) != record["session_hash"]:
                raise PersistenceError("controller continuation hash mismatch")
            record_pins = decode_pins(record["artifacts"])
            if select_pins(starting, record_pins) != record_pins:
                raise PersistenceError("deployment roster differs from artifact roster")
            for key in known_pins.keys() & record_pins.keys():
                if known_pins[key] != record_pins[key]:
                    raise PersistenceError(
                        "software bytes changed without an explicit identity change"
                    )
            known_pins.update(record_pins)
            pins = select_pins(after.deployments, record_pins)
            session = after
            if kind == "tick" and record["checkpoint"]:
                expected_checkpoints.add(revision)
                if revision not in checkpoints:
                    raise PersistenceError("missing committed checkpoint")
                checkpoint_tick, text, checkpoint_hash = checkpoints[revision]
                checkpoint = parse(text)
                if (
                    checkpoint_tick != tick
                    or digest(checkpoint) != checkpoint_hash
                    or checkpoint_hash != digest(_checkpoint(session, pins, revision))
                ):
                    raise PersistenceError("checkpoint differs from verified history")
            prior = checksum
        if (
            set(checkpoints) != expected_checkpoints
            or session.snapshot.world.tick != head_tick
            or revision != head_revision
            or prior != head_hash
        ):
            raise PersistenceError(
                "database head, checkpoint set or retained journal is incomplete"
            )
        return config, session, known_pins, prior, revision, operations

    def _check_head(self) -> None:
        current = self._connection.execute(
            "SELECT head_tick,head_hash,head_revision FROM metadata WHERE id=1"
        ).fetchone()
        if current != (self.session.snapshot.world.tick, self._head_hash, self._revision):
            raise StaleSession("session head advanced; reopen before continuing")

    def _deployment_pins(self, deployments: tuple[Deployment, ...]) -> dict[str, JSON]:
        pins = dict(self._pins)
        for deployment in deployments:
            key = software_key(deployment.software)
            if key not in pins:
                pins[key] = pin(deployment.software)
        pins = select_pins(deployments, pins)
        verify_pins(deployments, pins)
        return pins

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
            self._check_head()
            starting = (
                self.session
                if deployments is None
                else replace(
                    self.session,
                    deployments=tuple(sorted(deployments, key=lambda item: item.entity_id)),
                )
            )
            validate_session(starting, self._registry)
            pins = self._deployment_pins(starting.deployments)
            turn = advance(starting, self._registry, limits, execute_fn=_execute_for_journal)
            validate_session(turn.session, self._registry)
            tick = turn.session.snapshot.world.tick
            revision = self._revision + 1
            cadence = integer(self._config["checkpoint_interval"], 1)
            checkpoint = (
                checkpoint or (tick - integer(self._config["origin_tick"], 0)) % cadence == 0
            )
            record: dict[str, JSON] = {
                "version": FORMAT_VERSION,
                "kind": "tick",
                "revision": revision,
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
            next_pins = dict(self._pins)
            next_pins.update(pins)
            record_hash = self._write_record(
                record, turn.session if checkpoint else None, next_pins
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
        self._revision = revision
        return turn

    def _write_record(
        self, record: dict[str, JSON], checkpoint: Session | None, pins: dict[str, JSON]
    ) -> str:
        """Shared SQL boundary for tick and non-ticking management records."""
        revision, tick = integer(record["revision"], 1), integer(record["tick"], 0)
        record_hash = digest(record)
        self._connection.execute(
            "INSERT INTO journal VALUES (?,?,?,?)", (revision, tick, canonical(record), record_hash)
        )
        if checkpoint is not None:
            payload = _checkpoint(checkpoint, pins, revision)
            self._connection.execute(
                "INSERT INTO checkpoints VALUES (?,?,?,?)",
                (revision, tick, canonical(payload), digest(payload)),
            )
        self._connection.execute(
            "UPDATE metadata SET head_tick=?, head_hash=?, head_revision=? WHERE id=1",
            (tick, record_hash, revision),
        )
        return record_hash

    def operation(self, operation_id: str, request_json: str) -> OperationReceipt | None:
        """Look up a committed result before checking current deployment eligibility."""
        self._available()
        self._check_head()
        return self._operation(operation_id, request_json)

    def _operation(self, identity: str, request_json: str) -> OperationReceipt | None:
        identity = validate_operation_id(identity)
        request_hash = digest(parse(request_json))
        previous = self._operations.get(identity)
        if previous is not None and previous.request_hash != request_hash:
            raise OperationConflict("operation ID already names a different request")
        return previous

    def manage(
        self,
        operation_id: str,
        request_json: str,
        deployments: tuple[Deployment, ...],
        result_json: str,
        *,
        fault: Callable[[str], None] | None = None,
    ) -> OperationReceipt:
        """Durably replace deployments/memories without advancing logical time.

        Trusted callers authorize the replacement and provide canonical public
        request/result JSON. Duplicate requests return the original receipt,
        before examining the supplied roster or current artifact availability.
        A reused ID with a different request fails. As with advance, uncertain
        commits require reopening; lookup then determines whether it committed.
        """
        self._available()
        connection = self._connection
        commit_attempted = False
        connection.execute("BEGIN IMMEDIATE")
        try:
            self._check_head()
            previous = self._operation(operation_id, request_json)
            if previous is not None:
                connection.rollback()
                return previous
            after = replace(
                self.session,
                deployments=tuple(sorted(deployments, key=lambda item: item.entity_id)),
            )
            validate_session(after, self._registry)
            pins = self._deployment_pins(after.deployments)
            revision = self._revision + 1
            tick = self.session.snapshot.world.tick
            operation: JSON = {
                "id": operation_id,
                "request": parse(request_json),
                "request_hash": digest(parse(request_json)),
                "result": parse(result_json),
            }
            receipt = decode_operation(operation, revision, tick)
            record: dict[str, JSON] = {
                "version": FORMAT_VERSION,
                "kind": "management",
                "revision": revision,
                "tick": tick,
                "previous_hash": self._head_hash,
                "prior_session_hash": hash_session(self.session),
                "session_hash": hash_session(after),
                "deployments": encode_deployments(after.deployments),
                "artifacts": pins_value(pins),
                "operation": operation,
            }
            next_pins = dict(self._pins)
            next_pins.update(pins)
            record_hash = self._write_record(record, None, next_pins)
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
        self._session = after
        self._pins = next_pins
        self._head_hash = record_hash
        self._revision = revision
        self._operations[operation_id] = receipt
        return receipt

    def committed_events(self) -> tuple[TickEvent, ...]:
        """Trusted provenance only: verify this segment and return its events.

        This deliberately reuses origin-to-head recovery and can be expensive.
        A server may call it on startup, then track newly committed Turn events.
        An upgraded segment does not replay source events; its migration adapter
        must carry any derived authority, such as manufactured ownership.
        Never forward this authoritative history as a player observation.
        """
        self._available()
        events: list[TickEvent] = []
        self._connection.execute("BEGIN")
        try:
            self._check_head()
            self._recover(self._connection, self._registry, collect_events=events)
            return tuple(events)
        finally:
            self._connection.rollback()

    def replay(self) -> Snapshot[RulesWorld]:
        """Verify all retained authoritative and continuation records, no software."""
        self._available()
        self._connection.execute("BEGIN")
        try:
            _, session, _, _, _, _ = self._recover(self._connection, self._registry)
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
