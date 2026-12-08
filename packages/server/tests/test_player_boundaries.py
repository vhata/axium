"""HTTP player knowledge stays at home while trusted test worlds keep advancing."""

import hashlib
import json
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from axium_engine import Simulation
from axium_persistence import Session, Store, Turn
from axium_persistence.codec import JSON, canonical
from axium_rules import PreparedTick, RulesWorld
from axium_rules.combat import (
    PROTECTION,
    STRUCTURE,
    WEAPON,
    WRECKAGE,
    Protection,
    Structure,
    Weapon,
    make_registry,
)
from axium_rules.messages import RadioMessage
from axium_rules.radio import RADIO, Radio
from axium_rules.resources import BATTERY, Battery
from axium_rules.spatial import (
    CAMERA,
    NONBLOCKING,
    POSITION,
    WALKING,
    Camera,
    Nonblocking,
    Position,
    Walking,
)
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from axium_server.app import create_app
from axium_server.coordinator import Coordinator
from axium_server.ownership import WorldLease
from axium_server.player import Player
from axium_server.player_models import WireModel
from axium_server.player_store import initialize_player
from axium_server.settings import initialize_settings

# This standalone fixture program uses only its legitimate request and memory.
PROGRAM = b"""import json, sys
r = json.load(sys.stdin)
m = r["memory"] or {}
actions = m.get("plans", {}).get(str(r["tick"]), [])
m["count"] = m.get("count", 0) + 1
print(json.dumps({"protocol_version": 5, "actions": actions, "memory": m}))
"""


def create_world(
    directory: Path, *, moving: bool = False, attack_tick: int = 0, radio_cohorts: bool = False
) -> None:
    """Trusted developer setup; no HTTP route or controller can do these edits."""
    artifacts = directory / "artifacts"
    artifacts.mkdir()
    script = artifacts / (hashlib.sha256(PROGRAM).hexdigest() + ".py")
    script.write_bytes(PROGRAM)
    script.chmod(0o400)
    software = Software("boundary-controller", "1", (sys.executable, "-I", "-S", str(script)))
    world = RulesWorld(terrain=GridTerrain(9, (True,) * 81))
    world, home = world.create_entity(
        (
            POSITION.make(Position(1, 1)),
            NONBLOCKING.make(Nonblocking()),
            CAMERA.make(Camera(2)),
            RADIO.make(Radio(8)),
            STRUCTURE.make(Structure(), integrity=4, max_integrity=4),
            PROTECTION.make(Protection()),
        )
    )
    world, victim = world.create_entity(
        (
            POSITION.make(Position(2, 1)),
            WALKING.make(Walking()),
            BATTERY.make(Battery(20, 20)),
            STRUCTURE.make(Structure()),
            RADIO.make(Radio(8)),
        )
    )
    world, remote = world.create_entity(
        (
            POSITION.make(Position(7, 7)),
            RADIO.make(Radio(8)),
            STRUCTURE.make(Structure()),
        )
    )
    world, unowned = world.create_entity((POSITION.make(Position(1, 2)), RADIO.make(Radio(8))))
    world, attacker = world.create_entity(
        (
            POSITION.make(Position(4, 2) if moving else Position(2, 2)),
            CAMERA.make(Camera(3)),
            WEAPON.make(Weapon(1, damage=1, energy_cost=1)),
            BATTERY.make(Battery(20, 20)),
            RADIO.make(Radio(8)),
            STRUCTURE.make(Structure()),
        )
    )
    world, distant = world.create_entity((POSITION.make(Position(1, 3)), RADIO.make(Radio(8))))
    assert (home, victim, remote, unowned, attacker, distant) == (1, 2, 3, 4, 5, 6)
    plans: dict[str, JSON] = {}
    if moving:
        plans = {
            "0": [{"action": "move", "arguments": {"dx": 1, "dy": 0}}],
            "1": [{"action": "move", "arguments": {"dx": 1, "dy": 0}}],
        }
    attack: dict[str, JSON] = {
        str(attack_tick): [
            {"action": "attack", "arguments": {"target": victim, "component": "structure"}}
        ]
    }
    if radio_cohorts:
        world = replace(
            world,
            received_messages=(
                RadioMessage(remote, home, 0, 2, '{"tag":"home-delivered"}'),
                RadioMessage(attacker, unowned, 0, 2, '{"tag":"other-delivered"}'),
            ),
            pending_messages=(
                RadioMessage(remote, home, 1, 3, '{"tag":"home-pending"}'),
                RadioMessage(attacker, unowned, 1, 3, '{"tag":"other-pending"}'),
            ),
        )
    registry = make_registry()
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=19, ruleset_version=registry.version, transition=registry.transition
    )
    snapshot = simulation.snapshot()
    if radio_cohorts:
        snapshot = replace(snapshot, world=replace(snapshot.world, tick=2))
    session = Session(
        snapshot,
        (
            Deployment(home, software, '{"secret":"HOME_MEMORY_SECRET"}'),
            Deployment(
                victim, software, canonical({"plans": plans, "secret": "VICTIM_MEMORY_SECRET"})
            ),
            Deployment(remote, software, '{"secret":"REMOTE_MEMORY_SECRET"}'),
            Deployment(attacker, software, canonical({"plans": attack})),
            Deployment(distant, software),
        ),
    )
    # The unowned entity never enters the initialized deployment roster.
    with (
        WorldLease(directory) as lease,
        Store.create(directory / "world.sqlite3", session, registry),
    ):
        lease.lock_database()
        initialize_settings(directory / "world.sqlite3", paused=True)
        initialize_player(directory, session)


@contextmanager
def api(
    directory: Path, owner: Coordinator | None = None
) -> Iterator[tuple[TestClient, Coordinator]]:
    owner = Coordinator(directory) if owner is None else owner
    token = (directory / "management.token").read_text().strip()
    with TestClient(create_app(directory, coordinator=owner)) as client:
        with owner._condition:
            assert owner._condition.wait_for(lambda: owner.status().state != "initializing", 5)
        assert owner.status().ready, owner.status()
        client.headers["Authorization"] = "Bearer " + token
        yield client, owner


def replacement(operation: str, target: int = 2) -> dict[str, object]:
    return {
        "operation_id": operation,
        "action": "replace",
        "entity_id": target,
        "identity": "boundary-controller",
        "version": "1",
        "memory_mode": "retain",
    }


def test_home_http_observation_exposes_only_current_delivered_recipient_messages(
    tmp_path: Path,
) -> None:
    create_world(tmp_path, attack_tick=99, radio_cohorts=True)
    with api(tmp_path) as (client, _):
        response = client.get("/player/observation")
        assert response.status_code == 200
        current = response.json()
        assert current["tick"] == 2
        assert current["observation"]["radio"]["messages"] == [
            {"sender": 3, "sent_tick": 0, "payload": {"tag": "home-delivered"}}
        ]
        assert client.get("/player/observation").json() == current
        assert all(
            value not in response.text
            for value in (
                "home-pending",
                "other-delivered",
                "other-pending",
                "MEMORY_SECRET",
                "pending_messages",
            )
        )
        assert client.post("/step", json={}).status_code == 200
        delivered = client.get("/player/observation").json()
        assert delivered["tick"] == 3
        assert delivered["observation"]["radio"]["messages"] == [
            {"sender": 3, "sent_tick": 1, "payload": {"tag": "home-pending"}}
        ]
        assert client.post("/step", json={}).status_code == 200
        assert client.get("/player/observation").json()["observation"]["radio"]["messages"] == []
        assert client.get("/player/observation/4").status_code == 404
        assert client.get("/player/messages/history").status_code == 404


def test_unavailable_targets_have_identical_http_error_without_hidden_state(tmp_path: Path) -> None:
    create_world(tmp_path)
    with api(tmp_path) as (client, _):
        assert client.post("/step", json={}).status_code == 200
        visible = {
            item["entity_id"]
            for item in client.get("/player/observation").json()["observation"]["camera"][
                "entities"
            ]
        }
        # Wreckage, unowned and out-of-service-range entities are actually visible.
        assert {2, 4, 6} <= visible and 3 not in visible
        available = {item["entity_id"] for item in client.get("/player/targets").json()["targets"]}
        assert not ({2, 3, 4, 6} & available)
        replies = []
        for identity in (4, 2, 6, 3, 999):
            response = client.post(
                "/player/deployments", json=replacement(f"probe-{identity}", identity)
            )
            replies.append((response.status_code, response.json()))
        assert replies == [(409, {"error": "deployment_target_unavailable"})] * 5
        assert client.get("/status").json()["ready"]
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        destroyed = store.session.snapshot.world.data.get_entity(2)
        assert destroyed is not None and destroyed.get_component(WRECKAGE) is not None
        assert not store.operations


def test_initial_and_receipt_knowledge_survives_remote_structural_retirement(
    tmp_path: Path,
) -> None:
    create_world(tmp_path, moving=True, attack_tick=2)
    request = replacement("before-expedition")
    with api(tmp_path) as (client, _):
        receipt = client.post("/player/deployments", json=request)
        assert receipt.status_code == 200
        recorded = client.get("/player/deployments").json()
        # Five initial installations plus this acknowledgement.
        assert len(recorded["records"]) == 6
        for record in recorded["records"]:
            assert set(record) == {
                "operation_id",
                "revision",
                "committed_tick",
                "entity_id",
                "action",
                "software",
                "memory_mode",
            }
        for _ in range(2):
            assert client.post("/step", json={}).status_code == 200
        before = client.get("/player/observation").json()
        assert 2 not in {item["entity_id"] for item in before["observation"]["camera"]["entities"]}
        assert client.post("/step", json={}).status_code == 200
        after = client.get("/player/observation").json()
        assert before["observation"] == after["observation"]
        assert client.get("/player/deployments").json() == recorded
        serialized = json.dumps(recorded)
        assert all(
            value not in serialized
            for value in (
                "alive",
                "retired",
                "memory_json",
                "MEMORY_SECRET",
                "position",
                "integrity",
                "command",
                str(tmp_path),
            )
        )
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        world = store.session.snapshot.world.data
        retired = world.get_entity(2)
        assert retired is not None and retired.get_component(WRECKAGE) is not None
        assert retired.get_component(POSITION) == Position(4, 1)
        assert 2 not in {deployment.entity_id for deployment in store.session.deployments}
    with api(tmp_path) as (client, _):
        assert client.get("/player/deployments").json() == recorded
        assert client.post("/player/deployments", json=request).json() == receipt.json()
        assert "MEMORY_SECRET" not in client.get("/player/observation").text


def test_deployment_checks_eligibility_after_the_tick_ahead_of_it_commits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_world(tmp_path, moving=True, attack_tick=99)
    entered, release = threading.Event(), threading.Event()
    advance = Store.advance

    def blocked(self: Store, *args: Any, **kwargs: Any) -> Turn:
        entered.set()
        assert release.wait(5)
        return advance(self, *args, **kwargs)

    monkeypatch.setattr(Store, "advance", blocked)
    with api(tmp_path) as (client, owner), ThreadPoolExecutor(max_workers=2) as requests:
        assert 2 in {item["entity_id"] for item in client.get("/player/targets").json()["targets"]}
        step = requests.submit(client.post, "/step", json={})
        assert entered.wait(5)
        deploy = requests.submit(client.post, "/player/deployments", json=replacement("queued"))
        try:
            with owner._condition:
                assert owner._condition.wait_for(
                    lambda: any(item.command == "deploy" for item in owner._queue), 5
                )
            assert not deploy.done()
        finally:
            release.set()
        assert step.result(5).json()["committed_tick"] == 1
        response = deploy.result(5)
        assert response.status_code == 409 and response.json() == {
            "error": "deployment_target_unavailable"
        }
        assert len(client.get("/player/deployments").json()["records"]) == 5
    with Store.open(tmp_path / "world.sqlite3", make_registry()) as store:
        entity = store.session.snapshot.world.data.get_entity(2)
        assert entity is not None and entity.get_component(POSITION) == Position(3, 1)
        assert not store.operations


def test_front_pause_wins_when_management_burst_reaches_overdue_tick_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_world(tmp_path, attack_tick=99)
    clock = [100.0]
    owner = Coordinator(tmp_path, clock=lambda: clock[0])
    entered, release = threading.Event(), threading.Event()
    command = Player.command
    calls = 0

    def blocked(self: Player, name: str, payload: str) -> WireModel:
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            assert release.wait(5)
        return command(self, name, payload)

    monkeypatch.setattr(Player, "command", blocked)
    with api(tmp_path, owner):
        assert owner.submit("resume").result(5).state == "running"
        # Resume counts as one admitted command. Fifteen reads reach the burst
        # boundary exactly, leaving pause first in FIFO order when time is due.
        first = owner.submit_player("observation")
        assert entered.wait(5)
        pending = [owner.submit_player("observation") for _ in range(14)]
        pause = owner.submit("pause")
        later = owner.submit_player("observation")
        with owner._condition:
            clock[0] = 105.0
            release.set()
            owner._condition.notify_all()
        first.result(5)
        for future in pending:
            future.result(5)
        assert pause.result(5).state == "paused"
        assert pause.result(5).committed_tick == 0
        assert later.result(5).model_dump()["tick"] == 0
        assert owner.status().committed_tick == 0
