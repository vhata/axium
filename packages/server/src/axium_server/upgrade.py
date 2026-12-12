"""Explicit offline import of verified, supported civilization handoffs."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

from axium_persistence import Session, Store
from axium_persistence.codec import (
    JSON,
    PersistenceError,
    array,
    canonical,
    decode_session,
    decode_software,
    digest,
    encode_software,
    hash_session,
    hash_snapshot,
    integer,
    obj,
    parse,
    string,
)
from axium_persistence.identity import (
    decode_pins,
    implementation_identity,
    pins_value,
    select_pins,
    software_key,
)
from axium_rules.combat import make_registry
from axium_runtime import Software
from axium_server.auth import read_token
from axium_server.ownership import WorldLease
from axium_server.player import Player
from axium_server.player_models import (
    BacklogEntry,
    DeploymentReceipt,
    InitialInstallation,
    SoftwareInfo,
)
from axium_server.player_store import (
    PlayerStore,
    _digest,
    _implementation,
    _json,
    _sync_directory,
    verify_deployment_paths,
)
from axium_server.settings import SettingsStore, initialize_settings, validate_interval
from axium_server.upgrade_archive import (
    MIGRATION,
    SOURCE_SERVER_HASH,
    SOURCE_SOURCES_HASH,
    equal,
    verify_archive,
)


@dataclass(frozen=True)
class Bundle:
    payload: dict[str, JSON]
    checksum: str
    files: dict[str, Path]


def _regular(path: Path) -> bytes:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PersistenceError("upgrade input must contain regular unaliased files")
    return path.read_bytes()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _compatible(source: dict[str, JSON]) -> None:
    equal(source["schema_version"], 2, "supported schema")
    equal(source["format_version"], 1, "supported format")
    equal(source["protocol_version"], 5, "supported protocol")
    equal(source["ruleset_version"], "combat-v1", "supported ruleset")
    old = obj(source["implementation"], "python implementation sources")
    current = obj(implementation_identity(), "python implementation sources")
    if digest(old["sources"]) != SOURCE_SOURCES_HASH:
        raise PersistenceError("unsupported source implementation; no registered migration path")
    equal(source["server_implementation"], SOURCE_SERVER_HASH, "supported server implementation")
    equal(old["python"], current["python"], "Python runtime (interpreter upgrades unsupported)")
    equal(old["implementation"], current["implementation"], "Python implementation")
    if not isinstance(old["sources"], dict) or not isinstance(current["sources"], dict):
        raise PersistenceError("invalid implementation source manifest")
    expected = {
        key: value
        for key, value in old["sources"].items()
        if not key.startswith("axium_persistence/")
    }
    # The source manifest above remains pinned. Only this exact cleanup
    # fix may differ in the target runtime. No protocol or gameplay edits.
    expected["axium_runtime/runtime.py"] = (
        "fde489b233978d99d56d1259423b47c818afd053ee2a51f8ff0feb5bcd3b805b"
    )
    target = {
        key: value
        for key, value in current["sources"].items()
        if not key.startswith("axium_persistence/")
    }
    equal(expected, target, "target gameplay, protocol and runtime sources")


def _catalog(player: dict[str, JSON]) -> dict[tuple[str, str], tuple[SoftwareInfo, str]]:
    catalog: dict[tuple[str, str], tuple[SoftwareInfo, str]] = {}
    for value in array(player["catalog"]):
        row = array(value)
        if len(row) != 6 or _digest(_json(row[:5])) != row[5]:
            raise PersistenceError("upgrade catalog row integrity failure")
        info = SoftwareInfo(
            identity=string(row[0]),
            version=string(row[1]),
            sha256=string(row[2]),
            memory_schema=string(row[3]),
        )
        filename = string(row[4])
        if filename not in ("gather.py", "manufacture.py", info.sha256 + ".py"):
            raise PersistenceError("upgrade catalog artifact path unsupported")
        key = (info.identity, info.version)
        if key in catalog:
            raise PersistenceError("upgrade duplicate software identity")
        catalog[key] = (info, filename)
    for value in array(player["backlog"]):
        row = array(value)
        if len(row) != 3 or _digest(string(row[1])) != row[2]:
            raise PersistenceError("upgrade backlog row integrity failure")
        entry = BacklogEntry.model_validate_json(string(row[1]), strict=True)
        equal(entry.entry_id, row[0], "backlog identity")
    config = obj(
        player["config"], "version origin_hash implementation home_entity_id owned initial"
    )
    for value in array(config["initial"]):
        item = InitialInstallation.model_validate(value)
        if (item.identity, item.version) not in catalog:
            raise PersistenceError("upgrade initial installation missing from catalog")
    return catalog


def read_bundle(directory: Path) -> Bundle:
    """Validate files, source contract, state and archived provenance without replay."""
    try:
        return _read_bundle(directory)
    except PersistenceError:
        raise
    except (KeyError, IndexError, TypeError, ValueError, sqlite3.Error) as error:
        # Validation errors can contain private controller memory or notes.
        raise PersistenceError(f"invalid upgrade data ({type(error).__name__})") from error


def _read_bundle(directory: Path) -> Bundle:
    directory = directory.resolve(strict=True)
    envelope = obj(parse(_regular(directory / "handoff.json").decode("utf-8")), "payload hash")
    payload = obj(
        envelope["payload"], "format migration source session pins operations player settings files"
    )
    if payload["format"] != "axium-upgrade-v1" or payload["migration"] != MIGRATION:
        raise PersistenceError("unsupported upgrade handoff or migration path")
    checksum = digest(payload)
    equal(checksum, envelope["hash"], "handoff checksum")
    source = obj(
        payload["source"],
        "implementation server_implementation schema_version format_version "
        "protocol_version ruleset_version origin_hash head_hash revision tick "
        "checkpoint_interval session_hash snapshot_hash",
    )
    _compatible(source)
    files: dict[str, Path] = {}
    for item in array(payload["files"]):
        descriptor = obj(item, "path sha256 size")
        relative = string(descriptor["path"])
        path = Path(relative)
        allowed = relative in ("world.sqlite3", "management.token", "initialization.json")
        allowed = allowed or (
            len(path.parts) == 2 and path.parts[0] == "artifacts" and path.name not in (".", "..")
        )
        if not allowed or path.as_posix() != relative or path.is_absolute() or relative in files:
            raise PersistenceError("upgrade file manifest has unsupported or duplicate paths")
        if any((directory / parent).is_symlink() for parent in path.parents if str(parent) != "."):
            raise PersistenceError("upgrade file directory aliases are unsupported")
        data = _regular(directory / path)
        if _sha(data) != descriptor["sha256"] or len(data) != integer(descriptor["size"], 0):
            raise PersistenceError("upgrade file checksum or size mismatch: " + relative)
        files[relative] = directory / path
    if not {"world.sqlite3", "management.token", "initialization.json"} <= files.keys():
        raise PersistenceError("upgrade handoff is incomplete")
    read_token(directory)
    verify_archive(files["world.sqlite3"], payload)
    session = decode_session(payload["session"], make_registry())
    equal(hash_session(session), source["session_hash"], "exported session")
    equal(hash_snapshot(session.snapshot), source["snapshot_hash"], "exported snapshot")
    equal(session.snapshot.world.tick, source["tick"], "exported tick")
    player = obj(payload["player"], "config owned catalog backlog")
    catalog = _catalog(player)
    for info, filename in catalog.values():
        if (
            "artifacts/" + filename not in files
            or _sha(_regular(files["artifacts/" + filename])) != info.sha256
        ):
            raise PersistenceError("upgrade catalog bytes missing or changed")
    executable_hash = _sha(Path(sys.executable).read_bytes())
    pins = decode_pins(payload["pins"])
    for value in pins.values():
        pin = obj(value, "software executable_sha256 script_sha256")
        software = decode_software(pin["software"])
        key = (software.identity, software.version)
        if key not in catalog:
            raise PersistenceError("upgrade historical software missing from catalog")
        info, filename = catalog[key]
        argv = software.command
        if (
            len(argv) != 4
            or argv[1:3] != ("-I", "-S")
            or not Path(argv[0]).is_absolute()
            or not Path(argv[3]).is_absolute()
            or Path(argv[3]).name != filename
            or Path(argv[3]).parent.name != "artifacts"
        ):
            raise PersistenceError("upgrade supports only managed standalone Python artifacts")
        equal(pin["script_sha256"], info.sha256, "historical catalog binding")
        equal(pin["executable_sha256"], executable_hash, "exact Python executable")
    select_pins(session.deployments, pins)
    for value in array(payload["operations"]):
        wrapper = obj(value, "revision tick operation")
        operation = obj(wrapper["operation"], "id request request_hash result")
        receipt = DeploymentReceipt.model_validate(operation["result"])
        equal(receipt.revision, wrapper["revision"], "installation receipt revision")
        equal(receipt.committed_tick, wrapper["tick"], "installation receipt tick")
        equal(receipt.operation_id, operation["id"], "installation receipt identity")
        if (
            receipt.software is not None
            and (receipt.software.identity, receipt.software.version) not in catalog
        ):
            raise PersistenceError("upgrade installation receipt missing from catalog")
    settings = obj(payload["settings"], "interval paused tick_active")
    interval = settings["interval"]
    if type(interval) not in (int, float):
        raise PersistenceError("upgrade interval must be numeric")
    validate_interval(cast(float, interval))
    if type(settings["paused"]) is not bool or type(settings["tick_active"]) is not bool:
        raise PersistenceError("upgrade source settings flags must be Boolean")
    return Bundle(payload, checksum, files)


def _write(path: Path, data: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _import_player(directory: Path, payload: dict[str, JSON]) -> None:
    player = obj(payload["player"], "config owned catalog backlog")
    config = dict(cast(dict[str, JSON], player["config"]))
    connection = sqlite3.connect(directory / "world.sqlite3")
    try:
        connection.execute("PRAGMA synchronous=FULL")
        with connection:
            config["origin_hash"] = connection.execute(
                "SELECT origin_hash FROM metadata"
            ).fetchone()[0]
            config["implementation"] = _implementation()
            config["owned"] = player["owned"]
            connection.execute(
                "CREATE TABLE player_config (id INTEGER PRIMARY KEY CHECK(id=1), "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            text = canonical(config)
            connection.execute("INSERT INTO player_config VALUES (1,?,?)", (text, _digest(text)))
            connection.execute(
                "CREATE TABLE player_software (identity TEXT NOT NULL, version TEXT NOT NULL, "
                "sha256 TEXT NOT NULL, memory_schema TEXT NOT NULL, filename TEXT NOT NULL, "
                "hash TEXT NOT NULL, PRIMARY KEY(identity,version)) STRICT"
            )
            connection.executemany(
                "INSERT INTO player_software VALUES (?,?,?,?,?,?)",
                [array(row) for row in array(player["catalog"])],
            )
            connection.execute(
                "CREATE TABLE player_backlog (entry_id TEXT PRIMARY KEY, "
                "payload TEXT NOT NULL, hash TEXT NOT NULL) STRICT"
            )
            connection.executemany(
                "INSERT INTO player_backlog VALUES (?,?,?)",
                [array(row) for row in array(player["backlog"])],
            )
    finally:
        connection.close()


def _relocate(bundle: Bundle, directory: Path) -> tuple[Session, JSON]:
    """Add new path bindings for every historical version, retaining old pins."""
    catalog = _catalog(cast(dict[str, JSON], bundle.payload["player"]))
    pins = decode_pins(bundle.payload["pins"])
    relocated: dict[tuple[str, str], Software] = {}
    for raw in tuple(pins.values()):
        original = cast(dict[str, JSON], raw)
        software = decode_software(original["software"])
        key = (software.identity, software.version)
        target = Software(
            *key, (sys.executable, "-I", "-S", str(directory / "artifacts" / catalog[key][1]))
        )
        relocated[key] = target
        value = {**original, "software": encode_software(target)}
        if software_key(target) in pins:
            equal(pins[software_key(target)], value, "relocated historical binding")
        pins[software_key(target)] = value
    session = decode_session(bundle.payload["session"], make_registry())
    roster = tuple(
        replace(item, software=relocated[(item.software.identity, item.software.version)])
        for item in session.deployments
    )
    return replace(session, deployments=roster), pins_value(pins)


def verify_retained_upgrade(directory: Path, store: Store) -> None:
    """Require retained source evidence for a migrated production world."""
    provenance = store.provenance
    if provenance is None:
        return
    source = cast(dict[str, JSON], cast(dict[str, JSON], provenance)["source"])
    history = directory / "history" / "schema2"
    envelope = obj(parse(_regular(history / "handoff.json").decode("utf-8")), "payload hash")
    equal(digest(envelope["payload"]), source["handoff_hash"], "retained handoff")
    equal(envelope["hash"], source["handoff_hash"], "retained handoff envelope")
    equal(
        _sha(_regular(history / "world.sqlite3")),
        source["archive_sha256"],
        "retained archive",
    )
    bundle = read_bundle(history)
    declared_source = cast(dict[str, JSON], bundle.payload["source"])
    for name in source.keys() - {"archive_sha256", "handoff_hash"}:
        equal(source[name], declared_source[name], "retained source provenance " + name)
    expected_session, expected_pins = _relocate(bundle, directory)
    connection = sqlite3.connect((directory / "world.sqlite3").as_uri() + "?mode=ro", uri=True)
    try:
        row = connection.execute(
            "SELECT payload FROM checkpoints ORDER BY revision LIMIT 1"
        ).fetchone()
        initial = cast(dict[str, JSON], parse(row[0]))
        equal(digest(initial["session"]), hash_session(expected_session), "migrated origin session")
        continuity = obj(initial["continuity"], "artifacts operations")
        equal(continuity["artifacts"], expected_pins, "migrated historical bindings")
        equal(
            continuity["operations"], bundle.payload["operations"], "migrated historical receipts"
        )
        current = cast(
            dict[str, JSON],
            parse(connection.execute("SELECT payload FROM player_config").fetchone()[0]),
        )
        original = cast(dict[str, JSON], bundle.payload["player"])
        equal(current["owned"], original["owned"], "migrated ownership seed")
        source_config = cast(dict[str, JSON], original["config"])
        for field in ("home_entity_id", "initial"):
            equal(current[field], source_config[field], "migrated " + field)
        catalog = {
            (row[0], row[1]): list(row)
            for row in connection.execute(
                "SELECT identity,version,sha256,memory_schema,filename,hash FROM player_software"
            )
        }
        for value in array(original["catalog"]):
            row = array(value)
            equal(cast(JSON, catalog.get((row[0], row[1]))), row, "retained immutable catalog")
    finally:
        connection.close()


def validate_world(directory: Path, *, _allow_incomplete: bool = False) -> dict[str, JSON]:
    """Complete offline validation, with no controller invocation or mutation."""
    with Store.open(
        directory / "world.sqlite3", make_registry(), _allow_incomplete=_allow_incomplete
    ) as store:
        verify_deployment_paths(directory, store.session)
        store.verify_software()
        verify_retained_upgrade(directory, store)
        metadata = PlayerStore(directory)
        settings = SettingsStore(directory / "world.sqlite3")
        try:
            player = Player(store, metadata)
            player.records()
            return {
                **store.version_info(),
                "developer_diagnostics": True,
                "committed_tick": store.session.snapshot.world.tick,
                "revision": store.revision,
                "session_hash": hash_session(store.session),
                "snapshot_hash": hash_snapshot(store.session.snapshot),
                "paused": settings.value.paused,
                "provenance": store.provenance,
            }
        finally:
            metadata.close()
            settings.close()


def migrate(
    bundle_dir: Path, destination: Path, *, fault: Callable[[str], None] | None = None
) -> dict[str, JSON]:
    """Create a separate destination. Any interrupted destination stays incomplete."""
    bundle_dir = bundle_dir.resolve(strict=True)
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination.is_relative_to(bundle_dir) or bundle_dir.is_relative_to(destination):
        raise PersistenceError("upgrade destination and handoff must be separate directories")
    bundle = read_bundle(bundle_dir)
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    destination = destination.resolve()
    marker = destination / ".upgrade-incomplete"
    _write(marker, b"Incomplete civilization upgrade; do not activate or remove this marker.\n")
    _sync_directory(destination)
    _sync_directory(destination.parent)
    with WorldLease(destination):
        if fault is not None:
            fault("after_reservation")
        history = destination / "history" / "schema2"
        history.parent.mkdir(mode=0o700)
        history.mkdir(mode=0o700)
        for relative, source_path in bundle.files.items():
            target = history / relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            _write(target, _regular(source_path))
            if relative != "world.sqlite3":
                current = destination / relative
                current.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                _write(
                    current,
                    _regular(source_path),
                    0o400 if relative.startswith("artifacts/") else 0o600,
                )
        _write(history / "handoff.json", _regular(bundle_dir / "handoff.json"))
        retained = read_bundle(history)
        equal(retained.checksum, bundle.checksum, "handoff changed during copy")
        source = cast(dict[str, JSON], bundle.payload["source"])
        migrated, historical_pins = _relocate(bundle, destination)
        provenance: JSON = {
            "version": 1,
            "migration": MIGRATION,
            "source": {
                name: source[name]
                for name in (
                    "origin_hash",
                    "head_hash",
                    "implementation",
                    "server_implementation",
                    "revision",
                    "tick",
                    "session_hash",
                    "snapshot_hash",
                )
            },
        }
        provenance_source = cast(dict[str, JSON], cast(dict[str, JSON], provenance)["source"])
        provenance_source["archive_sha256"] = _sha(_regular(retained.files["world.sqlite3"]))
        provenance_source["handoff_hash"] = bundle.checksum
        with Store.create_migrated(
            destination / "world.sqlite3",
            migrated,
            make_registry(),
            provenance=provenance,
            historical_pins=historical_pins,
            operations=bundle.payload["operations"],
            checkpoint_interval=integer(source["checkpoint_interval"], 1),
        ):
            pass
        if fault is not None:
            fault("after_database")
        settings = cast(dict[str, JSON], bundle.payload["settings"])
        initialize_settings(
            destination / "world.sqlite3", interval=cast(float, settings["interval"]), paused=True
        )
        _import_player(destination, bundle.payload)
        result = validate_world(destination, _allow_incomplete=True)
        # Persist all names before the final activation marker is removed.
        for root, _, _ in os.walk(destination, topdown=False):
            _sync_directory(Path(root))
        if fault is not None:
            fault("before_activation")
        marker.unlink()
        _sync_directory(destination)
        if fault is not None:
            fault("after_activation")
        return result
