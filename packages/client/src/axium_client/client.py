"""Small player-facing SDK. Every mutation is explicit and sent only once."""

from __future__ import annotations

import base64
import uuid
from typing import Literal
from urllib.parse import quote

from axium_client.config import Config, load_config
from axium_client.transport import JSON, ClientError, Object, Transport


class Client:
    def __init__(
        self,
        url: str = "http://127.0.0.1:8000",
        token: str | None = None,
        *,
        timeout: float = 30.0,
        allow_insecure_http: bool = False,
    ) -> None:
        self._transport = Transport(
            url, token, timeout=timeout, allow_insecure_http=allow_insecure_http
        )

    @classmethod
    def from_config(cls, config: Config | None = None) -> Client:
        selected = load_config() if config is None else config
        return cls(
            selected.url,
            selected.token,
            timeout=selected.timeout,
            allow_insecure_http=selected.allow_insecure_http,
        )

    def status(self) -> Object:
        return self._transport.request("GET", "/status")

    def pause(self) -> Object:
        return self._transport.request("POST", "/pause", {})

    def resume(self) -> Object:
        return self._transport.request("POST", "/resume", {})

    def step(self) -> Object:
        """One non-idempotent tick. A transport failure must not be blindly retried."""
        return self._transport.request("POST", "/step", {})

    def set_interval(self, seconds: float) -> Object:
        return self._transport.request("PUT", "/interval", {"seconds": seconds})

    def observation(self) -> Object:
        """Current permitted home knowledge; there is no arbitrary entity lookup."""
        return self._transport.request("GET", "/player/observation")

    def targets(self) -> Object:
        return self._transport.request("GET", "/player/targets")

    def software(self) -> Object:
        return self._transport.request("GET", "/player/software")

    def publish(self, identity: str, version: str, source: bytes, *, memory_schema: str) -> Object:
        """Publish exact UTF-8 standalone Python bytes, never a host filesystem path."""
        return self._transport.request(
            "POST",
            "/player/software",
            {
                "identity": identity,
                "version": version,
                "memory_schema": memory_schema,
                "source_base64": base64.b64encode(source).decode("ascii"),
            },
        )

    def deployments(self) -> Object:
        """Administrative receipts, not a live status query for remote units."""
        return self._transport.request("GET", "/player/deployments")

    def deploy(
        self,
        action: Literal["install", "replace", "remove"],
        entity_id: int,
        *,
        identity: str | None = None,
        version: str | None = None,
        memory_mode: Literal["reset", "retain"],
        memory: JSON = None,
        operation_id: str | None = None,
    ) -> Object:
        """Use one stable operation ID to retry an unchanged deployment request.

        Reset defaults to null memory. Retain never reads private memory into
        this process and rejects a non-null replacement value locally.
        """
        if memory_mode == "retain" and memory is not None:
            raise ClientError("invalid_request", "Retain cannot include replacement memory")
        if action == "remove" and (
            memory_mode != "reset"
            or identity is not None
            or version is not None
            or memory is not None
        ):
            raise ClientError("invalid_request", "Remove requires reset and no software or memory")
        selected_id = uuid.uuid4().hex if operation_id is None else operation_id
        body: Object = {
            "operation_id": selected_id,
            "action": action,
            "entity_id": entity_id,
            "memory_mode": memory_mode,
        }
        if identity is not None:
            body["identity"] = identity
        if version is not None:
            body["version"] = version
        if action != "remove" and memory_mode == "reset":
            body["memory"] = memory
        try:
            return self._transport.request("POST", "/player/deployments", body)
        except ClientError as error:
            raise ClientError(
                error.code, error.message, error.status, operation_id=selected_id
            ) from error

    def backlog(self) -> Object:
        return self._transport.request("GET", "/player/backlog")

    def backlog_entry(self, entry_id: str) -> Object:
        return self._transport.request("GET", f"/player/backlog/{quote(entry_id, safe='')}")

    def put_backlog(
        self,
        *,
        title: str,
        description: str = "",
        status: Literal["open", "closed"] = "open",
        references: tuple[str, ...] = (),
        entry_id: str | None = None,
    ) -> Object:
        """Write a full note, replacing any existing content at this ID."""
        selected_id = uuid.uuid4().hex if entry_id is None else entry_id
        return self._write_note(selected_id, _note_fields(title, description, status, references))

    def _write_note(self, entry_id: str, fields: Object) -> Object:
        try:
            return self._transport.request(
                "PUT", f"/player/backlog/{quote(entry_id, safe='')}", fields
            )
        except ClientError as error:
            raise ClientError(error.code, error.message, error.status, entry_id=entry_id) from error

    def _editable_note(self, entry_id: str) -> Object:
        try:
            current = self.backlog_entry(entry_id)
        except ClientError as error:
            raise ClientError(error.code, error.message, error.status, entry_id=entry_id) from error
        references = current.get("references")
        if (
            current.get("entry_id") != entry_id
            or not isinstance(current.get("title"), str)
            or not isinstance(current.get("description"), str)
            or current.get("status") not in ("open", "closed")
            or not isinstance(references, list)
            or any(not isinstance(item, str) for item in references)
        ):
            raise ClientError(
                "invalid_response", "Backlog response has invalid fields", entry_id=entry_id
            )
        return current

    def create_backlog(
        self,
        entry_id: str,
        *,
        title: str,
        description: str = "",
        status: Literal["open", "closed"] = "open",
        references: tuple[str, ...] = (),
    ) -> Object:
        """Accept an identical retry, refusing a different note found at this ID."""
        fields = _note_fields(title, description, status, references)
        try:
            current = self._editable_note(entry_id)
        except ClientError as error:
            if error.status != 404 or error.code != "backlog_not_found":
                raise
        else:
            if all(current[key] == value for key, value in fields.items()):
                return current
            raise ClientError(
                "backlog_entry_conflict",
                "A different note already uses this ID. Choose another ID or update that note.",
                entry_id=entry_id,
            )
        return self._write_note(entry_id, fields)

    def update_backlog(
        self,
        entry_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        status: Literal["open", "closed"] | None = None,
        references: tuple[str, ...] | None = None,
    ) -> Object:
        """Merge fields into the fetched note. A concurrent write can still be lost."""
        fields = _note_fields(title, description, status, references)
        if all(value is None for value in fields.values()):
            raise ClientError("invalid_request", "Specify at least one field", entry_id=entry_id)
        current = self._editable_note(entry_id)
        merged = {key: current[key] if value is None else value for key, value in fields.items()}
        return self._write_note(entry_id, merged)

    def close_backlog(self, entry_id: str) -> Object:
        return self.update_backlog(entry_id, status="closed")


def _note_fields(
    title: str | None,
    description: str | None,
    status: Literal["open", "closed"] | None,
    references: tuple[str, ...] | None,
) -> Object:
    """Only these fields are writable. None means omitted on update."""
    return {
        "title": title,
        "description": description,
        "status": status,
        "references": list(references) if references is not None else None,
    }
