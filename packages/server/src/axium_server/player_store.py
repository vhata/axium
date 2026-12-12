"""Owner-thread catalog/backlog storage and immutable standalone Python artifacts."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import stat
import sys
import tempfile
from pathlib import Path

from axium_persistence import Session, SoftwareUnavailable
from axium_runtime import Software
from axium_server.auth import read_token
from axium_server.models import OperationError
from axium_server.player_models import (
    BacklogEntry,
    BacklogRequest,
    InitialInstallation,
    PublishRequest,
    SoftwareInfo,
)
from axium_server.settings import SettingsError


def _json(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _implementation() -> str:
    root = Path(__file__).parent
    return _digest(
        _json(
            {
                p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(root.rglob("*.py"))
            }
        )
    )


def _connect(database: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)
    connection.execute("PRAGMA synchronous=FULL")
    return connection


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def initialize_player(data_dir: Path, session: Session, *, home_entity_id: int = 1) -> None:
    """Explicit initialization under the world lease, never called on serve."""
    database = data_dir / "world.sqlite3"
    connection = _connect(database)
    try:
        origin = connection.execute("SELECT origin_hash FROM metadata WHERE id=1").fetchone()[0]
        config = _json(
            {
                "version": 1,
                "origin_hash": origin,
                "implementation": _implementation(),
                "home_entity_id": home_entity_id,
                "owned": [d.entity_id for d in session.deployments],
                "initial": [
                    {
                        "entity_id": d.entity_id,
                        "identity": d.software.identity,
                        "version": d.software.version,
                    }
                    for d in session.deployments
                ],
            }
        )
        with connection:
            connection.execute(
                "CREATE TABLE player_config (id INTEGER PRIMARY KEY CHECK(id=1), "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            connection.execute(
                "INSERT INTO player_config VALUES (1,?,?)", (config, _digest(config))
            )
            connection.execute(
                "CREATE TABLE player_software (identity TEXT NOT NULL, "
                "version TEXT NOT NULL, sha256 TEXT NOT NULL, memory_schema TEXT NOT NULL, "
                "filename TEXT NOT NULL, hash TEXT NOT NULL, PRIMARY KEY(identity,version)) STRICT"
            )
            connection.execute(
                "CREATE TABLE player_backlog (entry_id TEXT PRIMARY KEY, "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            for deployment in session.deployments:
                software = deployment.software
                script = Path(software.command[3])
                # Initial files are copied by explicit scenario initialization.
                if script.parent != data_dir / "artifacts":
                    raise SettingsError("initial software must be managed artifacts")
                row = (
                    software.identity,
                    software.version,
                    hashlib.sha256(script.read_bytes()).hexdigest(),
                    software.identity + "-v1",
                    script.name,
                )
                connection.execute(
                    "INSERT OR IGNORE INTO player_software VALUES (?,?,?,?,?,?)",
                    (*row, _digest(_json(row))),
                )
        token = data_dir / "management.token"
        fd = os.open(token, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(secrets.token_urlsafe(32) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        _sync_directory(data_dir)
    finally:
        connection.close()


def verify_deployment_paths(data_dir: Path, session: Session) -> None:
    """Reject copies still pointing at another world's controller files.

    Only active deployments need local paths. An upgrade retains the
    original historical bindings as evidence alongside its new paths.
    """
    artifacts = data_dir.resolve() / "artifacts"
    for deployment in session.deployments:
        command = deployment.software.command
        if len(command) < 4:
            raise SoftwareUnavailable("invalid managed controller command")
        script = Path(command[3])
        if script.parent != artifacts:
            raise SoftwareUnavailable(
                f"recorded controller path {script} is outside {artifacts}. "
                "Restore the world to its original data directory."
            )
        executable = Path(command[0])
        if not executable.is_file():
            raise SoftwareUnavailable(
                f"controller executable is missing: {executable}. "
                "Restore the original installation at its recorded path."
            )


class PlayerStore:
    """Non-simulation metadata. Connection never leaves the production owner."""

    def __init__(self, data_dir: Path) -> None:
        self._artifacts = data_dir / "artifacts"
        self._connection = _connect(data_dir / "world.sqlite3")
        try:
            read_token(data_dir)
            rows = self._connection.execute("SELECT payload,hash FROM player_config").fetchall()
            if len(rows) != 1 or _digest(rows[0][0]) != rows[0][1]:
                raise SettingsError("invalid player initialization")
            config = json.loads(rows[0][0])
            origin = self._connection.execute(
                "SELECT origin_hash FROM metadata WHERE id=1"
            ).fetchone()[0]
            if (
                set(config)
                != {
                    "version",
                    "origin_hash",
                    "implementation",
                    "home_entity_id",
                    "owned",
                    "initial",
                }
                or config["version"] != 1
                or config["origin_hash"] != origin
            ):
                raise SettingsError("incompatible player initialization")
            if config["implementation"] != _implementation():
                raise SettingsError("incompatible player initialization (axium_server changed)")
            self.home: int = config["home_entity_id"]
            self.owned: set[int] = set(config["owned"])
            self.initial = [InitialInstallation.model_validate(item) for item in config["initial"]]
            if type(self.home) is not int or self.home not in self.owned:
                raise SettingsError("invalid home authority")
            self.verify()
            self.backlog()
        except BaseException:
            self._connection.close()
            raise

    def close(self) -> None:
        self._connection.close()

    def _row(self, identity: str, version: str) -> tuple[SoftwareInfo, str]:
        row = self._connection.execute(
            "SELECT identity,version,sha256,memory_schema,filename,hash FROM player_software "
            "WHERE identity=? AND version=?",
            (identity, version),
        ).fetchone()
        if row is None:
            raise OperationError("software_not_found", 404)
        if _digest(_json(row[:5])) != row[5]:
            raise SettingsError("software catalog integrity failure")
        return SoftwareInfo(
            identity=row[0], version=row[1], sha256=row[2], memory_schema=row[3]
        ), row[4]

    def catalog(self) -> list[SoftwareInfo]:
        return [
            self._row(identity, version)[0]
            for identity, version in self._connection.execute(
                "SELECT identity,version FROM player_software ORDER BY identity,version"
            )
        ]

    def _verify_file(self, info: SoftwareInfo, filename: str) -> Path:
        if filename not in ("gather.py", "manufacture.py", info.sha256 + ".py"):
            raise SettingsError("invalid managed artifact name")
        path = self._artifacts / filename
        try:
            st = path.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise SoftwareUnavailable("managed artifact is not a regular unaliased file")
            if hashlib.sha256(path.read_bytes()).hexdigest() != info.sha256:
                raise SoftwareUnavailable("managed artifact bytes changed")
        except OSError as error:
            raise SoftwareUnavailable("managed artifact unavailable") from error
        return path

    def verify(self) -> None:
        if self._artifacts.is_symlink() or not self._artifacts.is_dir():
            raise SettingsError("invalid managed artifact directory")
        for info in self.catalog():
            self._verify_file(*self._row(info.identity, info.version))

    def software(self, identity: str, version: str) -> tuple[SoftwareInfo, Software]:
        info, filename = self._row(identity, version)
        path = self._verify_file(info, filename)
        return info, Software(identity, version, (sys.executable, "-I", "-S", str(path)))

    def publish(self, request: PublishRequest) -> SoftwareInfo:
        try:
            source = base64.b64decode(request.source_base64, validate=True)
            if not source.decode("utf-8-sig").strip():
                raise ValueError("empty source")
            # Check the same bytes Python will read, including any encoding declaration.
            compile(source, "controller.py", "exec", dont_inherit=True)
        except (ValueError, SyntaxError, RecursionError, OverflowError, MemoryError) as error:
            raise OperationError("invalid_artifact", 422) from error
        info = SoftwareInfo(
            identity=request.identity,
            version=request.version,
            memory_schema=request.memory_schema,
            sha256=hashlib.sha256(source).hexdigest(),
        )
        try:
            previous, filename = self._row(info.identity, info.version)
        except OperationError:
            pass
        else:
            if previous != info:
                raise OperationError("software_version_conflict")
            self._verify_file(previous, filename)
            return previous
        path = self._artifacts / (info.sha256 + ".py")
        if os.path.lexists(path):
            self._verify_file(info, path.name)
        else:
            # The world lease and owner queue serialize the absence check and
            # rename. No other supported writer can create this address here.
            # Rename the synced inode atomically, with no temporary hardlink
            # alias after a crash. An unreferenced complete blob is safe to retry.
            fd, temporary = tempfile.mkstemp(prefix=".publish-", dir=self._artifacts)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(source)
                    stream.flush()
                    os.fchmod(stream.fileno(), 0o400)
                    os.fsync(stream.fileno())
                os.rename(temporary, path)
            finally:
                if os.path.lexists(temporary):
                    os.unlink(temporary)
        # A verified orphan may come from a crash after rename but before
        # directory sync. Retry must establish name durability before catalog.
        _sync_directory(self._artifacts)
        row = (info.identity, info.version, info.sha256, info.memory_schema, path.name)
        with self._connection:
            self._connection.execute(
                "INSERT INTO player_software VALUES (?,?,?,?,?,?)",
                (*row, _digest(_json(row))),
            )
        return info

    def backlog(self, entry_id: str | None = None) -> list[BacklogEntry]:
        rows = self._connection.execute(
            "SELECT entry_id,payload,hash FROM player_backlog ORDER BY entry_id"
            if entry_id is None
            else "SELECT entry_id,payload,hash FROM player_backlog WHERE entry_id=?",
            () if entry_id is None else (entry_id,),
        ).fetchall()
        result = []
        for identity, payload, digest in rows:
            if _digest(payload) != digest:
                raise SettingsError("backlog integrity failure")
            entry = BacklogEntry.model_validate_json(payload, strict=True)
            if identity != entry.entry_id:
                raise SettingsError("backlog identity mismatch")
            result.append(entry)
        return result

    def put_backlog(self, entry_id: str, request: BacklogRequest, tick: int) -> BacklogEntry:
        previous = self.backlog(entry_id)
        if (
            previous
            and BacklogRequest.model_validate(
                previous[0].model_dump(include=set(BacklogRequest.model_fields))
            )
            == request
        ):
            return previous[0]
        entry = BacklogEntry(
            entry_id=entry_id,
            **request.model_dump(),
            created_tick=previous[0].created_tick if previous else tick,
            updated_tick=tick,
        )
        payload = _json(entry.model_dump())
        with self._connection:
            self._connection.execute(
                "INSERT INTO player_backlog VALUES (?,?,?) ON CONFLICT(entry_id) "
                "DO UPDATE SET payload=excluded.payload,hash=excluded.hash",
                (entry_id, payload, _digest(payload)),
            )
        return entry
