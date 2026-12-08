"""Durable idempotency receipts containing only caller-supplied public results."""

import re
from dataclasses import dataclass

from axium_persistence.codec import JSON, PersistenceError, canonical, digest, obj, string


class OperationConflict(PersistenceError):
    """An operation ID was already committed with a different request."""


def operation_id(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value) is None:
        raise PersistenceError("operation ID must be 1..128 ASCII identifier characters")
    return value


@dataclass(frozen=True)
class OperationReceipt:
    """Immutable committed response, independent of the current entity state.

    result_json is canonical JSON supplied by trusted management code. It
    must already be safe for its client; no software command or host path is
    automatically included in this value.
    """

    operation_id: str
    request_hash: str
    revision: int
    committed_tick: int
    result_json: str


def decode_operation(value: JSON, revision: int, tick: int) -> OperationReceipt:
    record = obj(value, "id request request_hash result")
    identity = operation_id(string(record["id"]))
    request_hash = string(record["request_hash"])
    if request_hash != digest(record["request"]):
        raise PersistenceError("operation request hash mismatch")
    return OperationReceipt(identity, request_hash, revision, tick, canonical(record["result"]))
