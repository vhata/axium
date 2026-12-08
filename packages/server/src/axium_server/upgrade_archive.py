"""Structural verification of a schema-2 archive, never historical execution.

The original implementation establishes replay validity. This module binds
the handoff to the archived records and checks carry-forward completeness.
It deliberately does not call a simulation transition or controller.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import cast

from axium_persistence.codec import (
    JSON,
    PersistenceError,
    array,
    canonical,
    digest,
    integer,
    obj,
    parse,
    string,
)
from axium_persistence.identity import decode_pins, pins_value
from axium_persistence.operations import decode_operation
from axium_server.player_store import _digest

SOURCE_SOURCES_HASH = "62795298faa9f685623ac642ebb4a51aa812cfcb670df981085875cc7d8ad86e"
SOURCE_SERVER_HASH = "fadbcf801d966f2f341a07fb02c0179a810220d3f0e01f0ae26b55ea2022bd81"
MIGRATION = "schema2-to-epoch1"


def equal(actual: JSON, expected: JSON, label: str) -> None:
    """Compare canonical representations, including Boolean/integer distinctions."""
    if canonical(actual) != canonical(expected):
        raise PersistenceError(f"upgrade {label} mismatch")


def verify_archive(database: Path, payload: dict[str, JSON]) -> None:
    """Check exact archived chain and derived indexes against the handoff."""
    source = obj(
        payload["source"],
        "implementation server_implementation schema_version format_version "
        "protocol_version ruleset_version origin_hash head_hash revision tick "
        "checkpoint_interval session_hash snapshot_hash",
    )
    player = obj(payload["player"], "config owned catalog backlog")
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise PersistenceError("upgrade source archive failed SQLite integrity check")
        if connection.execute("PRAGMA user_version").fetchone()[0] != 2:
            raise PersistenceError("upgrade requires a schema-2 source archive")
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if tables != {
            "metadata",
            "checkpoints",
            "journal",
            "server_settings",
            "player_config",
            "player_software",
            "player_backlog",
        }:
            raise PersistenceError("upgrade source archive has unsupported tables")
        rows = connection.execute(
            "SELECT id,config,origin_hash,head_tick,head_hash,head_revision FROM metadata"
        ).fetchall()
        if len(rows) != 1 or rows[0][0] != 1:
            raise PersistenceError("upgrade source metadata is incomplete")
        _, config_text, origin_hash, head_tick, head_hash, head_revision = rows[0]
        config = obj(
            parse(config_text),
            "version schema_version ruleset_version protocol_version implementation "
            "origin_tick checkpoint_interval",
        )
        equal(config["version"], 1, "source format")
        for name in (
            "implementation",
            "schema_version",
            "protocol_version",
            "ruleset_version",
            "checkpoint_interval",
        ):
            equal(config[name], source[name], "source " + name)
        equal(source["format_version"], 1, "source format version")
        equal(source["origin_hash"], origin_hash, "source origin")
        equal(source["head_hash"], head_hash, "source head")
        equal(source["revision"], head_revision, "source revision")
        equal(source["tick"], head_tick, "source tick")
        checkpoints = connection.execute(
            "SELECT revision,tick,payload,hash FROM checkpoints ORDER BY revision"
        ).fetchall()
        if not checkpoints or checkpoints[0][0] != 0:
            raise PersistenceError("upgrade source origin checkpoint missing")
        checkpoint_values: dict[int, dict[str, JSON]] = {}
        for revision, tick, text, checksum in checkpoints:
            item = obj(parse(text), "version revision session artifacts")
            equal(item["version"], 1, "checkpoint format")
            equal(item["revision"], revision, "checkpoint revision")
            if digest(item) != checksum:
                raise PersistenceError("upgrade source checkpoint hash mismatch")
            session = obj(item["session"], "version snapshot deployments previous_events")
            snapshot = cast(dict[str, JSON], session["snapshot"])
            equal(snapshot["tick"], tick, "checkpoint tick")
            checkpoint_values[revision] = item
        initial = checkpoint_values[0]
        equal(
            digest({"version": 1, "config": config, "checkpoint_hash": digest(initial)}),
            origin_hash,
            "configuration-bound origin",
        )
        initial_session = cast(dict[str, JSON], initial["session"])
        initial_snapshot = cast(dict[str, JSON], initial_session["snapshot"])
        equal(initial_snapshot["tick"], config["origin_tick"], "origin tick")
        known_pins = decode_pins(initial["artifacts"])
        operations: list[JSON] = []
        expected_checkpoints = {0}
        expected_session = digest(initial["session"])
        expected_snapshot = digest(initial_snapshot)
        config_rows = connection.execute("SELECT id,payload,hash FROM player_config").fetchall()
        if len(config_rows) != 1 or config_rows[0][0] != 1:
            raise PersistenceError("upgrade player origin missing")
        _, player_text, player_hash = config_rows[0]
        if _digest(player_text) != player_hash:
            raise PersistenceError("upgrade player origin hash mismatch")
        player_config = obj(
            parse(player_text), "version origin_hash implementation home_entity_id owned initial"
        )
        equal(player_config, player["config"], "player configuration")
        equal(player_config["version"], 1, "player format")
        equal(player_config["origin_hash"], origin_hash, "player origin")
        equal(player_config["implementation"], source["server_implementation"], "server identity")
        home = integer(player_config["home_entity_id"], 1)
        owned_list = [integer(value, 1) for value in array(player_config["owned"])]
        if len(set(owned_list)) != len(owned_list) or home not in owned_list:
            raise PersistenceError("upgrade initial ownership invalid")
        owned = set(owned_list)
        prior = origin_hash
        revision = 0
        tick = integer(config["origin_tick"], 0)
        seen_operations: set[str] = set()
        for row_revision, row_tick, text, checksum in connection.execute(
            "SELECT revision,tick,payload,hash FROM journal ORDER BY revision"
        ):
            record = parse(text)
            if not isinstance(record, dict):
                raise PersistenceError("upgrade journal record must be an object")
            if row_revision != revision + 1 or digest(record) != checksum:
                raise PersistenceError("upgrade source journal is incomplete or corrupt")
            equal(record.get("version"), 1, "journal version")
            equal(record.get("revision"), row_revision, "journal revision")
            equal(record.get("tick"), row_tick, "journal tick")
            equal(record.get("previous_hash"), prior, "journal chain")
            if record.get("kind") == "tick":
                tick += 1
                expected_snapshot = string(record["snapshot_hash"])
                for value in array(record["events"]):
                    event = obj(value, "tick index kind fields")
                    if event["kind"] == "manufactured":
                        fields = {
                            string(array(pair)[0]): array(pair)[1]
                            for pair in array(event["fields"])
                        }
                        if fields.get("base") == home:
                            owned.add(integer(fields.get("entity"), 1))
                if type(record["checkpoint"]) is not bool:
                    raise PersistenceError("upgrade checkpoint flag invalid")
                if record["checkpoint"]:
                    expected_checkpoints.add(row_revision)
                    if row_revision not in checkpoint_values:
                        raise PersistenceError("upgrade source checkpoint missing")
                    equal(
                        digest(checkpoint_values[row_revision]["session"]),
                        record["session_hash"],
                        "checkpoint session",
                    )
            elif record.get("kind") == "management":
                equal(record["prior_session_hash"], expected_session, "management session")
                receipt = decode_operation(record["operation"], row_revision, row_tick)
                if receipt.operation_id in seen_operations:
                    raise PersistenceError("upgrade source operation duplicated")
                seen_operations.add(receipt.operation_id)
                operations.append(
                    {"revision": row_revision, "tick": row_tick, "operation": record["operation"]}
                )
            else:
                raise PersistenceError("upgrade source journal kind unsupported")
            equal(row_tick, tick, "source logical time")
            expected_session = string(record["session_hash"])
            for key, pin in decode_pins(record["artifacts"]).items():
                if key in known_pins:
                    equal(known_pins[key], pin, "historical artifact")
                known_pins[key] = pin
            prior, revision = checksum, row_revision
        if set(checkpoint_values) != expected_checkpoints:
            raise PersistenceError("upgrade source checkpoint set mismatch")
        equal(prior, source["head_hash"], "verified source head")
        equal(revision, source["revision"], "verified source revision")
        equal(tick, source["tick"], "verified source tick")
        equal(expected_session, source["session_hash"], "verified source session")
        equal(expected_snapshot, source["snapshot_hash"], "verified source snapshot")
        equal(pins_value(known_pins), payload["pins"], "complete historical pins")
        equal(operations, payload["operations"], "complete operation receipts")
        equal(cast(JSON, sorted(owned)), player["owned"], "manufactured ownership")
        for key, query in (
            (
                "catalog",
                "SELECT identity,version,sha256,memory_schema,filename,hash "
                "FROM player_software ORDER BY identity,version",
            ),
            ("backlog", "SELECT entry_id,payload,hash FROM player_backlog ORDER BY entry_id"),
        ):
            equal(cast(JSON, [list(row) for row in connection.execute(query)]), player[key], key)
        settings = connection.execute(
            "SELECT id,version,interval,paused,tick_active FROM server_settings"
        ).fetchall()
        if len(settings) != 1 or settings[0][:2] != (1, 1):
            raise PersistenceError("upgrade source settings invalid")
        _, _, interval, paused, active = settings[0]
        if paused not in (0, 1) or active not in (0, 1):
            raise PersistenceError("upgrade source settings flags invalid")
        equal(
            {"interval": interval, "paused": bool(paused), "tick_active": bool(active)},
            payload["settings"],
            "source settings",
        )
    finally:
        connection.close()
