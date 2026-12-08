"""Explicit trusted construction of the small autonomous starter civilization."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from importlib.resources import files
from pathlib import Path
from typing import Literal

from axium_engine import Simulation
from axium_persistence import Session, Store
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.combat import PROTECTION, STRUCTURE, Protection, Structure, make_registry
from axium_rules.resources import (
    CHARGER,
    DEPOSIT,
    FABRICATOR,
    STORAGE,
    UNIT_BATTERY_CAPACITY,
    Charger,
    Deposit,
    Fabricator,
    Storage,
    worker_components,
)
from axium_rules.spatial import CAMERA, NONBLOCKING, POSITION, Camera, Nonblocking, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from axium_server.ownership import WorldLease
from axium_server.player_store import initialize_player
from axium_server.settings import initialize_settings, validate_interval

SCENARIO = "starter-v1"
DEFAULT_SEED = 11
SOFTWARE_VERSION = "3"
SOFTWARE_NAMES = ("gather", "manufacture")


def artifact_bytes(name: str) -> bytes:
    if name not in SOFTWARE_NAMES:
        raise ValueError("unsupported starter software")
    return files("axium_server.bundled").joinpath(f"{name}.py").read_bytes()


def _write_new(path: Path, payload: bytes) -> None:
    """Exclusive durable creation; read-only is accidental-edit protection only."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def make_session(artifact_dir: Path, *, seed: int = DEFAULT_SEED) -> tuple[Session, Registry]:
    """Construct trusted initial state; terrain is fixed, seed is the engine RNG seed."""
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    artifact_dir = artifact_dir.resolve()

    def software(name: Literal["gather", "manufacture"]) -> Software:
        return Software(
            f"starter-{name}",
            SOFTWARE_VERSION,
            (sys.executable, "-I", "-S", str(artifact_dir / f"{name}.py")),
        )

    home = Position(1, 7)
    floor = {(x, 7) for x in range(1, 13)} | {(x, y) for x in range(1, 4) for y in range(6, 9)}
    terrain = GridTerrain(15, tuple((x, y) in floor for y in range(15) for x in range(15)))
    world, base = RulesWorld(terrain=terrain).create_entity(
        (
            POSITION.make(home),
            NONBLOCKING.make(Nonblocking()),
            CAMERA.make(Camera(2)),
            STORAGE.make(Storage(0, 40)),
            CHARGER.make(Charger(6)),
            FABRICATOR.make(Fabricator()),
            PROTECTION.make(Protection()),
            STRUCTURE.make(Structure(), integrity=4, max_integrity=4),
        )
    )
    world, worker = world.create_entity(
        (*worker_components(home, UNIT_BATTERY_CAPACITY), STRUCTURE.make(Structure()))
    )
    world, _ = world.create_entity(
        (
            POSITION.make(Position(12, 7)),
            NONBLOCKING.make(Nonblocking()),
            DEPOSIT.make(Deposit(30)),
        )
    )
    registry = make_registry()
    registry.check_world(world)
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=seed, ruleset_version=registry.version, transition=registry.transition
    )
    memory = json.dumps(
        {"home": {"entity_id": base, "position": {"x": home.x, "y": home.y}}, "policy": "safe"},
        separators=(",", ":"),
        sort_keys=True,
    )
    return Session(
        simulation.snapshot(),
        (
            Deployment(base, software("manufacture"), '{"limit":1}'),
            Deployment(worker, software("gather"), memory),
        ),
    ), registry


def initialize(
    data_dir: Path,
    *,
    scenario: str = SCENARIO,
    seed: int = DEFAULT_SEED,
    interval: float = 5.0,
    paused: bool = True,
) -> Path:
    """Create exactly one new world, refusing replacement and incomplete old data.

    Failures may leave explicit incomplete initialization data for inspection.
    Neither this function nor service startup repairs or overwrites it.
    """
    if scenario != SCENARIO:
        raise ValueError(f"unsupported scenario: {scenario}")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    interval = validate_interval(interval)
    if type(paused) is not bool:
        raise ValueError("paused must be boolean")
    data_dir = data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with WorldLease(data_dir) as lease:
        database = data_dir / "world.sqlite3"
        artifact_dir = data_dir / "artifacts"
        manifest = data_dir / "initialization.json"
        if any(
            os.path.lexists(path)
            for path in (database, artifact_dir, manifest, data_dir / "management.token")
        ):
            raise FileExistsError("initialization requires a new world and artifact directory")
        artifact_dir.mkdir(mode=0o700)
        artifacts = []
        for name in SOFTWARE_NAMES:
            payload = artifact_bytes(name)
            _write_new(artifact_dir / f"{name}.py", payload)
            artifacts.append(
                {
                    "identity": f"starter-{name}",
                    "version": SOFTWARE_VERSION,
                    "file": f"artifacts/{name}.py",
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
            )
        _sync_directory(artifact_dir)
        session, registry = make_session(artifact_dir, seed=seed)
        with Store.create(database, session, registry):
            lease.lock_database()
            initialize_settings(database, interval=interval, paused=paused)
            initialize_player(data_dir, session)
        _write_new(
            manifest,
            (
                json.dumps(
                    {
                        "version": 1,
                        "scenario": scenario,
                        "seed": seed,
                        "ruleset": registry.version,
                        "protocol": 5,
                        "artifacts": artifacts,
                    },
                    indent=2,
                    sort_keys=True,
                )
                + "\n"
            ).encode("utf-8"),
        )
        _sync_directory(data_dir)
        return database
