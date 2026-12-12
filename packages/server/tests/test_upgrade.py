"""Offline migration regressions using an explicitly synthetic portable fixture.

The checked-in gzip-compressed JSON fixture captures schema and rows from a
real schema-2 source export, plus base64 artifact bytes (no binary SQLite).
Use ``gzip -dc packages/server/tests/fixtures/schema2-upgrade.json.gz`` to
inspect it. CI rebuilds
its SQLite archive after adapting only interpreter identity and executable pins
to the current Python build. Source implementation hashes, controller bytes,
world/session/history values, and player records stay fixed. This adapter is
not evidence of cross-runtime replay; actual original-image verification is a
separate operator demonstration.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from axium_persistence import PersistenceError, Store
from axium_persistence.codec import canonical, decode_session, digest, hash_snapshot
from axium_persistence.identity import implementation_identity
from axium_rules.combat import make_registry
from axium_server import upgrade
from axium_server.auth import read_token
from axium_server.cli import main
from axium_server.coordinator import Coordinator
from axium_server.models import OperationError
from axium_server.player import Player
from axium_server.player_models import DeploymentRequest, PublishRequest
from axium_server.player_store import PlayerStore, _digest
from axium_server.settings import SettingsStore
from axium_server.upgrade import migrate, read_bundle, validate_world

FIXTURE = Path(__file__).with_name("fixtures") / "schema2-upgrade.json.gz"
PUBLIC_TOKEN = "PUBLIC-UPGRADE-TEST-CREDENTIAL-DO-NOT-USE-IN-LIVE-WORLDS"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_handoff(directory: Path, payload: dict[str, Any]) -> None:
    (directory / "handoff.json").write_text(
        canonical({"payload": payload, "hash": digest(payload)}), encoding="utf-8"
    )


def load_handoff(directory: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((directory / "handoff.json").read_text())["payload"]
    return result


def tree_hashes(directory: Path) -> dict[str, str]:
    return {
        str(path.relative_to(directory)): sha(path.read_bytes())
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def build_portable_bundle(directory: Path) -> None:
    fixture = json.loads(gzip.decompress(FIXTURE.read_bytes()))
    assert fixture["fixture_version"] == 1
    payload = fixture["handoff"]["payload"]
    tables = {table["name"]: table for table in fixture["tables"]}
    metadata = tables["metadata"]["rows"][0]
    config = json.loads(metadata[1])
    current = implementation_identity()
    assert isinstance(current, dict)
    # Only the interpreter description changes; the exact baseline source-file
    # map remains subject to the real migration allowlist.
    for key in ("python", "implementation"):
        config["implementation"][key] = current[key]
    executable = sha(Path(sys.executable).read_bytes())
    for table in ("checkpoints", "journal"):
        for row in tables[table]["rows"]:
            value = json.loads(row[2])
            for artifact in value["artifacts"]:
                artifact["executable_sha256"] = executable
            row[2], row[3] = canonical(value), digest(value)
    initial = tables["checkpoints"]["rows"][0]
    origin = digest({"version": 1, "config": config, "checkpoint_hash": initial[3]})
    prior = origin
    for row in tables["journal"]["rows"]:
        value = json.loads(row[2])
        value["previous_hash"] = prior
        row[2], row[3] = canonical(value), digest(value)
        prior = row[3]
    metadata[1], metadata[2], metadata[4] = canonical(config), origin, prior
    player_row = tables["player_config"]["rows"][0]
    player = json.loads(player_row[1])
    player["origin_hash"] = origin
    player_row[1] = canonical(player)
    player_row[2] = _digest(player_row[1])
    payload["player"]["config"] = player
    payload["source"].update(
        implementation=config["implementation"], origin_hash=origin, head_hash=prior
    )
    for artifact in payload["pins"]:
        artifact["executable_sha256"] = executable
    directory.mkdir(mode=0o700)
    with sqlite3.connect(directory / "world.sqlite3") as connection:
        connection.execute("PRAGMA user_version=2")
        for table in tables.values():
            connection.execute(table["sql"])
            placeholders = ",".join("?" for _ in table["rows"][0])
            connection.executemany(
                "INSERT INTO " + table["name"] + " VALUES (" + placeholders + ")",
                table["rows"],
            )
    for relative, encoded in fixture["files"].items():
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(encoded))
        target.chmod(0o600)
    assert read_token(directory) == PUBLIC_TOKEN
    for descriptor in payload["files"]:
        data = (directory / descriptor["path"]).read_bytes()
        descriptor.update(sha256=sha(data), size=len(data))
    save_handoff(directory, payload)


@pytest.fixture(scope="module")
def portable_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("portable-upgrade") / "bundle"
    build_portable_bundle(directory)
    read_bundle(directory)
    return directory


@pytest.fixture
def bundle(tmp_path: Path, portable_bundle: Path) -> Path:
    directory = tmp_path / "bundle"
    shutil.copytree(portable_bundle, directory)
    return directory


def request_from_record(record: dict[str, Any]) -> DeploymentRequest:
    intent = dict(record["operation"]["request"])
    memory = intent.pop("memory_json")
    if intent["memory_mode"] == "reset" and intent["action"] != "remove":
        intent["memory"] = json.loads(memory)
    return DeploymentRequest.model_validate(intent)


def forbid_execution(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("migration or validation invoked controller software")


def test_complete_civilization_continuity_without_controller_execution(
    bundle: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = tree_hashes(bundle)
    payload = load_handoff(bundle)
    source = decode_session(payload["session"], make_registry())
    destination = tmp_path / "upgraded"
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "Popen", forbid_execution)
        result = migrate(bundle, destination)
        assert validate_world(destination) == result
    assert tree_hashes(bundle) == before
    assert result["committed_tick"] == 76 and result["revision"] == 81
    assert result["paused"] is True
    assert result["snapshot_hash"] == payload["source"]["snapshot_hash"]
    assert result["session_hash"] != payload["source"]["session_hash"]  # explicit argv relocation
    assert not (destination / ".upgrade-incomplete").exists()
    assert (destination / "history").stat().st_mode & 0o777 == 0o700
    assert (destination / "history" / "schema2").stat().st_mode & 0o777 == 0o700
    assert read_token(destination) == PUBLIC_TOKEN
    settings = SettingsStore(destination / "world.sqlite3")
    try:
        assert settings.value.interval == 7.0
        assert settings.value.paused and not settings.value.tick_active
    finally:
        settings.close()
    with Store.open(destination / "world.sqlite3", make_registry()) as store:
        target = store.session
        assert target.snapshot == source.snapshot
        assert target.previous_events == source.previous_events
        assert target.snapshot.world.data.next_entity_id == 5
        assert [
            (d.entity_id, d.software.identity, d.software.version, d.memory_json)
            for d in target.deployments
        ] == [
            (d.entity_id, d.software.identity, d.software.version, d.memory_json)
            for d in source.deployments
        ]
        assert [d.entity_id for d in target.deployments] == [1, 2, 4]
        assert json.loads(target.deployments[-1].memory_json)["visits"] == 7
        for deployment in target.deployments:
            assert deployment.software.command[0] == sys.executable
            assert Path(deployment.software.command[3]).parent == destination / "artifacts"
        assert store.committed_events() == ()
        assert store.replay() == target.snapshot
        assert len(store.operations) == 4
        assert [r.revision for r in store.operations] == [1, 2, 77, 80]
        provenance = result["provenance"]
        assert isinstance(provenance, dict) and isinstance(provenance["source"], dict)
        assert provenance["source"]["origin_hash"] == payload["source"]["origin_hash"]
        assert provenance["source"]["handoff_hash"] == digest(payload)
        assert provenance["source"]["archive_sha256"] == sha(
            (bundle / "world.sqlite3").read_bytes()
        )
        metadata = PlayerStore(destination)
        try:
            player = Player(store, metadata)
            assert player.owned == {1, 2, 4}
            assert 4 in {target.entity_id for target in player.targets().targets}
            assert len(metadata.catalog()) == 6
            assert [entry.model_dump() for entry in metadata.backlog()] == [
                json.loads(row[1]) for row in payload["player"]["backlog"]
            ]
            records = player.records().records
            assert len(records) == 6
            assert [record.operation_id for record in records[:2]] == ["initial:1", "initial:2"]
            assert [record.model_dump() for record in records[2:]] == [
                record["operation"]["result"] for record in payload["operations"]
            ]
        finally:
            metadata.close()
    for descriptor in payload["files"]:
        relative = descriptor["path"]
        assert (destination / "history" / "schema2" / relative).read_bytes() == (
            bundle / relative
        ).read_bytes()
        if relative.startswith("artifacts/"):
            assert (destination / relative).read_bytes() == (bundle / relative).read_bytes()


def test_operation_retries_and_manufactured_local_deployment_survive_new_ticks(
    bundle: Path, tmp_path: Path
) -> None:
    payload = load_handoff(bundle)
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    with Store.open(destination / "world.sqlite3", make_registry()) as store:
        metadata = PlayerStore(destination)
        try:
            player = Player(store, metadata)
            request = request_from_record(payload["operations"][2])
            original = player.deploy(request)
            assert original.model_dump() == payload["operations"][2]["operation"]["result"]
            assert store.revision == 81
            store.advance()
            assert player.deploy(request) == original and store.revision == 82
            changed = request.model_copy(update={"version": "2"})
            with pytest.raises(OperationError, match="operation_id_conflict"):
                player.deploy(changed)
            player.deploy(
                DeploymentRequest(
                    operation_id="remove-after-upgrade",
                    action="remove",
                    entity_id=4,
                    memory_mode="reset",
                )
            )
            assert player.deploy(request) == original
            installed = player.deploy(
                DeploymentRequest(
                    operation_id="install-after-upgrade",
                    action="install",
                    entity_id=4,
                    identity="fixture-scout",
                    version="2",
                    memory_mode="reset",
                    memory={"visits": 40, "notes": ["retained ownership"]},
                )
            )
            assert installed.committed_tick == 77
            store.advance()
            assert json.loads(store.session.deployments[-1].memory_json)["visits"] == 41
            assert store.session.snapshot.world.tick == 78
        finally:
            metadata.close()
    with Store.open(destination / "world.sqlite3", make_registry()) as store:
        receipt = store.operation(
            "scout-install", canonical(payload["operations"][2]["operation"]["request"])
        )
        assert receipt is not None and receipt.revision == 77


def test_immutable_catalog_and_historical_pins_survive_relocation(
    bundle: Path, tmp_path: Path
) -> None:
    payload = load_handoff(bundle)
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    with Store.open(destination / "world.sqlite3", make_registry()) as store:
        metadata = PlayerStore(destination)
        try:
            info = next(
                item
                for item in metadata.catalog()
                if item.identity == "fixture-scout" and item.version == "1"
            )
            source = (destination / "artifacts" / (info.sha256 + ".py")).read_bytes()
            request = PublishRequest(
                identity=info.identity,
                version=info.version,
                memory_schema=info.memory_schema,
                source_base64=base64.b64encode(source + b"# changed\n").decode("ascii"),
            )
            with pytest.raises(OperationError, match="software_version_conflict"):
                metadata.publish(request)
            assert store.revision == 81
        finally:
            metadata.close()
    with sqlite3.connect(destination / "world.sqlite3") as connection:
        checkpoint = json.loads(connection.execute("SELECT payload FROM checkpoints").fetchone()[0])
        inherited = checkpoint["continuity"]["artifacts"]
        for original in payload["pins"]:
            assert original in inherited
            command = original["software"]["command"]
            relocated = {
                **original,
                "software": {
                    **original["software"],
                    "command": [
                        sys.executable,
                        "-I",
                        "-S",
                        str(destination / "artifacts" / Path(command[3]).name),
                    ],
                },
            }
            assert relocated in inherited
        assert len(inherited) > len(payload["pins"])  # explicit current argv bindings coexist


def test_two_independent_destinations_continue_deterministically(
    bundle: Path, tmp_path: Path
) -> None:
    destinations = [tmp_path / "first", tmp_path / "second"]
    for destination in destinations:
        migrate(bundle, destination)
    outcomes = []
    for destination in destinations:
        with Store.open(destination / "world.sqlite3", make_registry()) as store:
            trace = []
            for _ in range(3):
                turn = store.advance()
                trace.append(
                    (
                        hash_snapshot(store.session.snapshot),
                        turn.result.events,
                        [d.memory_json for d in store.session.deployments],
                    )
                )
            assert store.replay() == store.session.snapshot
            assert json.loads(store.session.deployments[-1].memory_json)["visits"] == 10
            outcomes.append(trace)
    assert outcomes[0] == outcomes[1]


def test_upgraded_server_opens_paused_and_resumes_autonomous_execution(
    bundle: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    owner = Coordinator(destination)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(subprocess, "Popen", forbid_execution)
            owner.start()
            with owner._condition:
                assert owner._condition.wait_for(lambda: owner.status().state != "initializing", 5)
            assert owner.status().state == "paused"
            assert owner.status().committed_tick == 76
        owner.submit("interval", interval=0.01).result(5)
        owner.submit("resume").result(5)
        with owner._condition:
            assert owner._condition.wait_for(lambda: (owner.status().committed_tick or 0) > 76, 5)
        owner.submit("pause").result(5)
        assert owner.status().ready and owner.status().state == "paused"
    finally:
        owner.stop()
    result = validate_world(destination)
    assert isinstance(result["committed_tick"], int) and result["committed_tick"] > 76
    assert result["paused"] is True


def test_manufactured_authority_does_not_enable_remote_deployment(
    bundle: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    with Store.open(destination / "world.sqlite3", make_registry()) as store:
        metadata = PlayerStore(destination)
        try:
            player = Player(store, metadata)
            for _ in range(12):
                if 2 not in {target.entity_id for target in player.targets().targets}:
                    break
                store.advance()
            assert player.owned == {1, 2, 4}
            assert 2 not in {target.entity_id for target in player.targets().targets}
            with pytest.raises(OperationError, match="deployment_target_unavailable"):
                player.deploy(
                    DeploymentRequest(
                        operation_id="remote-replace",
                        action="replace",
                        entity_id=2,
                        identity="fixture-scout",
                        version="2",
                        memory_mode="reset",
                    )
                )
        finally:
            metadata.close()


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", 1),
        ("schema_version", True),
        ("format_version", 2),
        ("protocol_version", 4),
        ("ruleset_version", "future-rules"),
        ("server_implementation", "0" * 64),
    ],
)
def test_unsupported_source_versions_leave_bundle_and_destination_untouched(
    bundle: Path, tmp_path: Path, field: str, value: Any
) -> None:
    payload = load_handoff(bundle)
    payload["source"][field] = value
    save_handoff(bundle, payload)
    before = tree_hashes(bundle)
    destination = tmp_path / "upgraded"
    with pytest.raises(PersistenceError):
        migrate(bundle, destination)
    assert not destination.exists() and tree_hashes(bundle) == before


@pytest.mark.parametrize(
    "source", ["axium_runtime/runtime.py", "axium_runtime/__init__.py", "axium_engine/kernel.py"]
)
def test_target_source_drift_rejected_before_upgrade(
    bundle: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    current = implementation_identity()
    assert isinstance(current, dict) and isinstance(current["sources"], dict)
    assert source in current["sources"]
    current["sources"][source] = "0" * 64
    monkeypatch.setattr(upgrade, "implementation_identity", lambda: current)
    with pytest.raises(PersistenceError, match="target gameplay, protocol and runtime sources"):
        migrate(bundle, tmp_path / "upgraded")
    assert not (tmp_path / "upgraded").exists()


@pytest.mark.parametrize("change", ["python", "implementation", "source-bytes"])
def test_unapproved_implementation_and_runtime_rejected(
    bundle: Path, tmp_path: Path, change: str
) -> None:
    payload = load_handoff(bundle)
    identity = payload["source"]["implementation"]
    if change == "source-bytes":
        identity["sources"][next(iter(identity["sources"]))] = "0" * 64
    else:
        identity[change] = "unsupported runtime"
    save_handoff(bundle, payload)
    with pytest.raises(PersistenceError):
        migrate(bundle, tmp_path / "upgraded")
    assert not (tmp_path / "upgraded").exists()


@pytest.mark.parametrize(
    "change",
    [
        "pins",
        "operations",
        "owned",
        "catalog",
        "backlog",
        "session-memory",
        "allocator",
        "source-tick",
        "source-revision",
        "origin",
        "settings",
    ],
)
def test_rehashed_handoff_cannot_omit_or_change_archived_civilization_data(
    bundle: Path, tmp_path: Path, change: str
) -> None:
    payload = load_handoff(bundle)
    if change in ("pins", "operations"):
        payload[change].pop()
    elif change in ("owned", "catalog", "backlog"):
        payload["player"][change].pop()
    elif change == "session-memory":
        payload["session"]["deployments"][-1]["memory_json"] = "null"
        payload["source"]["session_hash"] = digest(payload["session"])
    elif change == "allocator":
        payload["session"]["snapshot"]["world"]["next_entity_id"] = 4
        payload["source"]["session_hash"] = digest(payload["session"])
        payload["source"]["snapshot_hash"] = digest(payload["session"]["snapshot"])
    elif change == "source-tick":
        payload["source"]["tick"] += 1
    elif change == "source-revision":
        payload["source"]["revision"] += 1
    elif change == "origin":
        payload["source"]["origin_hash"] = "0" * 64
    else:
        payload["settings"]["interval"] = 8.0
    save_handoff(bundle, payload)
    before = tree_hashes(bundle)
    with pytest.raises(PersistenceError):
        migrate(bundle, tmp_path / "upgraded")
    assert not (tmp_path / "upgraded").exists()
    assert tree_hashes(bundle) == before


@pytest.mark.parametrize(
    "change",
    [
        "format",
        "migration",
        "extra-field",
        "checksum",
        "path",
        "duplicate-path",
        "missing-file",
        "artifact-bytes",
        "database-bytes",
    ],
)
def test_invalid_handoff_or_file_manifest_rejected(
    bundle: Path, tmp_path: Path, change: str
) -> None:
    payload = load_handoff(bundle)
    if change in ("format", "migration"):
        payload[change] = "unsupported"
    elif change == "extra-field":
        payload["ignored"] = True
    elif change == "path":
        payload["files"][0]["path"] = "../outside"
    elif change == "duplicate-path":
        payload["files"].append(payload["files"][0])
    elif change == "missing-file":
        (bundle / "initialization.json").unlink()
    elif change == "artifact-bytes":
        (bundle / "artifacts" / "gather.py").write_bytes(b"changed")
    elif change == "database-bytes":
        (bundle / "world.sqlite3").write_bytes(b"invalid database")
    save_handoff(bundle, payload)
    if change == "checksum":
        envelope = json.loads((bundle / "handoff.json").read_text())
        envelope["hash"] = "0" * 64
        (bundle / "handoff.json").write_text(canonical(envelope))
    before = tree_hashes(bundle)
    with pytest.raises((PersistenceError, OSError)):
        migrate(bundle, tmp_path / "upgraded")
    assert not (tmp_path / "upgraded").exists() and tree_hashes(bundle) == before


@pytest.mark.parametrize("alias", ["file-symlink", "file-hardlink", "directory-symlink"])
def test_input_aliases_rejected(bundle: Path, tmp_path: Path, alias: str) -> None:
    artifact = bundle / "artifacts" / "gather.py"
    outside = tmp_path / "outside"
    if alias == "directory-symlink":
        (bundle / "artifacts").rename(outside)
        (bundle / "artifacts").symlink_to(outside, target_is_directory=True)
    else:
        outside.write_bytes(artifact.read_bytes())
        artifact.unlink()
        if alias == "file-symlink":
            artifact.symlink_to(outside)
        else:
            os.link(outside, artifact)
    with pytest.raises(PersistenceError):
        migrate(bundle, tmp_path / "upgraded")
    assert not (tmp_path / "upgraded").exists()


@pytest.mark.parametrize(
    "stage", ["after_reservation", "after_database", "before_activation", "after_activation"]
)
def test_process_death_at_import_boundaries_preserves_bundle_and_marks_incomplete_destination(
    bundle: Path, tmp_path: Path, stage: str
) -> None:
    destination = tmp_path / "upgraded"
    before = tree_hashes(bundle)
    script = """import os, sys
from pathlib import Path
from axium_server.upgrade import migrate
stage = sys.argv[3]
def crash(where):
    if where == stage:
        os._exit(79)
migrate(Path(sys.argv[1]), Path(sys.argv[2]), fault=crash)
"""
    process = subprocess.run(
        [sys.executable, "-c", script, str(bundle), str(destination), stage],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert process.returncode == 79, process.stderr
    assert tree_hashes(bundle) == before
    if stage == "after_activation":
        assert validate_world(destination)["paused"] is True
    else:
        assert (destination / ".upgrade-incomplete").exists()
        with pytest.raises(PersistenceError, match="incomplete migration"):
            validate_world(destination)
    with pytest.raises(FileExistsError):
        migrate(bundle, destination)
    # A rejected/incomplete sibling does not poison another fresh destination.
    assert migrate(bundle, tmp_path / "second")["committed_tick"] == 76


def test_existing_destination_is_never_replaced(
    bundle: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "upgraded"
    destination.mkdir()
    sentinel = destination / "keep"
    sentinel.write_text("existing unrelated data")
    with pytest.raises(FileExistsError):
        migrate(bundle, destination)
    assert main(["upgrade", "--bundle", str(bundle), "--data-dir", str(destination)]) == 1
    assert capsys.readouterr().err == f"axium-server: output path already exists: {destination}\n"
    assert sentinel.read_text() == "existing unrelated data"
    assert list(destination.iterdir()) == [sentinel]


@pytest.mark.parametrize("relative", ["same", "child", "parent"])
def test_bundle_and_destination_must_be_disjoint(bundle: Path, relative: str) -> None:
    destination = {"same": bundle, "child": bundle / "child", "parent": bundle.parent}[relative]
    before = tree_hashes(bundle)
    with pytest.raises(PersistenceError, match="separate directories"):
        migrate(bundle, destination)
    assert tree_hashes(bundle) == before


def test_symlink_parent_cannot_hide_destination_inside_bundle(bundle: Path, tmp_path: Path) -> None:
    alias = tmp_path / "bundle-alias"
    alias.symlink_to(bundle, target_is_directory=True)
    before = tree_hashes(bundle)
    with pytest.raises(PersistenceError, match="separate directories"):
        migrate(bundle, alias / "hidden-destination")
    assert tree_hashes(bundle) == before
    assert not (bundle / "hidden-destination").exists()


def test_private_invalid_metadata_is_redacted_from_cli_diagnostics(
    bundle: Path, tmp_path: Path
) -> None:
    payload = load_handoff(bundle)
    row = payload["player"]["backlog"][0]
    entry = json.loads(row[1])
    secret = "PRIVATE-FIXTURE-BACKLOG-CONTENT"
    entry["status"] = secret
    row[1], row[2] = canonical(entry), _digest(canonical(entry))
    with sqlite3.connect(bundle / "world.sqlite3") as connection:
        connection.execute("UPDATE player_backlog SET payload=?,hash=?", (row[1], row[2]))
    descriptor = next(item for item in payload["files"] if item["path"] == "world.sqlite3")
    archive = (bundle / "world.sqlite3").read_bytes()
    descriptor.update(sha256=sha(archive), size=len(archive))
    save_handoff(bundle, payload)
    before = tree_hashes(bundle)
    destination = tmp_path / "upgraded"
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "axium_server",
            "upgrade",
            "--bundle",
            str(bundle),
            "--data-dir",
            str(destination),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert process.returncode == 1
    assert secret not in process.stderr + process.stdout
    assert "invalid" in process.stderr and not process.stdout
    assert not destination.exists() and tree_hashes(bundle) == before


@pytest.mark.parametrize(
    "change", ["receipts", "historical-pin", "memory", "owned", "initial", "source-lineage"]
)
def test_rehashed_target_origin_cannot_drop_source_continuity(
    bundle: Path, tmp_path: Path, change: str
) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    with sqlite3.connect(destination / "world.sqlite3") as connection:
        initial = json.loads(connection.execute("SELECT payload FROM checkpoints").fetchone()[0])
        config = json.loads(connection.execute("SELECT config FROM metadata").fetchone()[0])
        player = json.loads(connection.execute("SELECT payload FROM player_config").fetchone()[0])
        if change == "receipts":
            initial["continuity"]["operations"].pop()
        elif change == "historical-pin":
            artifacts = initial["continuity"]["artifacts"]
            artifacts.remove(
                next(
                    item
                    for item in artifacts
                    if item["software"]["identity"] == "starter-manufacture"
                )
            )
        elif change == "memory":
            initial["session"]["deployments"][-1]["memory_json"] = "null"
        elif change == "owned":
            player["owned"].remove(4)
        elif change == "source-lineage":
            config["migration"]["source"]["origin_hash"] = "a" * 64
        else:
            player["initial"].pop()
        checksum = digest(initial)
        origin = digest({"version": 1, "config": config, "checkpoint_hash": checksum})
        connection.execute(
            "UPDATE checkpoints SET payload=?,hash=?", (canonical(initial), checksum)
        )
        connection.execute(
            "UPDATE metadata SET config=?,origin_hash=?,head_hash=?",
            (canonical(config), origin, origin),
        )
        player["origin_hash"] = origin
        connection.execute(
            "UPDATE player_config SET payload=?,hash=?",
            (canonical(player), _digest(canonical(player))),
        )
    with pytest.raises(PersistenceError):
        validate_world(destination)


@pytest.mark.parametrize("change", ["delete", "alter"])
def test_inherited_inactive_catalog_binding_cannot_disappear(
    bundle: Path, tmp_path: Path, change: str
) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    with sqlite3.connect(destination / "world.sqlite3") as connection:
        if change == "delete":
            connection.execute(
                "DELETE FROM player_software WHERE identity='fixture-factory' AND version='1'"
            )
        else:
            row = list(
                connection.execute(
                    "SELECT identity,version,sha256,memory_schema,filename FROM player_software "
                    "WHERE identity='fixture-factory' AND version='1'"
                ).fetchone()
            )
            row[3] = "changed-memory-schema"
            connection.execute(
                "UPDATE player_software SET memory_schema=?,hash=? WHERE identity=? AND version=?",
                (row[3], _digest(canonical(row)), row[0], row[1]),
            )
    with pytest.raises(PersistenceError):
        validate_world(destination)


def test_new_catalog_publication_remains_valid_after_upgrade(bundle: Path, tmp_path: Path) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    metadata = PlayerStore(destination)
    try:
        metadata.publish(
            PublishRequest(
                identity="future-controller",
                version="1",
                memory_schema="future-memory-v1",
                source_base64=base64.b64encode(b"# independent future software\n").decode("ascii"),
            )
        )
        assert len(metadata.catalog()) == 7
    finally:
        metadata.close()
    assert validate_world(destination)["committed_tick"] == 76


def test_cli_upgrade_and_fresh_process_validation_start_paused(
    bundle: Path, tmp_path: Path
) -> None:
    destination = tmp_path / "upgraded"
    command = [sys.executable, "-m", "axium_server"]
    created = subprocess.run(
        command + ["upgrade", "--bundle", str(bundle), "--data-dir", str(destination)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    validated = subprocess.run(
        command + ["validate", "--data-dir", str(destination)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert json.loads(created.stdout) == json.loads(validated.stdout)
    result = json.loads(validated.stdout)
    assert result["committed_tick"] == 76 and result["revision"] == 81 and result["paused"] is True
    assert result["provenance"] == {
        "migration": "schema2-to-epoch1",
        "version": 1,
        "source": {"revision": 80, "tick": 76},
    }
    assert result["schema_version"] == 3 and result["epoch"] == 1
    assert result["implementation_fingerprint"] == digest(implementation_identity())[:12]


def test_explicit_full_provenance_includes_source_manifest(
    bundle: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "upgraded"
    options = ["--data-dir", str(destination), "--full-provenance"]
    assert main(["upgrade", "--bundle", str(bundle), *options]) == 0
    created = json.loads(capsys.readouterr().out)
    assert main(["validate", *options]) == 0
    assert json.loads(capsys.readouterr().out) == created == validate_world(destination)
    assert (
        created["provenance"]["source"]["implementation"]
        == load_handoff(bundle)["source"]["implementation"]
    )
    assert main(["inspect", "--data-dir", str(destination)]) == 0
    inspected = json.loads(capsys.readouterr().out)
    for key in ("schema_version", "epoch", "implementation_fingerprint"):
        assert inspected[key] == created[key]


@pytest.mark.parametrize("relative", ["handoff.json", "world.sqlite3"])
def test_retained_source_evidence_is_required_for_validation(
    bundle: Path, tmp_path: Path, relative: str
) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    (destination / "history" / "schema2" / relative).write_bytes(b"changed archive")
    with pytest.raises(PersistenceError):
        validate_world(destination)


def test_player_views_do_not_expose_privileged_upgrade_state(bundle: Path, tmp_path: Path) -> None:
    destination = tmp_path / "upgraded"
    migrate(bundle, destination)
    with Store.open(destination / "world.sqlite3", make_registry()) as store:
        metadata = PlayerStore(destination)
        try:
            player = Player(store, metadata)
            views = [
                player.observation().model_dump_json(),
                player.targets().model_dump_json(),
                player.records().model_dump_json(),
            ]
            for view in views:
                for hidden in (
                    "memory_json",
                    "handoff_hash",
                    "archive_sha256",
                    "executable_sha256",
                    "private/tmp",
                    "retained ownership",
                    PUBLIC_TOKEN,
                ):
                    assert hidden not in view
            assert "manufactured at home" not in "".join(views)
        finally:
            metadata.close()
