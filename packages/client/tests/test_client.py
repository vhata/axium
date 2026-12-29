"""SDK requests through real stdlib HTTP, without importing server authority."""

from __future__ import annotations

import base64
import http.client
import json
import subprocess
import sys
import threading
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest

from axium_client import Client, ClientError, Config, load_config
from axium_client.cli import main
from axium_client.transport import Object, Transport


@dataclass
class Endpoint:
    url: str = ""
    response: bytes = b'{"ok":true}'
    status: int = 200
    headers: dict[str, str] = field(default_factory=dict)
    requests: list[tuple[str, str, Object | None, str | None]] = field(default_factory=list)


@contextmanager
def serve() -> Iterator[Endpoint]:
    state = Endpoint()

    class Handler(BaseHTTPRequestHandler):
        def handle_request(self) -> None:
            payload = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            body = cast(Object, json.loads(payload)) if payload else None
            state.requests.append(
                (self.command, self.path, body, self.headers.get("Authorization"))
            )
            self.send_response(state.status)
            self.send_header("Content-Type", "application/json")
            headers = {"Content-Length": str(len(state.response)), **state.headers}
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(state.response)

        do_GET = do_POST = do_PUT = handle_request

        def log_message(self, format: str, *args: object) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        state.url = f"http://127.0.0.1:{server.server_port}"
        worker = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01))
        worker.start()
        try:
            yield state
        finally:
            server.shutdown()
            worker.join(timeout=5)
            assert not worker.is_alive()


@pytest.fixture
def endpoint() -> Iterator[Endpoint]:
    with serve() as server:
        yield server


def test_proxy_never_receives_management_token(
    endpoint: Endpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    with serve() as proxy:
        monkeypatch.setenv("http_proxy", proxy.url)
        # Exercise a machine with no loopback exception, regardless of host settings.
        monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
        Client(endpoint.url, "secret-token").status()
        assert not proxy.requests
        assert endpoint.requests == [("GET", "/status", None, "Bearer secret-token")]


def test_home_only_and_catalog_requests(endpoint: Endpoint) -> None:
    client = Client(endpoint.url, "secret-token")
    assert client.observation() == {"ok": True}
    client.targets()
    client.software()
    client.deployments()
    client.backlog()
    assert [request[1] for request in endpoint.requests] == [
        "/player/observation",
        "/player/targets",
        "/player/software",
        "/player/deployments",
        "/player/backlog",
    ]
    assert all(request[3] == "Bearer secret-token" for request in endpoint.requests)


def test_publishing_preserves_exact_bytes(endpoint: Endpoint) -> None:
    source = '# café\r\nprint("hello")\n'.encode()
    Client(endpoint.url, "test-token").publish("test", "1", source, memory_schema="memory-v1")
    method, path, body, _ = endpoint.requests[-1]
    assert (method, path) == ("POST", "/player/software")
    assert body is not None
    assert body["identity"] == "test" and body["memory_schema"] == "memory-v1"
    encoded = body["source_base64"]
    assert isinstance(encoded, str) and base64.b64decode(encoded) == source


def test_explicit_memory_and_operation_identity(endpoint: Endpoint) -> None:
    client = Client(endpoint.url, "test-token")
    client.deploy(
        "install",
        3,
        identity="test",
        version="1",
        memory_mode="reset",
        memory={"home": 1},
        operation_id="stable",
    )
    body = endpoint.requests[-1][2]
    assert body is not None and body["memory"] == {"home": 1} and body["operation_id"] == "stable"
    client.deploy("replace", 3, identity="test", version="2", memory_mode="retain")
    body = endpoint.requests[-1][2]
    assert body is not None and "memory" not in body and len(str(body["operation_id"])) == 32
    client.deploy("remove", 3, memory_mode="reset")
    body = endpoint.requests[-1][2]
    assert body is not None and set(body) == {"operation_id", "action", "entity_id", "memory_mode"}
    with pytest.raises(ClientError, match="Retain"):
        client.deploy("replace", 3, memory_mode="retain", memory={})
    with pytest.raises(ClientError, match="Remove"):
        client.deploy("remove", 3, memory_mode="retain")
    assert len(endpoint.requests) == 3


def test_deployment_error_retains_retry_id_without_sensitive_error_body(endpoint: Endpoint) -> None:
    endpoint.status = 409
    endpoint.response = b'{"error":"target_unavailable","trace":"private-state","token":"secret"}'
    with pytest.raises(ClientError) as failure:
        Client(endpoint.url, "test-token").deploy(
            "remove", 32, memory_mode="reset", operation_id="retry-this"
        )
    error = failure.value
    assert error.code == "target_unavailable" and error.status == 409
    assert error.operation_id == "retry-this"
    assert "private-state" not in json.dumps(error.as_dict())
    assert "secret" not in json.dumps(error.as_dict())
    assert len(endpoint.requests) == 1


def test_redirects_are_not_followed_or_retried(endpoint: Endpoint) -> None:
    endpoint.status = 307
    endpoint.headers["Location"] = "http://example.invalid/steal-token"
    endpoint.response = b"redirect"
    with pytest.raises(ClientError) as failure:
        Client(endpoint.url, "secret-token").step()
    assert failure.value.status == 307 and failure.value.code == "http_error"
    assert len(endpoint.requests) == 1


@pytest.mark.parametrize("status", [200, 409])
@pytest.mark.parametrize("interruption", ["timeout", "truncated"])
def test_interrupted_body_is_a_connection_failure(
    endpoint: Endpoint, status: int, interruption: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    endpoint.status = status
    endpoint.response = b'{"error":"deployment_exists"}'
    if interruption == "timeout":

        def stalled(response: http.client.HTTPResponse) -> bytes:
            raise TimeoutError("body stalled")

        monkeypatch.setattr(http.client.HTTPResponse, "read", stalled)
    else:
        # Even a complete JSON object is unusable when the HTTP body ends early.
        endpoint.headers["Content-Length"] = str(len(endpoint.response) + 1)
    with pytest.raises(ClientError) as failure:
        Client(endpoint.url, "test-token").deploy(
            "remove", 2, memory_mode="reset", operation_id="retry-id"
        )
    assert failure.value.code == "connection_failed"
    assert failure.value.status is None
    assert failure.value.operation_id == "retry-id"
    assert len(endpoint.requests) == 1


def test_cli_preserves_unicode_with_ascii_stdout(endpoint: Endpoint) -> None:
    endpoint.response = '{"title":"café"}'.encode()
    result = subprocess.run(
        [sys.executable, "-m", "axium_client", "--url", endpoint.url, "backlog", "show", "note"],
        env={"PYTHONIOENCODING": "ascii", "AXIUM_TOKEN": "test-token"},
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0 and not result.stderr
    assert json.loads(result.stdout) == {"title": "café"}
    assert len(endpoint.requests) == 1


@pytest.mark.parametrize(
    "payload",
    [
        b"[]",
        b"not json",
        b'{"incomplete":',
        b'{"tick":NaN}',
        b'{"tick":Infinity}',
        b'{"value":"\\ud800"}',
        b"[" * 2000 + b"]" * 2000,
        b'{"value":"\xff"}',
    ],
)
def test_malformed_success_is_an_explicit_protocol_error(
    endpoint: Endpoint, payload: bytes
) -> None:
    endpoint.response = payload
    with pytest.raises(ClientError) as failure:
        Client(endpoint.url, "test-token").status()
    assert failure.value.code == "invalid_response"


def test_notes_and_operator_controls(endpoint: Endpoint) -> None:
    client = Client(endpoint.url, "test-token")
    client.put_backlog(
        title="Return policy",
        description="Observed failure",
        references=("software:mine@1",),
        entry_id="note-1",
    )
    assert endpoint.requests[-1][:2] == ("PUT", "/player/backlog/note-1")
    endpoint.response = (
        b'{"entry_id":"note-1","title":"Return policy","description":"Observed failure",'
        b'"references":["software:mine@1"],"status":"open"}'
    )
    client.close_backlog("note-1")
    body = endpoint.requests[-1][2]
    assert (
        body is not None
        and body["status"] == "closed"
        and body["references"] == ["software:mine@1"]
    )
    for command in (client.status, client.pause, client.resume, client.step):
        command()
    client.set_interval(5)
    assert endpoint.requests[-1][:3] == ("PUT", "/interval", {"seconds": 5})
    assert endpoint.requests[-2][:3] == ("POST", "/step", {})


def test_token_configuration_precedence_and_redaction(tmp_path: Path) -> None:
    token_file = tmp_path / "credential"
    token_file.write_text("from-file\n")
    config = load_config(
        environment={
            "AXIUM_TOKEN": "from-env",
            "AXIUM_TOKEN_FILE": str(token_file),
            "AXIUM_URL": "http://localhost:1234",
        }
    )
    assert config.token == "from-file" and config.url == "http://localhost:1234"
    assert "from-file" not in repr(config)
    assert load_config(environment={"AXIUM_TOKEN": "from-env"}).token == "from-env"
    with pytest.raises(ClientError, match="Cannot read"):
        load_config(token_file=tmp_path / "missing")
    with pytest.raises(ClientError, match="Token"):
        load_config(environment={"AXIUM_TOKEN": "bad\ntoken"})


@pytest.mark.parametrize(
    "url",
    [
        "file:///tmp/db",
        "http://user:secret@localhost",
        "http://localhost?a=1",
        "http://localhost#fragment",
        "http://localhost:invalid",
        "http://localhost/café",
        "http://[",
    ],
)
def test_invalid_configuration_precedes_network(url: str) -> None:
    with pytest.raises(ClientError) as failure:
        Client(url)
    assert failure.value.code == "invalid_configuration"


@pytest.mark.parametrize(
    "host",
    [
        "example.invalid",
        "localhost.example.invalid",
        "127.0.0.1.example.invalid",
        "192.0.2.1",
        "0.0.0.0",
        "[2001:db8::1]",
        "[::ffff:192.0.2.1]",
        "[::1%25zone]",
    ],
)
def test_remote_or_ambiguous_http_address_rejected_before_connecting(host: str) -> None:
    with pytest.raises(ClientError, match="HTTPS") as failure:
        Client(f"http://{host}:8000", "secret-token")
    assert failure.value.code == "invalid_configuration"


@pytest.mark.parametrize(
    "url",
    [
        "http://LOCALHOST:8000",
        "http://127.0.0.2:8000",
        "http://[::1]:8000",
        "https://example.invalid/axium",
    ],
)
def test_allowed_server_addresses(url: str) -> None:
    assert load_config(url=url, environment={}).url == url


def test_nonfinite_request_does_not_send(endpoint: Endpoint) -> None:
    with pytest.raises(ClientError) as failure:
        Client(endpoint.url, "test-token").set_interval(float("nan"))
    assert failure.value.code == "invalid_request" and not endpoint.requests


def test_missing_token_rejected_before_sending(
    endpoint: Endpoint, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("AXIUM_TOKEN", raising=False)
    monkeypatch.delenv("AXIUM_TOKEN_FILE", raising=False)
    assert main(["--url", endpoint.url, "ops", "status"]) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "invalid_configuration"
    assert "AXIUM_TOKEN_FILE" in error["message"] and "AXIUM_TOKEN" in error["message"].split()
    with pytest.raises(ClientError, match="AXIUM_TOKEN_FILE"):
        Client(endpoint.url).step()
    assert not endpoint.requests


def test_only_public_reads_allow_no_token(endpoint: Endpoint) -> None:
    transport = Transport(endpoint.url, None)
    for path in ("/livez", "/readyz", "/openapi.json"):
        assert transport.request("GET", path) == {"ok": True}
        assert endpoint.requests[-1] == ("GET", path, None, None)
    with pytest.raises(ClientError, match="AXIUM_TOKEN_FILE"):
        transport.request("POST", "/livez")
    assert len(endpoint.requests) == 3


def test_create_never_treats_an_unknown_route_as_a_missing_note(endpoint: Endpoint) -> None:
    endpoint.status = 404
    endpoint.response = b'{"error":"not_found"}'
    with pytest.raises(ClientError) as failure:
        Client(endpoint.url, "test-token").create_backlog("note", title="Trip")
    assert failure.value.code == "not_found" and failure.value.entry_id == "note"
    assert endpoint.requests == [("GET", "/player/backlog/note", None, "Bearer test-token")]


REMOTE_HTTP = "http://192.0.2.10:8000"


def test_remote_http_rejection_names_the_opt_in() -> None:
    with pytest.raises(ClientError, match="--allow-insecure-http") as failure:
        load_config(url=REMOTE_HTTP, environment={})
    assert failure.value.code == "invalid_configuration"
    assert "AXIUM_ALLOW_INSECURE_HTTP" in failure.value.message


def test_remote_http_needs_an_explicit_opt_in() -> None:
    config = load_config(url=REMOTE_HTTP, allow_insecure_http=True, environment={})
    assert config.url == REMOTE_HTTP and config.allow_insecure_http
    assert load_config(environment={"AXIUM_URL": REMOTE_HTTP, "AXIUM_ALLOW_INSECURE_HTTP": "1"}).url
    assert not load_config(environment={"AXIUM_ALLOW_INSECURE_HTTP": "0"}).allow_insecure_http
    assert not load_config(environment={}).allow_insecure_http
    for value in ("0", ""):
        with pytest.raises(ClientError, match="HTTPS"):
            load_config(environment={"AXIUM_URL": REMOTE_HTTP, "AXIUM_ALLOW_INSECURE_HTTP": value})
    with pytest.raises(ClientError, match="AXIUM_ALLOW_INSECURE_HTTP") as failure:
        load_config(environment={"AXIUM_ALLOW_INSECURE_HTTP": "yes"})
    assert failure.value.code == "invalid_configuration"
    # The explicit argument wins over the environment in both directions.
    with pytest.raises(ClientError, match="HTTPS"):
        load_config(
            url=REMOTE_HTTP,
            allow_insecure_http=False,
            environment={"AXIUM_ALLOW_INSECURE_HTTP": "1"},
        )


def test_opt_in_keeps_the_other_url_rules() -> None:
    for url in ("http://user:pw@192.0.2.10:8000", "ftp://192.0.2.10", "http://192.0.2.10/?q=1"):
        with pytest.raises(ClientError) as failure:
            Client(url, "secret-token", allow_insecure_http=True)
        assert failure.value.code == "invalid_configuration"


def test_opted_in_client_sends_to_a_non_loopback_http_address(
    endpoint: Endpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 0.0.0.0 is not a loopback literal, but connecting to it reaches this host.
    url = endpoint.url.replace("127.0.0.1", "0.0.0.0")
    assert url != endpoint.url
    with pytest.raises(ClientError, match="HTTPS"):
        Client(url, "secret-token")
    assert not endpoint.requests
    with serve() as proxy:
        monkeypatch.setenv("http_proxy", proxy.url)
        monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
        config = load_config(
            url=url, allow_insecure_http=True, environment={"AXIUM_TOKEN": "t0ken"}
        )
        assert Client.from_config(config).status() == {"ok": True}
        assert not proxy.requests
    assert endpoint.requests == [("GET", "/status", None, "Bearer t0ken")]


def test_hand_built_config_and_transport_default_to_refusing_remote_http() -> None:
    with pytest.raises(ClientError, match="HTTPS"):
        Client.from_config(Config(REMOTE_HTTP, "secret-token"))
    with pytest.raises(ClientError, match="HTTPS"):
        Transport(REMOTE_HTTP, "secret-token")
    assert Client(REMOTE_HTTP, "secret-token", allow_insecure_http=True)


@pytest.mark.parametrize("value", ["0", "1", "no", 1, None])
def test_opt_in_must_be_a_real_boolean(value: object) -> None:
    with pytest.raises(ClientError) as failure:
        Client(REMOTE_HTTP, "secret-token", allow_insecure_http=value)  # type: ignore[arg-type]
    assert failure.value.code == "invalid_configuration"
    if value is not None:
        with pytest.raises(ClientError):
            load_config(url=REMOTE_HTTP, allow_insecure_http=value, environment={})  # type: ignore[arg-type]


def test_invalid_environment_setting_is_rejected_even_with_the_argument() -> None:
    with pytest.raises(ClientError, match="AXIUM_ALLOW_INSECURE_HTTP"):
        load_config(
            url=REMOTE_HTTP,
            allow_insecure_http=True,
            environment={"AXIUM_ALLOW_INSECURE_HTTP": "yes"},
        )
