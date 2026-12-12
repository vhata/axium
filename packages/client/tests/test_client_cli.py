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


@pytest.mark.parametrize("args", [["create", "--entry-id", "note"], ["update", "note"]])
def test_backlog_write_uses_the_supplied_id_and_all_references(
    args: list[str], requests: list[tuple[str, str, Object | None]]
) -> None:
    argv = [
        "backlog",
        *args,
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
    assert main(argv) == 0
    assert requests == [
        (
            "PUT",
            "/player/backlog/note",
            {
                "title": "Trip",
                "description": "Returned",
                "status": "closed",
                "references": ["tick:1", "tick:2"],
            },
        )
    ]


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
    error = json.loads(captured.err)
    assert error["error"] == "world_unavailable" and error["status"] == 503
    assert error["entry_id"] and paths == ["/player/backlog/" + error["entry_id"]]


def test_invalid_note_response_stops_close_before_writing(
    requests: list[tuple[str, str, Object | None]], capsys: pytest.CaptureFixture[str]
) -> None:
    # The stub returns a JSON object without the fields needed to preserve the note.
    assert main(["backlog", "close", "note"]) == 3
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
