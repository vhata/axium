"""Closed migration boundaries and inherited immutable continuity records.

The operator migration adapter verifies the source using its own implementation
and approves the conversion. These checks validate the resulting boundary; they
do not replay or claim to authenticate an earlier implementation's history.
"""

from axium_persistence.codec import (
    JSON,
    PersistenceError,
    array,
    canonical,
    hash_snapshot,
    integer,
    obj,
    parse,
    string,
    version,
)
from axium_persistence.identity import decode_pins, select_pins
from axium_persistence.operations import OperationReceipt, decode_operation
from axium_persistence.session import Session

MIGRATION = "schema2-to-epoch1"
MAX_REVISION = 2**63 - 1


def _hash(value: JSON) -> None:
    text = string(value)
    if len(text) != 64 or any(character not in "0123456789abcdef" for character in text):
        raise PersistenceError("invalid migration digest")


def migration_source(value: JSON, session: Session) -> dict[str, JSON]:
    """Validate the first supported migration's unchanged gameplay boundary."""
    migration = obj(value, "version migration source")
    version(migration["version"])
    if migration["migration"] != MIGRATION:
        raise PersistenceError("unsupported migration boundary")
    source = obj(
        migration["source"],
        "origin_hash head_hash implementation server_implementation revision tick "
        "session_hash snapshot_hash archive_sha256 handoff_hash",
    )
    for name in (
        "origin_hash",
        "head_hash",
        "server_implementation",
        "session_hash",
        "snapshot_hash",
        "archive_sha256",
        "handoff_hash",
    ):
        _hash(source[name])
    identity = obj(source["implementation"], "python implementation sources")
    if not string(identity["python"]) or not string(identity["implementation"]):
        raise PersistenceError("invalid source implementation identity")
    sources = identity["sources"]
    if not isinstance(sources, dict) or not sources:
        raise PersistenceError("invalid source implementation files")
    for filename, checksum in sources.items():
        if not filename or filename.startswith("/") or ".." in filename.split("/"):
            raise PersistenceError("invalid source implementation filename")
        _hash(checksum)
    integer(source["revision"], 0, MAX_REVISION - 1)
    if integer(source["tick"], 0) != session.snapshot.world.tick:
        raise PersistenceError("migration must preserve logical time")
    if source["snapshot_hash"] != hash_snapshot(session.snapshot):
        raise PersistenceError("migration must preserve the complete gameplay snapshot")
    return source


def continuity(
    value: JSON,
    migration: JSON,
    session: Session,
    origin_revision: int,
) -> tuple[dict[str, JSON], dict[str, OperationReceipt]]:
    """Recover historical pins and receipts before replaying the new segment."""
    data = obj(value, "artifacts operations")
    pins = decode_pins(data["artifacts"])
    active = select_pins(session.deployments, pins)
    records = array(data["operations"])
    if migration is None:
        if origin_revision != 0 or pins != active or records:
            raise PersistenceError("fresh origin cannot inherit migration continuity")
        return pins, {}
    source = migration_source(migration, session)
    if origin_revision != integer(source["revision"]) + 1:
        raise PersistenceError("migration origin revision must follow its source")
    receipts: dict[str, OperationReceipt] = {}
    previous_revision = 0
    previous_tick = 0
    for raw in records:
        record = obj(raw, "revision tick operation")
        revision = integer(record["revision"], previous_revision + 1, origin_revision - 1)
        tick = integer(record["tick"], previous_tick, session.snapshot.world.tick)
        receipt = decode_operation(record["operation"], revision, tick)
        if receipt.operation_id in receipts:
            raise PersistenceError("inherited operation ID committed more than once")
        receipts[receipt.operation_id] = receipt
        previous_revision, previous_tick = revision, tick
    return pins, receipts


def detached(value: JSON) -> JSON:
    """Keep caller-owned dictionaries from mutating committed provenance."""
    return parse(canonical(value))
