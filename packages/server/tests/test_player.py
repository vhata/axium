"""Real durable player operations and their home-base information boundary."""

import base64
import hashlib
import json
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

import pytest
from fastapi.testclient import TestClient

from axium_persistence import OperationReceipt, Store, hash_session, hash_snapshot
from axium_rules.combat import make_registry
from axium_server import player_store as metadata_module
from axium_server.app import create_app
from axium_server.coordinator import Coordinator
from axium_server.models import OperationError
from axium_server.player import Player
from axium_server.player_models import BacklogRequest, DeploymentRequest, PublishRequest, WireModel
from axium_server.player_store import PlayerStore
from axium_server.starter import initialize

COUNTER = b"""import json, sys
r = json.load(sys.stdin)
m = r["memory"] or {"count": 0}
m["count"] += 1
print(json.dumps({"protocol_version":5,"actions":[],"memory":m}))
"""


def publication(
    source: bytes = COUNTER, *, version: str = "1", schema: str = "counter-v1"
) -> PublishRequest:
    return PublishRequest(
        identity="counter",
        version=version,
        memory_schema=schema,
        source_base64=base64.b64encode(source).decode("ascii"),
    )


def start(path: Path) -> Coordinator:
    owner = Coordinator(path)
    owner.start()
    with owner._condition:
        assert owner._condition.wait_for(lambda: owner.status().state != "initializing", 5)
    assert owner.status().ready, owner.status()
    return owner


def send(owner: Coordinator, name: str, payload: str = "{}") -> dict[str, object]:
    return owner.submit_player(name, payload).result(5).model_dump()


def install(
    owner: Coordinator,
    operation: str,
    *,
    version: str = "1",
    mode: Literal["reset", "retain"] = "reset",
    entity: int = 1,
    action: Literal["install", "replace", "remove"] = "replace",
) -> dict[str, object]:
    request = DeploymentRequest(
        operation_id=operation,
        action=action,
        entity_id=entity,
        identity="counter",
        version=version,
        memory_mode=mode,
    )
    return send(owner, "deploy", request.model_dump_json(exclude_unset=True))


def test_immutable_catalog_conflicts_and_restart(tmp_path: Path) -> None:
    initialize(tmp_path)
    metadata = PlayerStore(tmp_path)
    try:
        info = metadata.publish(publication())
        assert info.sha256 == hashlib.sha256(COUNTER).hexdigest()
        assert metadata.publish(publication()) == info
        blob = tmp_path / "artifacts" / (info.sha256 + ".py")
        assert blob.read_bytes() == COUNTER
        assert blob.stat().st_mode & 0o222 == 0
        with pytest.raises(OperationError, match="software_version_conflict"):
            metadata.publish(publication(COUNTER + b"# changed\n"))
        with pytest.raises(OperationError, match="software_version_conflict"):
            metadata.publish(publication(schema="different"))
        metadata.publish(publication(COUNTER + b"# v2\n", version="2"))
    finally:
        metadata.close()
    reopened = PlayerStore(tmp_path)
    try:
        assert [(item.identity, item.version) for item in reopened.catalog()][:2] == [
            ("counter", "1"),
            ("counter", "2"),
        ]
    finally:
        reopened.close()


@pytest.mark.parametrize(
    "source", [b"", b"\xff", b"def broken(:", b"\x00", b"\xef\xbb\xbf \n", b"# coding: unknown\n"]
)
def test_malformed_source_is_not_published(tmp_path: Path, source: bytes) -> None:
    initialize(tmp_path)
    metadata = PlayerStore(tmp_path)
    try:
        with pytest.raises(OperationError, match="invalid_artifact"):
            metadata.publish(publication(source))
        assert len(metadata.catalog()) == 2
    finally:
        metadata.close()


def test_parser_overflow_rejects_only_the_publication(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = Coordinator(tmp_path)
    token = (tmp_path / "management.token").read_text().strip()
    with TestClient(
        create_app(tmp_path, coordinator=owner), headers={"Authorization": "Bearer " + token}
    ) as client:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().ready, 5)
        # CPython 3.12 reports parser stack exhaustion as MemoryError.
        body = publication(b"not " * 100_000 + b"True\n").model_dump()
        response = client.post("/player/software", json=body)
        assert response.status_code == 422
        assert response.json() == {"error": "invalid_artifact"}
        assert owner.status().ready
        assert client.post("/player/software", json=publication().model_dump()).status_code == 200


def test_utf8_signature_is_preserved_and_runs(tmp_path: Path) -> None:
    initialize(tmp_path)
    source = b"\xef\xbb\xbf" + COUNTER
    owner = start(tmp_path)
    try:
        info = send(owner, "publish", publication(source).model_dump_json())
        assert info["sha256"] == hashlib.sha256(source).hexdigest()
        install(owner, "with-signature")
        owner.submit("step").result(5)
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert json.loads(store.session.deployments[0].memory_json) == {"count": 1}


def test_non_tick_activation_explicit_memory_and_durable_retries(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        send(owner, "publish", publication().model_dump_json())
        first = install(owner, "activation")
        assert first["committed_tick"] == 0
        assert owner.status().committed_tick == 0
        owner.submit("step").result(5)
        assert install(owner, "activation") == first
        send(owner, "publish", publication(COUNTER + b"# second\n", version="2").model_dump_json())
        install(owner, "retain", version="2", mode="retain")
        owner.submit("step").result(5)
        with pytest.raises(OperationError, match="operation_id_conflict"):
            install(owner, "activation", version="2")
        assert owner.status().ready
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert json.loads(store.session.deployments[0].memory_json) == {"count": 2}
        before = hash_session(store.session)
        assert store.replay() == store.session.snapshot
    owner = start(tmp_path)
    try:
        assert install(owner, "activation") == first
        assert owner.status().committed_tick == 2
        install(owner, "reset", version="2")
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert store.session.deployments[0].memory_json == "null"
        assert store.session.snapshot.world.tick == 2
        assert hash_session(store.session) != before


def test_incompatible_memory_and_unavailable_targets_do_not_fail_world(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        send(owner, "publish", publication().model_dump_json())
        with pytest.raises(OperationError, match="incompatible_memory"):
            install(owner, "bad-retain", mode="retain")
        # Absent, non-owned deposit and remote worker have identical coarse errors.
        for target in (3, 999):
            with pytest.raises(OperationError, match="deployment_target_unavailable"):
                install(owner, f"hidden-{target}", entity=target)
        for _ in range(20):
            owner.submit("step").result(5)
            targets = send(owner, "targets")["targets"]
            assert isinstance(targets, list)
            if 2 not in {item["entity_id"] for item in targets}:
                break
        with pytest.raises(OperationError, match="deployment_target_unavailable"):
            install(owner, "remote", entity=2)
        assert owner.status().ready
        assert owner.status().committed_tick is not None
    finally:
        owner.stop()


def test_backlog_desired_state_persists_without_ticks(tmp_path: Path) -> None:
    initialize(tmp_path)
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        before = hash_session(store.session)
    owner = start(tmp_path)
    try:
        body = {
            "entry_id": "investigation",
            "entry": BacklogRequest(
                title="Check return policy", references=["entity:999999", "observation:0"]
            ).model_dump(),
        }
        first = send(owner, "backlog_put", json.dumps(body))
        assert first == send(owner, "backlog_put", json.dumps(body))
        body["entry"] = BacklogRequest(title="Check return policy", status="closed").model_dump()
        assert send(owner, "backlog_put", json.dumps(body))["status"] == "closed"
        assert owner.status().committed_tick == 0
    finally:
        owner.stop()
    owner = start(tmp_path)
    try:
        assert send(owner, "backlog_get", '{"entry_id":"investigation"}')["status"] == "closed"
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert hash_session(store.session) == before


def test_concurrent_same_operation_installs_once(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        send(owner, "publish", publication().model_dump_json())
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: install(owner, "same-operation"), range(16)))
        assert all(item == results[0] for item in results)
        assert owner.status().committed_tick == 0
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert store.revision == 1
        assert len(store.operations) == 1


def test_authenticated_api_schema_and_observation_allowlist(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = Coordinator(tmp_path)
    token = (tmp_path / "management.token").read_text().strip()
    with TestClient(create_app(tmp_path, coordinator=owner)) as client:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().ready, 5)
        assert client.get("/livez").status_code == 200
        assert client.get("/readyz").status_code == 200
        for route in ("/status", "/player/software", "/player/observation"):
            assert client.get(route).status_code == 401
        assert client.post("/player/software", json=publication().model_dump()).status_code == 401
        client.headers["Authorization"] = "Bearer " + token
        response = client.get("/player/observation")
        assert response.status_code == 200
        value = response.json()
        assert set(value) == {"tick", "home_entity_id", "capabilities", "observation"}
        assert "memory" not in value and "memory" not in value["observation"]
        assert {item["entity_id"] for item in value["observation"]["camera"]["entities"]} == {2}
        for route in ("/player/observation/2", "/player/memories", "/journal", "/world"):
            assert client.get(route).status_code == 404
        for field in ("identity", "version", "memory_schema"):
            body = publication().model_dump()
            body[field] = "../outside"
            assert client.post("/player/software", json=body).status_code == 422
        assert client.post("/player/software", json=publication().model_dump()).status_code == 200
        duplicate = client.post(
            "/player/software",
            content='{"identity":"one","identity":"two"}',
            headers={"Content-Type": "application/json"},
        )
        assert duplicate.status_code == 422
        schema = client.get("/openapi.json").json()
        assert schema["paths"]["/player/software"]["post"]["security"] == [{"HTTPBearer": []}]
        assert not any(
            word in json.dumps(client.get("/player/deployments").json())
            for word in ("/artifacts", "memory_json", "command", "alive")
        )


@pytest.mark.parametrize("change", ["missing", "changed"])
def test_published_artifact_failure_never_resets_world(tmp_path: Path, change: str) -> None:
    initialize(tmp_path)
    metadata = PlayerStore(tmp_path)
    try:
        info = metadata.publish(publication())
    finally:
        metadata.close()
    blob = tmp_path / "artifacts" / (info.sha256 + ".py")
    if change == "missing":
        blob.unlink()
    else:
        blob.chmod(0o600)
        blob.write_bytes(b"# changed")
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        before = hash_snapshot(store.session.snapshot)
    owner = Coordinator(tmp_path)
    owner.start()
    try:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().state == "failed", 5)
        assert owner.status().error_code == "software_unavailable"
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert hash_snapshot(store.session.snapshot) == before


def test_player_configuration_corruption_is_not_repaired(tmp_path: Path) -> None:
    initialize(tmp_path)
    with sqlite3.connect(tmp_path / "world.sqlite3") as connection:
        connection.execute("UPDATE player_config SET payload='{}'")
    owner = Coordinator(tmp_path)
    owner.start()
    try:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().state == "failed", 5)
        assert owner.status().error_code == "invalid_initialization"
    finally:
        owner.stop()


def test_management_traffic_cannot_starve_an_overdue_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path, paused=False)
    clock = [100.0]
    owner = Coordinator(tmp_path, clock=lambda: clock[0])
    entered, release = threading.Event(), threading.Event()
    calls: list[int] = []
    original = Player.command

    def blocked(self: Player, command: str, payload: str) -> WireModel:
        calls.append(self.store.session.snapshot.world.tick)
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
        return original(self, command, payload)

    monkeypatch.setattr(Player, "command", blocked)
    owner.start()
    try:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().ready, 5)
        first = owner.submit_player("observation")
        assert entered.wait(5)
        pending = [owner.submit_player("observation") for _ in range(40)]
        with owner._condition:
            clock[0] = 105.0
            release.set()
            owner._condition.notify_all()
        first.result(5)
        for future in pending:
            future.result(5)
        assert calls[:16] == [0] * 16
        assert calls[16:] == [1] * 25
        assert owner.submit("pause").result(5).committed_tick == 1
    finally:
        release.set()
        owner.stop()


@pytest.mark.parametrize("stage", ["before_commit", "after_commit"])
def test_ambiguous_activation_latches_failure_and_recovers_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    send(owner, "publish", publication().model_dump_json())
    original = Store.manage

    def fault(where: str) -> None:
        if where == stage:
            raise OSError("private injected management commit failure")

    def failing(self: Store, *args: Any, **kwargs: Any) -> OperationReceipt:
        return original(self, *args, fault=fault, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Store, "manage", failing)
        try:
            with pytest.raises(OperationError, match="world_failed"):
                install(owner, "uncertain")
            assert owner.status().state == "failed"
            assert owner.status().committed_tick == 0
            with pytest.raises(OperationError, match="world_unavailable"):
                owner.submit("step").result(5)
        finally:
            owner.stop()
    owner = start(tmp_path)
    try:
        assert owner.status().state == "paused"
        receipt = install(owner, "uncertain")
        assert receipt["revision"] == 1
        owner.submit("step").result(5)
        assert install(owner, "uncertain") == receipt
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert len(store.operations) == 1
        assert json.loads(store.session.deployments[0].memory_json) == {"count": 1}


def test_remove_reinstall_and_retry_do_not_restore_old_memory(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        send(owner, "publish", publication().model_dump_json())
        first = install(owner, "first")
        owner.submit("step").result(5)
        request = DeploymentRequest(
            operation_id="remove", action="remove", entity_id=1, memory_mode="reset"
        )
        removed = send(owner, "deploy", request.model_dump_json(exclude_unset=True))
        assert removed["software"] is None
        assert install(owner, "first") == first
        assert send(owner, "deploy", request.model_dump_json(exclude_unset=True)) == removed
        install(owner, "fresh", action="install")
        owner.submit("step").result(5)
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        assert json.loads(store.session.deployments[0].memory_json) == {"count": 1}


def test_manufactured_unit_is_discovered_and_serviced_after_restart(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        for _ in range(90):
            owner.submit("step").result(5)
        targets = send(owner, "targets")["targets"]
        assert isinstance(targets, list)
        newborn = next(item["entity_id"] for item in targets if item["entity_id"] not in (1, 2))
    finally:
        owner.stop()
    owner = start(tmp_path)
    try:
        send(owner, "publish", publication().model_dump_json())
        result = install(owner, "newborn", entity=newborn, action="install")
        assert result["committed_tick"] == 90
        owner.submit("step").result(5)
    finally:
        owner.stop()
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        deployment = next(d for d in store.session.deployments if d.entity_id == newborn)
        assert json.loads(deployment.memory_json) == {"count": 1}


@pytest.mark.parametrize("depth", [62, 63, 64, 80, 150, 200, 400])
def test_memory_depth_boundary_never_latches_invalid_input_as_failure(
    tmp_path: Path, depth: int
) -> None:
    initialize(tmp_path)
    owner = Coordinator(tmp_path)
    token = (tmp_path / "management.token").read_text().strip()
    memory: object = None
    for _ in range(depth):
        memory = [memory]
    with TestClient(
        create_app(tmp_path, coordinator=owner), headers={"Authorization": "Bearer " + token}
    ) as client:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().ready, 5)
        body = {
            "operation_id": "deep",
            "action": "replace",
            "entity_id": 1,
            "identity": "starter-manufacture",
            "version": "3",
            "memory_mode": "reset",
            "memory": memory,
        }
        response = client.post("/player/deployments", json=body)
        assert response.status_code == (200 if depth <= 63 else 422)
        assert owner.status().state == "paused"
        assert owner.status().committed_tick == 0
        if depth <= 63:
            assert client.post("/player/deployments", json=body).json() == response.json()
            assert client.post("/step", json={}).status_code == 200
        else:
            assert response.json() == {"error": "invalid_memory"}
            assert client.get("/player/targets").status_code == 200
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        if depth > 63:
            assert store.revision == 0 and not store.operations


@pytest.mark.parametrize("stage", ["after_rename", "after_catalog"])
def test_publication_process_crash_has_safe_matching_retry(tmp_path: Path, stage: str) -> None:
    initialize(tmp_path)
    program = """import os, sys
from pathlib import Path
from axium_server.player_store import PlayerStore
from axium_server.player_models import PublishRequest
original = os.rename
def interrupt(source, target):
    original(source, target)
    os._exit(71)
if sys.argv[2] == "after_rename":
    os.rename = interrupt
store = PlayerStore(Path(sys.argv[1]))
store.publish(PublishRequest.model_validate_json(sys.argv[3]))
os._exit(72)
"""
    child = subprocess.run(
        [sys.executable, "-c", program, str(tmp_path), stage, publication().model_dump_json()],
        capture_output=True,
        timeout=10,
    )
    assert child.returncode == (71 if stage == "after_rename" else 72), child.stderr.decode()
    metadata = PlayerStore(tmp_path)
    try:
        result = metadata.publish(publication())
        path = tmp_path / "artifacts" / (result.sha256 + ".py")
        assert path.read_bytes() == COUNTER and path.stat().st_nlink == 1
        assert metadata.publish(publication()) == result
    finally:
        metadata.close()


def test_retained_orphan_directory_is_synced_before_catalog_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initialize(tmp_path)
    digest = hashlib.sha256(COUNTER).hexdigest()
    (tmp_path / "artifacts" / (digest + ".py")).write_bytes(COUNTER)
    order: list[str] = []
    original = metadata_module._sync_directory

    def sync(path: Path) -> None:
        original(path)
        order.append("sync")

    monkeypatch.setattr(metadata_module, "_sync_directory", sync)
    metadata = PlayerStore(tmp_path)
    try:
        metadata._connection.set_trace_callback(lambda statement: order.append(statement))
        metadata.publish(publication())
        insertion = next(
            index
            for index, item in enumerate(order)
            if item.startswith("INSERT INTO player_software")
        )
        assert order.index("sync") < insertion < order.index("COMMIT")
    finally:
        metadata.close()


def test_player_operation_identity_cannot_collide_with_initial_knowledge(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        send(owner, "publish", publication().model_dump_json())
        install(owner, "initial-1")
        records = send(owner, "deployments")["records"]
        assert isinstance(records, list)
        identities = [record["operation_id"] for record in records]
        assert len(identities) == len(set(identities)) == 3
    finally:
        owner.stop()


def test_bad_player_command_never_fails_owner(tmp_path: Path) -> None:
    initialize(tmp_path)
    owner = start(tmp_path)
    try:
        for name, payload in (
            ("deploy", '{"memory":' + "[" * 200 + "null" + "]" * 200 + "}"),
            ("publish", "{}"),
            ("backlog_put", '{"entry_id":"x","entry":{}}'),
            ("missing", "{}"),
        ):
            with pytest.raises(OperationError, match="invalid_request"):
                send(owner, name, payload)
        assert owner.submit("step").result(5).committed_tick == 1
    finally:
        owner.stop()
