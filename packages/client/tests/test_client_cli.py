"""CLI route selection, JSON output, explicit memory and credential redaction."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from axium_client.cli import main
from axium_client.transport import ClientError, Object, Transport


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, Object | None]]:
    calls: list[tuple[str, str, Object | None]] = []

    def request(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        calls.append((method, path, body))
        return {"ok": True}

    monkeypatch.setattr(Transport, "request", request)
    return calls


@pytest.mark.parametrize(
    ("argv", "method", "path"),
    [
        (["observe"], "GET", "/player/observation"),
        (["targets"], "GET", "/player/targets"),
        (["software", "list"], "GET", "/player/software"),
        (["deployments", "list"], "GET", "/player/deployments"),
        (["backlog", "list"], "GET", "/player/backlog"),
        (["backlog", "show", "note"], "GET", "/player/backlog/note"),
        (["ops", "status"], "GET", "/status"),
        (["ops", "pause"], "POST", "/pause"),
        (["ops", "resume"], "POST", "/resume"),
        (["ops", "step"], "POST", "/step"),
        (["ops", "interval", "0.5"], "PUT", "/interval"),
    ],
)
def test_cli_routes_and_json(
    requests: list[tuple[str, str, Object | None]],
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    method: str,
    path: str,
) -> None:
    assert main(argv) == 0
    assert requests[-1][:2] == (method, path)
    assert json.loads(capsys.readouterr().out) == {"ok": True}


def test_cleartext_remote_url_is_a_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
    requests: list[tuple[str, str, Object | None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("AXIUM_URL", "http://example.invalid")
    assert main(["ops", "status"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "invalid_configuration"
    assert not requests


def test_unreadable_token_file_fails_before_sending(
    tmp_path: Path,
    requests: list[tuple[str, str, Object | None]],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AXIUM_TOKEN", "env-secret")
    missing = tmp_path / "missing"
    assert main(["--token-file", str(missing), "ops", "status"]) == 2
    captured = capsys.readouterr()
    assert not requests and not captured.out
    assert json.loads(captured.err)["error"] == "invalid_configuration"
    assert "env-secret" not in captured.err and str(missing) not in captured.err


def test_install_sends_reset_memory_and_explicit_id(
    requests: list[tuple[str, str, Object | None]],
) -> None:
    argv = [
        "deployments",
        "install",
        "3",
        "--identity",
        "mine",
        "--version",
        "1",
        "--memory-mode",
        "reset",
        "--operation-id",
        "stable",
    ]
    assert main(argv) == 0
    assert requests == [
        (
            "POST",
            "/player/deployments",
            {
                "action": "install",
                "entity_id": 3,
                "identity": "mine",
                "version": "1",
                "memory_mode": "reset",
                "memory": None,
                "operation_id": "stable",
            },
        )
    ]


@pytest.fixture
def notes(monkeypatch: pytest.MonkeyPatch) -> dict[str, Object]:
    records: dict[str, Object] = {}

    def request(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        prefix = "/player/backlog/"
        assert path.startswith(prefix)
        entry_id = path.removeprefix(prefix)
        if method == "GET":
            if entry_id not in records:
                raise ClientError("backlog_not_found", "Note missing", 404)
        else:
            assert method == "PUT" and body is not None
            records[entry_id] = {"entry_id": entry_id, **body}
        return records[entry_id].copy()

    monkeypatch.setattr(Transport, "request", request)
    return records


def test_backlog_update_preserves_omitted_fields(notes: dict[str, Object]) -> None:
    assert (
        main(
            [
                "backlog",
                "create",
                "--entry-id",
                "note",
                "--title",
                "Trip",
                "--description",
                "Returned",
                "--status",
                "closed",
                "--reference",
                "tick:1",
                "--reference",
                "tick:2",
            ]
        )
        == 0
    )
    update = ["backlog", "update", "note"]
    assert main([*update, "--title", "Home"]) == 0
    assert notes["note"] == {
        "entry_id": "note",
        "title": "Home",
        "description": "Returned",
        "status": "closed",
        "references": ["tick:1", "tick:2"],
    }
    assert main([*update, "--description", "", "--reference", "tick:3"]) == 0
    assert notes["note"]["title"] == "Home" and notes["note"]["description"] == ""
    assert notes["note"]["references"] == ["tick:3"]
    assert main([*update, "--clear-references", "--status", "open"]) == 0
    assert notes["note"]["references"] == [] and notes["note"]["status"] == "open"


def test_backlog_create_allows_identical_retry_only(
    notes: dict[str, Object], capsys: pytest.CaptureFixture[str]
) -> None:
    create = ["backlog", "create", "--entry-id", "note", "--title", "Trip"]
    assert main(create) == 0
    initial = notes["note"]
    assert main(create) == 0
    assert notes["note"] is initial  # No second write.
    assert main([*create, "--description", "changed"]) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "backlog_entry_conflict" and error["entry_id"] == "note"
    assert notes["note"] is initial


def test_backlog_update_refuses_missing_note(
    notes: dict[str, Object], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["backlog", "update", "missing", "--title", "Trip"]) == 4
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "backlog_not_found" and error["entry_id"] == "missing"
    assert not notes


def test_generated_id_is_available_before_sending_and_reusable_after_timeout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    note: Object = {}
    announced_id: str | None = None

    def request(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        nonlocal announced_id
        if announced_id is None:
            announced_id = json.loads(capsys.readouterr().err)["entry_id"]
        assert announced_id and path == "/player/backlog/" + announced_id
        if method == "GET":
            if not note:
                raise ClientError("backlog_not_found", "Note missing", 404)
            return note
        assert method == "PUT" and body and not note
        note.update(entry_id=announced_id, **body)
        raise ClientError("connection_failed", "Response lost")

    monkeypatch.setattr(Transport, "request", request)
    create = ["backlog", "create", "--title", "Trip"]
    assert main(create) == 3
    captured = capsys.readouterr()
    assert not captured.out
    assert announced_id and json.loads(captured.err)["entry_id"] == announced_id
    assert main([*create, "--entry-id", announced_id]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == note and not captured.err


def test_server_rejection_preserves_generated_entry_id(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    paths: list[str] = []

    def reject(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        paths.append(path)
        raise ClientError("world_unavailable", "Server rejected the request (HTTP 503)", 503)

    monkeypatch.setattr(Transport, "request", reject)
    assert main(["backlog", "create", "--title", "Trip"]) == 4
    captured = capsys.readouterr()
    assert not captured.out
    announcement, error = map(json.loads, captured.err.splitlines())
    assert announcement == {"entry_id": error["entry_id"]}
    assert error["error"] == "world_unavailable" and error["status"] == 503
    assert error["entry_id"] and paths == ["/player/backlog/" + error["entry_id"]]


@pytest.mark.parametrize("args", [["close", "note"], ["update", "note", "--status", "open"]])
def test_invalid_note_response_stops_write(
    args: list[str],
    requests: list[tuple[str, str, Object | None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The stub returns a JSON object without the fields needed to preserve the note.
    assert main(["backlog", *args]) == 3
    assert requests == [("GET", "/player/backlog/note", None)]
    captured = capsys.readouterr()
    assert not captured.out
    error = json.loads(captured.err)
    assert error["error"] == "invalid_response" and error["status"] is None


def test_publish_and_memory_file(
    tmp_path: Path,
    requests: list[tuple[str, str, Object | None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "controller.py"
    source.write_text("print('hello')\n")
    assert (
        main(
            [
                "software",
                "publish",
                str(source),
                "--identity",
                "mine",
                "--version",
                "1",
                "--memory-schema",
                "v1",
            ]
        )
        == 0
    )
    memory = tmp_path / "memory.json"
    memory.write_text('{"home":1}')
    assert (
        main(
            [
                "deployments",
                "replace",
                "2",
                "--identity",
                "mine",
                "--version",
                "1",
                "--memory-mode",
                "reset",
                "--memory-file",
                str(memory),
                "--operation-id",
                "known",
            ]
        )
        == 0
    )
    body = requests[-1][2]
    assert body is not None and body["memory"] == {"home": 1} and body["operation_id"] == "known"
    assert (
        main(
            [
                "deployments",
                "replace",
                "2",
                "--identity",
                "mine",
                "--version",
                "1",
                "--memory-mode",
                "retain",
                "--memory-file",
                str(memory),
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"] == "invalid_request"


def test_structured_network_error_exposes_retry_identity(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        raise ClientError("connection_failed", "Request could not complete")

    monkeypatch.setattr(Transport, "request", fail)
    assert main(["deployments", "remove", "2", "--operation-id", "retry-id"]) == 3
    result = json.loads(capsys.readouterr().err)
    assert result["operation_id"] == "retry-id"


def test_help_and_explicit_memory_policy(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as result:
        main(["--help"])
    assert result.value.code == 0 and "--token-file" in capsys.readouterr().out
    with pytest.raises(SystemExit) as result:
        main(["deployments", "replace", "2", "--identity", "mine", "--version", "1"])
    assert result.value.code == 2


def test_deep_memory_file_is_structured_invalid_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    memory = tmp_path / "deep.json"
    memory.write_text("[" * 20000 + "]" * 20000)

    def forbidden(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        raise AssertionError("invalid local memory must not make a request")

    monkeypatch.setattr(Transport, "request", forbidden)
    assert (
        main(
            [
                "deployments",
                "replace",
                "1",
                "--identity",
                "mine",
                "--version",
                "1",
                "--memory-mode",
                "reset",
                "--memory-file",
                str(memory),
            ]
        )
        == 2
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"] == "invalid_input"
    assert str(memory) not in captured.err


def test_install_rejects_retain_locally(
    requests: list[tuple[str, str, Object | None]], capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["3", "--identity", "mine", "--version", "1", "--memory-mode", "retain"]
    with pytest.raises(SystemExit) as error:
        main(["deployments", "install", *args])
    assert error.value.code == 2
    assert "reset" in capsys.readouterr().err and not requests
    assert main(["deployments", "replace", *args]) == 0
    assert len(requests) == 1


def test_update_requires_a_change(
    requests: list[tuple[str, str, Object | None]], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["backlog", "update", "note"]) == 2
    assert not requests
    assert json.loads(capsys.readouterr().err)["error"] == "invalid_request"


def test_remote_http_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[str] = []

    def request(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        seen.append(self.url + path)
        return {"ok": True}

    monkeypatch.setattr(Transport, "request", request)
    monkeypatch.delenv("AXIUM_ALLOW_INSECURE_HTTP", raising=False)
    monkeypatch.setenv("AXIUM_TOKEN", "secret-token")
    remote = "http://192.0.2.10:8000"
    assert main(["--url", remote, "ops", "status"]) == 2
    refused = json.loads(capsys.readouterr().err)
    assert refused["error"] == "invalid_configuration" and not seen
    assert "--allow-insecure-http" in refused["message"]
    assert main(["--url", remote, "--allow-insecure-http", "ops", "status"]) == 0
    captured = capsys.readouterr()
    assert seen == [remote + "/status"] and captured.err == ""
    assert "secret-token" not in captured.out


def test_remote_http_environment_setting_reaches_the_cli(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[str] = []

    def request(self: Transport, method: str, path: str, body: Object | None = None) -> Object:
        seen.append(self.url + path)
        return {"ok": True}

    monkeypatch.setattr(Transport, "request", request)
    monkeypatch.setenv("AXIUM_TOKEN", "secret-token")
    monkeypatch.setenv("AXIUM_URL", "http://192.0.2.10:8000")
    monkeypatch.setenv("AXIUM_ALLOW_INSECURE_HTTP", "0")
    assert main(["ops", "status"]) == 2 and not seen
    capsys.readouterr()
    monkeypatch.setenv("AXIUM_ALLOW_INSECURE_HTTP", "1")
    assert main(["ops", "status"]) == 0
    assert seen == ["http://192.0.2.10:8000/status"]
