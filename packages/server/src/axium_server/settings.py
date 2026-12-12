"""Durable operational preferences, serialized by the world owner thread."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path

MIN_INTERVAL = 0.01
MAX_INTERVAL = 86400.0
DEFAULT_INTERVAL = 5.0


class SettingsError(ValueError):
    """Missing or incompatible operational initialization; never recreated."""


def validate_interval(interval: float) -> float:
    if type(interval) not in (int, float) or not math.isfinite(interval):
        raise ValueError("tick interval must be a finite number")
    if not MIN_INTERVAL <= interval <= MAX_INTERVAL:
        raise ValueError(
            f"tick interval must be between {MIN_INTERVAL:g} and {MAX_INTERVAL:g} seconds"
        )
    return float(interval)


@dataclass(frozen=True)
class Settings:
    interval: float
    paused: bool
    tick_active: bool = False


def _connect(database: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"{database.resolve().as_uri()}?mode=rw", uri=True, timeout=5)
    connection.execute("PRAGMA synchronous=FULL")
    return connection


def initialize_settings(
    database: Path, *, interval: float = DEFAULT_INTERVAL, paused: bool = True
) -> None:
    """Explicit initialization only, after Store.create and under WorldLease."""
    interval = validate_interval(interval)
    if type(paused) is not bool:
        raise ValueError("paused must be boolean")
    connection = _connect(database)
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE server_settings (id INTEGER PRIMARY KEY CHECK(id=1), "
                "version INTEGER NOT NULL CHECK(version=1), "
                "interval REAL NOT NULL "
                f"CHECK(interval>={MIN_INTERVAL:g} AND interval<={MAX_INTERVAL:g}), "
                "paused INTEGER NOT NULL CHECK(paused IN (0,1)), "
                "tick_active INTEGER NOT NULL CHECK(tick_active IN (0,1))) STRICT"
            )
            connection.execute(
                "INSERT INTO server_settings VALUES (1,1,?,?,0)", (interval, int(paused))
            )
    finally:
        connection.close()


class SettingsStore:
    """A separate SQLite connection used only by the dedicated owner thread."""

    def __init__(self, database: Path) -> None:
        self._connection = _connect(database)
        try:
            rows = self._connection.execute(
                "SELECT id,version,interval,paused,tick_active FROM server_settings"
            ).fetchall()
            if len(rows) != 1:
                raise SettingsError("expected one operational settings row")
            identity, version, interval, paused, tick_active = rows[0]
            if identity != 1 or version != 1 or paused not in (0, 1) or tick_active not in (0, 1):
                raise SettingsError("unsupported or corrupt operational settings")
            self.value = Settings(validate_interval(interval), bool(paused), bool(tick_active))
        except BaseException:
            self._connection.close()
            raise

    def save(self, value: Settings) -> None:
        interval = validate_interval(value.interval)
        if type(value.paused) is not bool or type(value.tick_active) is not bool:
            raise ValueError("operational flags must be boolean")
        with self._connection:
            cursor = self._connection.execute(
                "UPDATE server_settings SET interval=?,paused=?,tick_active=? WHERE id=1",
                (interval, int(value.paused), int(value.tick_active)),
            )
            if cursor.rowcount != 1:
                raise SettingsError("operational settings disappeared")
        self.value = value

    def close(self) -> None:
        self._connection.close()
