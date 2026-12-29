"""Standard-library HTTP transport with explicit errors and no mutation retries."""

from __future__ import annotations

import http.client
import ipaddress
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import IO, Never, cast

type JSON = None | bool | int | float | str | list[JSON] | dict[str, JSON]
type Object = dict[str, JSON]


@dataclass
class ClientError(Exception):
    """A predictable failure; never includes a token, source body or host traceback."""

    code: str
    message: str
    status: int | None = None
    operation_id: str | None = None
    entry_id: str | None = None

    def __str__(self) -> str:
        return self.message

    def as_dict(self) -> Object:
        result: Object = {"error": self.code, "message": self.message, "status": self.status}
        if self.operation_id is not None:
            result["operation_id"] = self.operation_id
        if self.entry_id is not None:
            result["entry_id"] = self.entry_id
        return result


def _loopback_authority(authority: str) -> bool:
    # Check the entire authority before urllib can unquote the host. Only
    # localhost and unambiguous IP literals qualify, never DNS aliases.
    match = re.fullmatch(r"(localhost|[0-9.]+|\[[0-9a-f:.]+\])(?::[0-9]+)?", authority.lower())
    if not match:
        return False
    host = match[1]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def _safe_url(value: str, *, allow_insecure_http: bool = False) -> str:
    if type(allow_insecure_http) is not bool:
        # A truthy string such as "0" must never switch the protection off.
        raise ClientError("invalid_configuration", "allow_insecure_http must be True or False")
    try:
        parsed = urllib.parse.urlsplit(value)
    except ValueError as error:
        raise ClientError("invalid_configuration", "URL is invalid") from error
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or any(not 33 <= ord(character) <= 126 for character in value)
    ):
        raise ClientError(
            "invalid_configuration",
            "URL must be ASCII HTTP(S), without credentials or query; encode non-ASCII paths",
        )
    try:
        _ = parsed.port
    except ValueError as error:
        raise ClientError("invalid_configuration", "URL has an invalid port") from error
    if (
        parsed.scheme == "http"
        and not allow_insecure_http
        and not _loopback_authority(parsed.netloc)
    ):
        # Plain HTTP shows the management token to anyone on the network path.
        raise ClientError(
            "invalid_configuration",
            "Use HTTPS unless connecting to localhost or a loopback IP. To send the "
            "management token unencrypted over a network you trust, pass "
            "--allow-insecure-http or set AXIUM_ALLOW_INSECURE_HTTP=1 "
            "(in the SDK, allow_insecure_http=True)",
        )
    return value.rstrip("/")


def _safe_token(value: str | None) -> str | None:
    if value is None:
        return None
    if not value or any(not 33 <= ord(character) <= 126 for character in value):
        raise ClientError(
            "invalid_configuration", "Token must be nonempty printable ASCII without whitespace"
        )
    return value


def _reject_nonfinite(value: str) -> Never:
    raise ValueError("nonfinite JSON number")


def _read_json(stream: IO[bytes]) -> object:
    value: object = json.load(stream, parse_constant=_reject_nonfinite)
    # JSON escapes can represent isolated surrogates even when transport bytes
    # are UTF-8. Reject values that cannot be rendered as Unicode JSON safely.
    json.dumps(value, allow_nan=False, ensure_ascii=False).encode("utf-8")
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        # Redirects can repeat requests or forward credentials to another host.
        return None


class Transport:
    def __init__(
        self,
        url: str,
        token: str | None,
        *,
        timeout: float = 30.0,
        allow_insecure_http: bool = False,
    ) -> None:
        self.url = _safe_url(url, allow_insecure_http=allow_insecure_http)
        self._token = _safe_token(token)
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
            raise ClientError("invalid_configuration", "Timeout must be a positive finite number")
        self.timeout = float(timeout)
        # An environment proxy could receive the management token even on loopback.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def request(self, method: str, path: str, body: Object | None = None) -> Object:
        if not path.startswith("/") or path.startswith("//"):
            raise ClientError(
                "invalid_request", "Request path must be relative to the configured server"
            )
        headers = {"Accept": "application/json"}
        if self._token is not None:
            headers["Authorization"] = f"Bearer {self._token}"
        elif method != "GET" or path not in ("/livez", "/readyz", "/openapi.json"):
            raise ClientError(
                "invalid_configuration",
                "Set AXIUM_TOKEN_FILE or AXIUM_TOKEN before contacting the server",
            )
        try:
            payload = None if body is None else json.dumps(body, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, UnicodeError, RecursionError) as error:
            raise ClientError(
                "invalid_request", "Request must contain finite JSON values"
            ) from error
        if payload is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.url + path, data=payload, headers=headers, method=method
        )
        try:
            return self._read_response(request)
        except (OSError, http.client.HTTPException) as error:
            # Both success and error bodies can be interrupted after the headers arrive.
            raise ClientError(
                "connection_failed",
                "Could not complete the request; inspect status before repeating a mutation",
            ) from error

    def _read_response(self, request: urllib.request.Request) -> Object:
        try:
            response = self._opener.open(request, timeout=self.timeout)
        except urllib.error.HTTPError as error:
            with error:
                try:
                    problem = _read_json(error)
                except (ValueError, RecursionError):
                    problem = None
            code = problem.get("error") if isinstance(problem, dict) else None
            if not isinstance(code, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", code):
                code = "http_error"
            raise ClientError(
                code, f"Server rejected the request (HTTP {error.code})", error.code
            ) from None
        try:
            with response:
                result = _read_json(response)
        except (ValueError, RecursionError) as error:
            raise ClientError(
                "invalid_response", "Server returned an unreadable JSON response"
            ) from error
        if not isinstance(result, dict):
            raise ClientError("invalid_response", "Server response must be a JSON object")
        return cast(Object, result)
