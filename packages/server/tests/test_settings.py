"""Operational configuration is explicit, durable and fail-closed."""

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from axium_server.settings import (
    SettingsError,
    SettingsStore,
    initialize_settings,
    validate_interval,
)


@pytest.mark.parametrize("value", [0, -1, 0.001, float("nan"), float("inf"), 86401, True])
def test_reject_invalid_interval(value: float) -> None:
    with pytest.raises(ValueError):
        validate_interval(value)


@pytest.mark.parametrize("value", [0.01, 5, 86400])
def test_supported_interval(value: float) -> None:
    assert validate_interval(value) == value


def test_explicit_initialization_and_restart(tmp_path: Path) -> None:
    path = tmp_path / "world.sqlite3"
    with sqlite3.connect(path):
        pass
    initialize_settings(path)
    settings = SettingsStore(path)
    assert settings.value.paused and settings.value.interval == 5
    settings.save(replace(settings.value, interval=12, paused=False, tick_active=True))
    settings.close()
    reopened = SettingsStore(path)
    assert not reopened.value.paused
    assert reopened.value.interval == 12 and reopened.value.tick_active
    reopened.close()
    with pytest.raises(sqlite3.OperationalError):
        initialize_settings(path)


def test_missing_database_or_settings_never_initialized(tmp_path: Path) -> None:
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(sqlite3.OperationalError):
        SettingsStore(path)
    assert not path.exists()
    with sqlite3.connect(path):
        pass
    with pytest.raises(sqlite3.OperationalError):
        SettingsStore(path)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_missing_settings_row_rejected(tmp_path: Path) -> None:
    path = tmp_path / "world.sqlite3"
    with sqlite3.connect(path):
        pass
    initialize_settings(path)
    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM server_settings")
    with pytest.raises(SettingsError):
        SettingsStore(path)
