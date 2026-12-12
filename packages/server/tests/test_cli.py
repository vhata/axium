"""Operator-only command parsing and accidental multi-worker guards."""

import json
import sqlite3
from pathlib import Path

import pytest

from axium_persistence.codec import digest
from axium_persistence.identity import implementation_identity
from axium_server.cli import main
from axium_server.ownership import WorldLease


def test_init_then_offline_inspect(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["init", "--data-dir", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "paused"
    assert main(["inspect", "--data-dir", str(tmp_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["developer_diagnostics"] is True
    assert result["committed_tick"] == 0
    assert result["deployments"] == 2
    assert len(result["session_hash"]) == 64
    assert "memory" not in result
    assert result["schema_version"] == 3 and result["epoch"] == 0
    assert result["implementation_fingerprint"] == digest(implementation_identity())[:12]
    assert main(["validate", "--data-dir", str(tmp_path)]) == 0
    validated = json.loads(capsys.readouterr().out)
    for field in ("schema_version", "epoch", "implementation_fingerprint"):
        assert validated[field] == result[field]
    assert main(["init", "--data-dir", str(tmp_path)]) == 1
    assert "initialization requires" in capsys.readouterr().err


@pytest.mark.parametrize("key", ["WEB_CONCURRENCY", "UVICORN_WORKERS", "UVICORN_RELOAD"])
def test_serve_refuses_multiworker_and_reload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], key: str
) -> None:
    monkeypatch.setenv(key, "2")
    assert main(["serve", "--data-dir", str(tmp_path)]) == 1
    assert key in capsys.readouterr().err
    assert not (tmp_path / "world.sqlite3").exists()


def test_bad_initialization_and_missing_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["init", "--data-dir", str(tmp_path / "new"), "--interval", "nan"]) == 1
    assert "interval" in capsys.readouterr().err
    assert not (tmp_path / "new").exists()
    assert main(["inspect", "--data-dir", str(tmp_path)]) == 1
    assert not (tmp_path / "world.sqlite3").exists()
    with pytest.raises(SystemExit):
        main(["init", "--data-dir", str(tmp_path), "--scenario", "unknown"])


def test_serve_rejects_extra_worker_arguments(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["serve", "--data-dir", str(tmp_path), "--workers", "2"])


def test_offline_inspection_reports_active_owner_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["init", "--data-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    with WorldLease(tmp_path):
        assert main(["inspect", "--data-dir", str(tmp_path)]) == 1
    assert "world already has a process owner" in capsys.readouterr().err


@pytest.mark.parametrize("port", ["0", "65536"])
def test_serve_rejects_invalid_port_before_listening(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, port: str
) -> None:
    def unexpected_server(*args: object, **kwargs: object) -> None:
        pytest.fail("invalid port reached the server")

    monkeypatch.setattr("uvicorn.run", unexpected_server)
    assert main(["serve", "--data-dir", str(tmp_path), "--port", port]) == 1
    assert "port must be in [1, 65535]" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["inspect", "validate"])
def test_offline_diagnostics_identify_old_schema(
    tmp_path: Path, command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with sqlite3.connect(tmp_path / "world.sqlite3") as connection:
        connection.execute("PRAGMA user_version = 2")
    assert main([command, "--data-dir", str(tmp_path)]) == 1
    assert "unsupported SQLite schema version 2" in capsys.readouterr().err


def test_identity_mismatch_names_changed_packages_without_file_contents(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert main(["init", "--data-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    changed = implementation_identity()
    assert isinstance(changed, dict)
    sources = changed["sources"]
    assert isinstance(sources, dict)
    del sources["axium_rules/__init__.py"]
    sources["axium_protocol/new.py"] = "new"
    sources["axium_engine/__init__.py"] = "changed"
    changed["python"] = "different build"
    monkeypatch.setattr("axium_persistence.store.implementation_identity", lambda: changed)
    assert main(["inspect", "--data-dir", str(tmp_path)]) == 1
    output = capsys.readouterr()
    assert "Python, axium_engine, axium_protocol, axium_rules" in output.err
    assert ".py" not in output.err and "different build" not in output.err
    assert not output.out


def test_validation_identifies_changed_server(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert main(["init", "--data-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    monkeypatch.setattr("axium_server.player_store._implementation", lambda: "changed")
    assert main(["validate", "--data-dir", str(tmp_path)]) == 1
    assert "axium_server" in capsys.readouterr().err
