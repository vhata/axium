"""Installed component state is distinct from operational availability."""

from random import Random

import pytest

from axium_engine import WorldState
from axium_rules import ActionIntent, ActionOutcome, Component, RulesWorld
from axium_rules.radio import RADIO, Radio, Transmit
from axium_rules.radio import make_registry as radio_registry
from axium_rules.resources import BATTERY, Battery, worker_components
from axium_rules.sensors import camera_view
from axium_rules.spatial import CAMERA, WALKING, Move, Position
from axium_rules.terrain import GridTerrain


def world() -> RulesWorld:
    result, _ = RulesWorld(terrain=GridTerrain(5, (True,) * 25)).create_entity(
        (*worker_components(Position(1, 1), charge=24), RADIO.make(Radio(3)))
    )
    return result


@pytest.mark.parametrize("integrity,maximum", [(-1, 1), (2, 1), (0, 0), (1, 2**53)])
def test_condition_requires_bounded_nonnegative_integrity(integrity: int, maximum: int) -> None:
    with pytest.raises(ValueError, match="integrity"):
        Component("test", None, integrity, maximum)


@pytest.mark.parametrize("integrity,maximum", [(True, 1), (1, False), (0.5, 1)])
def test_condition_rejects_boolean_or_fractional_fields(integrity: object, maximum: object) -> None:
    with pytest.raises(TypeError, match="integrity"):
        Component("test", None, integrity, maximum)  # type: ignore[arg-type]


def test_zero_integrity_retains_hardware_but_removes_its_capability_and_observation() -> None:
    intact = world()
    damaged = intact.set_integrity(1, CAMERA.key, 0).set_integrity(1, WALKING.key, 0)
    actor = damaged.entities[0]
    registry = radio_registry()
    assert actor.get_component(CAMERA) is not None
    assert actor.get_operational_component(CAMERA) is None
    assert "grid.camera" not in registry.capabilities(actor)
    assert "grid.move" not in registry.capabilities(actor)
    assert camera_view(damaged, 1) is None
    assert camera_view(intact, 1) is not None
    entry = registry.prepare(
        WorldState(0, damaged), (ActionIntent(1, "move", Move(1, 0)),)
    ).entries[0]
    assert isinstance(entry, ActionOutcome) and entry.reason == "missing_capability"


def test_payload_replacement_cannot_repair_a_broken_component() -> None:
    damaged = world().set_integrity(1, BATTERY.key, 0)
    replacement = damaged.replace_component(1, BATTERY.make(Battery(3, 24)))
    assert replacement.entities[0].get_component(BATTERY) == Battery(3, 24)
    assert replacement.entities[0].get_operational_component(BATTERY) is None
    repaired = replacement.set_integrity(1, BATTERY.key, 1)
    assert repaired.entities[0].get_operational_component(BATTERY) == Battery(3, 24)
    removed = repaired.remove_component(1, BATTERY.key)
    assert removed.entities[0].get_component(BATTERY) is None


def test_inoperative_resource_dependencies_and_radio_refuse_actions() -> None:
    registry = radio_registry()
    damaged = world().set_integrity(1, BATTERY.key, 0).set_integrity(1, RADIO.key, 0)
    start = WorldState(0, damaged)
    batch = registry.prepare(
        start,
        (ActionIntent(1, "move", Move(1, 0)), ActionIntent(1, "transmit", Transmit(2, '"x"'))),
    )
    assert batch.entries == (
        ActionOutcome(0, 1, "move", "rejected", "missing_battery"),
        ActionOutcome(1, 1, "transmit", "rejected", "missing_capability"),
    )
    assert registry.transition(start, (batch,), Random(0)).data == damaged
    assert "grid.move" in registry.capabilities(damaged.entities[0])
