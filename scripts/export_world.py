"""Export one verified 0.9c civilization using its original installed runtime.

Run this bridge outside the installed source tree, with the SOURCE Python:
    /source/venv/bin/python -I /target/scripts/export_world.py \
        --data-dir /source/world --output /new/private/bundle

The deliberately pinned private APIs belong to merged source 6505202. This
bridge never loads target rules, invokes controllers or changes source data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import stat
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from axium_persistence import PersistenceError, Store, hash_session, hash_snapshot
from axium_persistence.codec import JSON, canonical, encode_session, integer, obj, parse
from axium_persistence.identity import implementation_identity, pins_value
from axium_protocol import encode_json
from axium_rules.combat import make_registry
from axium_server.auth import read_token
from axium_server.ownership import WorldInUse, WorldLease
from axium_server.player import Player
from axium_server.player_models import DeploymentReceipt, DeploymentRequest
from axium_server.player_store import PlayerStore, _implementation
from axium_server.settings import SettingsStore

# Source file identities are runtime-independent. Full Python identity remains
# in the source Store configuration and handoff; target checks it separately.
SOURCE_COMMIT = "6505202"
SOURCE_SOURCES_HASH = "62795298faa9f685623ac642ebb4a51aa812cfcb670df981085875cc7d8ad86e"
SOURCE_SERVER_HASH = "fadbcf801d966f2f341a07fb02c0179a810220d3f0e01f0ae26b55ea2022bd81"


def require_source() -> None:
    """No caller-supplied identity or permissive fallback is accepted."""
    from axium_persistence.codec import digest

    identity = obj(implementation_identity(), "python implementation sources")
    if (
        digest(identity["sources"]) != SOURCE_SOURCES_HASH
        or _implementation() != SOURCE_SERVER_HASH
    ):
        raise PersistenceError(
            "unsupported source implementation; use the preserved 6505202 runtime"
        )


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _regular_bytes(path: Path) -> bytes:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PersistenceError(f"export requires a regular unaliased file: {path.name}")
    return path.read_bytes()


def _write_new(path: Path, content: bytes, *, mode: int = 0o600) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


def _copy_file(source: Path, destination: Path, relative: str) -> JSON:
    content = _regular_bytes(source / relative)
    target = destination / relative
    _write_new(target, content, mode=0o400 if relative.startswith("artifacts/") else 0o600)
    return {"path": relative, "sha256": hashlib.sha256(content).hexdigest(), "size": len(content)}


def _operations(store: Store) -> list[JSON]:
    operations: list[JSON] = []
    for revision, tick, text in store._connection.execute(
        "SELECT revision,tick,payload FROM journal ORDER BY revision"
    ):
        record = cast(dict[str, JSON], parse(text))
        if record["kind"] == "management":
            operations.append(
                {"revision": revision, "tick": tick, "operation": record["operation"]}
            )
    return operations


def _validate_bindings(
    data_dir: Path, store: Store, metadata: PlayerStore, operations: list[JSON]
) -> None:
    """Close catalog/history gaps before crossing the migration boundary."""
    catalog = {(item.identity, item.version): item for item in metadata.catalog()}
    executable_hash = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    for value in store._pins.values():
        pin = obj(value, "software executable_sha256 script_sha256")
        software = obj(pin["software"], "identity version command")
        key = (cast(str, software["identity"]), cast(str, software["version"]))
        if key not in catalog:
            raise PersistenceError("historical deployment has no managed catalog binding")
        info, filename = metadata._row(*key)
        command = software["command"]
        if (
            not isinstance(command, list)
            or len(command) != 4
            or command[1:3] != ["-I", "-S"]
            or command[3] != str(data_dir / "artifacts" / filename)
            or not isinstance(command[0], str)
            or not Path(command[0]).is_absolute()
            or Path(command[0]).resolve(strict=True) != Path(sys.executable).resolve(strict=True)
            or pin["script_sha256"] != info.sha256
            or pin["executable_sha256"] != executable_hash
        ):
            raise PersistenceError(
                "historical artifact binding is incompatible with managed export"
            )
    initial_text = store._connection.execute(
        "SELECT payload FROM checkpoints WHERE revision=0"
    ).fetchone()[0]
    initial_checkpoint = cast(dict[str, JSON], parse(initial_text))
    initial_session = cast(dict[str, JSON], initial_checkpoint["session"])
    initial_deployments = cast(list[dict[str, JSON]], initial_session["deployments"])
    expected_initial = []
    for deployment in initial_deployments:
        software = cast(dict[str, JSON], deployment["software"])
        expected_initial.append(
            {
                "entity_id": deployment["entity_id"],
                "identity": software["identity"],
                "version": software["version"],
            }
        )
    config_text = store._connection.execute("SELECT payload FROM player_config").fetchone()[0]
    config = obj(
        parse(config_text),
        "version origin_hash implementation home_entity_id owned initial",
    )
    expected_owned: JSON = [item["entity_id"] for item in expected_initial]
    if (
        integer(config["version"]) != 1
        or integer(config["home_entity_id"], 1) not in metadata.owned
        or canonical(config["owned"]) != canonical(expected_owned)
        or [item.model_dump() for item in metadata.initial] != expected_initial
        or metadata.owned != {cast(int, item["entity_id"]) for item in expected_initial}
    ):
        raise PersistenceError("initial installation or ownership provenance disagrees with origin")
    for value in operations:
        entry = cast(dict[str, JSON], value)
        operation = obj(entry["operation"], "id request request_hash result")
        request = cast(dict[str, JSON], operation["request"])
        intent = dict(request)
        memory = intent.pop("memory_json", None)
        if not isinstance(memory, str):
            raise PersistenceError("deployment operation has no canonical memory intent")
        if intent.get("memory_mode") == "reset" and intent.get("action") != "remove":
            intent["memory"] = parse(memory)
        parsed = DeploymentRequest.model_validate(intent)
        normalized = parsed.model_dump(exclude={"memory"})
        normalized["memory_json"] = encode_json(parsed.memory)
        if canonical(cast(JSON, normalized)) != canonical(request):
            raise PersistenceError("deployment request is not the normalized player intent")
        receipt = DeploymentReceipt.model_validate(operation["result"])
        expected_software = (
            None
            if parsed.action == "remove"
            else {"identity": parsed.identity, "version": parsed.version}
        )
        if (
            operation["id"] != parsed.operation_id
            or receipt.operation_id != parsed.operation_id
            or receipt.entity_id != parsed.entity_id
            or receipt.action != parsed.action
            or receipt.memory_mode != parsed.memory_mode
            or receipt.revision != entry["revision"]
            or receipt.committed_tick != entry["tick"]
            or (None if receipt.software is None else receipt.software.model_dump())
            != expected_software
            or (
                receipt.software is not None
                and (receipt.software.identity, receipt.software.version) not in catalog
            )
        ):
            raise PersistenceError("deployment receipt disagrees with player intent or catalog")


def export_world(data_dir: Path, output: Path) -> dict[str, JSON]:
    """Write a new private bundle, publishing its handoff only after file sync."""
    from axium_persistence.codec import digest

    require_source()
    data_dir = data_dir.resolve(strict=True)
    # Do not resolve the final destination: a dangling symlink is an existing
    # destination too. mkdir is the exclusive reservation, never exist_ok.
    output = output.absolute()
    output = output.parent.resolve(strict=True) / output.name
    if output == data_dir or output.is_relative_to(data_dir):
        raise PersistenceError("export destination must be outside the source world")
    with WorldLease(data_dir), Store.open(data_dir / "world.sqlite3", make_registry()) as store:
        metadata = PlayerStore(data_dir)
        try:
            settings = SettingsStore(data_dir / "world.sqlite3")
            try:
                player_config_before = store._connection.execute(
                    "SELECT payload,hash FROM player_config"
                ).fetchall()
                player = Player(store, metadata)
                store.verify_software()
                # Recovery and Player.track each use read transactions. Reserve
                # SQLite writes afterward, then verify their head is unchanged.
                store._connection.execute("BEGIN IMMEDIATE")
                try:
                    store._check_head()
                    if (
                        store._connection.execute(
                            "SELECT payload,hash FROM player_config"
                        ).fetchall()
                        != player_config_before
                    ):
                        raise PersistenceError("player provenance changed during verification")
                    settings.close()
                    settings = SettingsStore(data_dir / "world.sqlite3")
                    # Re-read metadata under the same database reservation;
                    # the world lease excludes every supported server writer.
                    metadata.verify()
                    backlog = metadata.backlog()
                    read_token(data_dir)
                    if store._connection.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                        raise PersistenceError("source requires SQLite DELETE journal mode")
                    operations = _operations(store)
                    _validate_bindings(data_dir, store, metadata, operations)
                    config_text, origin_hash, tick, head_hash, revision = store._connection.execute(
                        "SELECT config,origin_hash,head_tick,head_hash,head_revision FROM metadata"
                    ).fetchone()
                    config = cast(dict[str, JSON], parse(config_text))
                    if (
                        config["schema_version"] != 2
                        or config["version"] != 1
                        or config["protocol_version"] != 5
                        or config["ruleset_version"] != "combat-v1"
                    ):
                        raise PersistenceError(
                            "unsupported source schema, format, protocol or rules"
                        )
                    player_config = json.loads(
                        store._connection.execute("SELECT payload FROM player_config").fetchone()[0]
                    )
                    catalog = store._connection.execute(
                        "SELECT identity,version,sha256,memory_schema,filename,hash "
                        "FROM player_software ORDER BY identity,version"
                    ).fetchall()
                    backlog_rows = store._connection.execute(
                        "SELECT entry_id,payload,hash FROM player_backlog ORDER BY entry_id"
                    ).fetchall()
                    if len(backlog) != len(backlog_rows):
                        raise PersistenceError("backlog changed during verification")
                    output.mkdir(mode=0o700)
                    (output / "artifacts").mkdir(mode=0o700)
                    # Keep even publication orphans: export is not retention or
                    # garbage collection. Unknown directories/aliases fail.
                    files = [
                        _copy_file(data_dir, output, relative)
                        for relative in sorted(
                            ["world.sqlite3", "management.token", "initialization.json"]
                            + [
                                "artifacts/" + path.name
                                for path in (data_dir / "artifacts").iterdir()
                            ]
                        )
                    ]
                    source: JSON = {
                        "implementation": config["implementation"],
                        "server_implementation": player_config["implementation"],
                        "schema_version": 2,
                        "format_version": 1,
                        "protocol_version": 5,
                        "ruleset_version": "combat-v1",
                        "origin_hash": origin_hash,
                        "head_hash": head_hash,
                        "revision": revision,
                        "tick": tick,
                        "checkpoint_interval": config["checkpoint_interval"],
                        "session_hash": hash_session(store.session),
                        "snapshot_hash": hash_snapshot(store.session.snapshot),
                    }
                    payload: JSON = {
                        "format": "axium-upgrade-v1",
                        "migration": "schema2-to-epoch1",
                        "source": source,
                        "session": encode_session(store.session),
                        "pins": pins_value(store._pins),
                        "operations": operations,
                        "player": {
                            "config": player_config,
                            "owned": cast(JSON, sorted(player.owned)),
                            "catalog": [list(row) for row in catalog],
                            "backlog": [list(row) for row in backlog_rows],
                        },
                        "settings": {
                            "interval": settings.value.interval,
                            "paused": settings.value.paused,
                            "tick_active": settings.value.tick_active,
                        },
                        "files": files,
                    }
                    _sync_directory(output / "artifacts")
                    _sync_directory(output)
                    _write_new(
                        output / "handoff.json",
                        canonical({"payload": payload, "hash": digest(payload)}).encode("utf-8"),
                    )
                    _sync_directory(output)
                    _sync_directory(output.parent)
                    return {"format": "axium-upgrade-v1", "tick": tick, "revision": revision}
                finally:
                    store._connection.rollback()
            finally:
                settings.close()
        finally:
            metadata.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(export_world(args.data_dir, args.output), sort_keys=True))
    except FileExistsError as error:
        print(f"axium-export: output path already exists: {error.filename}", file=sys.stderr)
        return 1
    except (OSError, PersistenceError, WorldInUse) as error:
        print(f"axium-export: {error}", file=sys.stderr)
        return 1
    except (ValueError, sqlite3.Error) as error:
        # Pydantic errors may embed private backlog text or controller memory.
        print(f"axium-export: invalid source data ({type(error).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
