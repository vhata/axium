"""Real initialization, pinned packaged artifacts and deterministic starter play."""

import json
from pathlib import Path

import pytest

from axium_persistence import Store, hash_snapshot
from axium_rules.combat import make_registry
from axium_rules.resources import STORAGE
from axium_server.starter import artifact_bytes, initialize


def test_bundled_software_is_the_existing_standalone_example() -> None:
    root = Path(__file__).resolve().parents[3]
    for name in ("gather", "manufacture"):
        assert (
            artifact_bytes(name) == (root / "examples" / "controllers" / f"{name}.py").read_bytes()
        )
    with pytest.raises(ValueError, match="unsupported"):
        artifact_bytes("../arbitrary")


def test_initialization_pins_persistent_read_only_copies(tmp_path: Path) -> None:
    data = tmp_path / "civilization"
    database = initialize(data)
    assert database == data / "world.sqlite3"
    manifest = json.loads((data / "initialization.json").read_text())
    assert manifest["scenario"] == "starter-v1"
    assert manifest["seed"] == 11
    assert manifest["ruleset"] == "combat-v1"
    with Store.open(database, make_registry()) as store:
        assert store.session.snapshot.world.tick == 0
        assert len(store.session.deployments) == 2
        for deployment in store.session.deployments:
            path = Path(deployment.software.command[3])
            assert path.parent == data / "artifacts"
            assert path.read_bytes() == artifact_bytes(path.stem)
            assert path.stat().st_mode & 0o222 == 0
        store.advance()
        assert store.session.snapshot.world.tick == 1


def test_existing_world_and_incomplete_initialization_are_never_replaced(tmp_path: Path) -> None:
    database = initialize(tmp_path)
    before = database.read_bytes()
    with pytest.raises(FileExistsError):
        initialize(tmp_path, seed=123)
    assert database.read_bytes() == before
    for name in ("world.sqlite3", "artifacts", "initialization.json"):
        data = tmp_path / ("incomplete-" + name.replace(".", "-"))
        data.mkdir()
        target = data / name
        if name == "artifacts":
            target.mkdir()
        else:
            target.write_text("incomplete")
        with pytest.raises(FileExistsError):
            initialize(data)
        if name != "artifacts":
            assert target.read_text() == "incomplete"


@pytest.mark.parametrize("interval", [0, 0.001, -1, float("nan"), float("inf"), 86401, True])
def test_invalid_interval_does_not_create_data(tmp_path: Path, interval: float) -> None:
    data = tmp_path / "absent"
    with pytest.raises(ValueError, match="interval"):
        initialize(data, interval=interval)
    assert not data.exists()


def test_invalid_scenario_seed_and_pause_do_not_create_data(tmp_path: Path) -> None:
    data = tmp_path / "absent"
    with pytest.raises(ValueError, match="scenario"):
        initialize(data, scenario="unknown")
    with pytest.raises(ValueError, match="seed"):
        initialize(data, seed=True)
    with pytest.raises(ValueError, match="paused"):
        initialize(data, paused=1)  # type: ignore[arg-type]
    assert not data.exists()


def test_starter_continues_autonomously_with_memory_and_material_progress(tmp_path: Path) -> None:
    database = initialize(tmp_path)
    with Store.open(database, make_registry()) as store:
        initial_memories = tuple(item.memory_json for item in store.session.deployments)
        kinds: set[str] = set()
        for _ in range(90):
            turn = store.advance()
            assert all(invocation.succeeded for _, invocation in turn.invocations)
            kinds.update(event.event.kind for event in turn.result.events)
        assert {"extracted", "delivered", "charged", "manufactured"} <= kinds
        assert tuple(item.memory_json for item in store.session.deployments) != initial_memories
        assert len(store.session.deployments) == 2  # New hardware has no magic deployment.
        assert len(store.session.snapshot.world.data.entities) == 4
        base = store.session.snapshot.world.data.get_entity(1)
        assert base is not None and base.get_component(STORAGE) is not None
        memories = tuple(item.memory_json for item in store.session.deployments)
        snapshot = hash_snapshot(store.session.snapshot)
    with Store.open(database, make_registry()) as reopened:
        assert reopened.session.snapshot.world.tick == 90
        assert tuple(item.memory_json for item in reopened.session.deployments) == memories
        assert hash_snapshot(reopened.session.snapshot) == snapshot


def test_same_scenario_and_seed_reproduce_gameplay(tmp_path: Path) -> None:
    outcomes = []
    for name in ("first", "second"):
        database = initialize(tmp_path / name, seed=42)
        with Store.open(database, make_registry()) as store:
            for _ in range(12):
                store.advance()
            outcomes.append(
                (
                    hash_snapshot(store.session.snapshot),
                    tuple(d.memory_json for d in store.session.deployments),
                )
            )
    assert outcomes[0] == outcomes[1]
