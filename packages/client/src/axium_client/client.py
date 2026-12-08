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
    ) -> None:
        self._transport = Transport(url, token, timeout=timeout)

    @classmethod
    def from_config(cls, config: Config | None = None) -> Client:
        selected = load_config() if config is None else config
        return cls(selected.url, selected.token, timeout=selected.timeout)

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
        selected_id = uuid.uuid4().hex if entry_id is None else entry_id
        try:
            return self._transport.request(
                "PUT",
                f"/player/backlog/{quote(selected_id, safe='')}",
                {
                    "title": title,
                    "description": description,
                    "status": status,
                    "references": list(references),
                },
            )
        except ClientError as error:
            raise ClientError(
                error.code, error.message, error.status, entry_id=selected_id
            ) from error

    def close_backlog(self, entry_id: str) -> Object:
        """Preserve the fetched note fields and set closed; not a compare-and-swap."""
        current = self.backlog_entry(entry_id)
        title, description, references = (
            current.get("title"),
            current.get("description"),
            current.get("references"),
        )
        if (
            not isinstance(title, str)
            or not isinstance(description, str)
            or not isinstance(references, list)
            or any(not isinstance(item, str) for item in references)
        ):
            raise ClientError("invalid_response", "Backlog response has invalid fields")
        return self.put_backlog(
            title=title,
            description=description,
            status="closed",
            references=tuple(item for item in references if isinstance(item, str)),
            entry_id=entry_id,
        )
