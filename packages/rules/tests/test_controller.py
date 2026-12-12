from dataclasses import replace
from random import Random

import pytest

from axium_engine import Event, TickEvent, WorldState
from axium_protocol import Observation, decode_response
from axium_rules import ActionDefinition, ActionEffect, ActionOutcome, Entity, RulesWorld
from axium_rules.controller import bind_actions, check_controller_registry, observe
from axium_rules.spatial import POSITION, WALKING, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain


def world() -> WorldState[RulesWorld]:
    data = RulesWorld(terrain=GridTerrain(3, (True,) * 9))
    for position in (Position(0, 0), Position(2, 0)):
        data, _ = data.create_entity((POSITION.make(position), WALKING.make(Walking())))
    return WorldState(4, data)


def outcome(actor: int, index: int, reason: str | None) -> TickEvent:
    return TickEvent(
        4,
        index,
        ActionOutcome(
            index, actor, "move", "applied" if reason is None else "rejected", reason
        ).as_event(),
    )


@pytest.mark.parametrize(
    ("reason", "public"),
    [
        (None, None),
        ("occupied", "blocked"),
        ("out_of_bounds", "blocked"),
        ("impassable_terrain", "blocked"),
        ("destination_conflict", "blocked"),
        ("missing_capability", "unavailable"),
        ("missing_position", "unavailable"),
        ("unknown_action", "invalid_action"),
        ("invalid_arguments", "invalid_action"),
        ("multiple_moves", "invalid_action"),
        ("multiple_actions", "invalid_action"),
        ("invalid_target", "unavailable"),
        ("insufficient_energy", "unavailable"),
        ("resource_conflict", "unavailable"),
        ("multiple_transmissions", "invalid_action"),
        ("future private refusal detail", "unavailable"),
    ],
)
def test_observation_is_own_only_and_filters_reasons_and_ordinals(
    reason: str | None, public: str | None
) -> None:
    events = (
        outcome(2, 0, None),
        TickEvent(4, 1, Event("moved", (("entity", 2), ("to_x", 1)))),
        outcome(1, 7, reason),
        outcome(2, 8, "occupied"),
        replace(outcome(1, 0, None), tick=3),
    )
    assert observe(world(), 1, events) == {
        "position": {"x": 0, "y": 0},
        "hardware": [
            {"component": "position", "integrity": 1, "maximum": 1, "functional": True},
            {"component": "walking", "integrity": 1, "maximum": 1, "functional": True},
        ],
        "previous_outcomes": [
            {
                "index": 0,
                "action": "move",
                "status": "applied" if reason is None else "rejected",
                "reason": public,
            }
        ],
    }


def test_observation_has_no_mutable_authoritative_aliases_and_handles_no_position() -> None:
    start = world()
    view = observe(start, 1)
    assert view["position"] is not None
    view["position"]["x"] = 900
    view["previous_outcomes"].append(
        {"index": 0, "action": "move", "status": "applied", "reason": None}
    )
    view["hardware"][0]["integrity"] = 0
    expected: Observation = {
        "position": {"x": 0, "y": 0},
        "previous_outcomes": [],
        "hardware": [
            {"component": "position", "integrity": 1, "maximum": 1, "functional": True},
            {"component": "walking", "integrity": 1, "maximum": 1, "functional": True},
        ],
    }
    assert observe(start, 1) == expected
    data = start.data.remove_component(1, POSITION.key)
    assert observe(replace(start, data=data), 1)["position"] is None
    with pytest.raises(ValueError, match="does not exist"):
        observe(start, 99)


@pytest.mark.parametrize(
    ("action", "arguments", "reason"),
    [
        ("move", '{"dx": 1, "dy": 0}', None),
        ("move", '{"dx": 1, "dy": 1}', "invalid_arguments"),
        ("move", '{"dx": true, "dy": 0}', "invalid_arguments"),
        ("move", '{"dx": 1.0, "dy": 0}', "invalid_arguments"),
        ("move", '{"dx": 1}', "invalid_arguments"),
        ("move", '{"dx": 1, "dy": 0, "actor": 2}', "invalid_arguments"),
        ("move", '{"dx": 1, "dy": 0, "entity_id": 2}', "invalid_arguments"),
        ("admin", "{}", "unknown_action"),
    ],
)
def test_wire_actions_bind_actor_and_use_normal_rules_rejections(
    action: str, arguments: str, reason: str | None
) -> None:
    response = decode_response(
        '{"protocol_version":5,"actions":[{"action":"'
        + action
        + '","arguments":'
        + arguments
        + '}],"memory":null}'
    )
    registry = make_registry()
    intents = bind_actions(registry, 1, tuple(response["actions"]))
    assert len(intents) == 1 and intents[0].actor == 1
    batch = registry.prepare(world(), intents)
    if reason is None:
        assert not isinstance(batch.entries[0], ActionOutcome)
    else:
        assert batch.entries == (ActionOutcome(0, 1, action, "rejected", reason),)


def test_registration_does_not_implicitly_expose_more_controller_actions() -> None:
    def trusted_only(world: RulesWorld, actor: Entity, args: None, rng: Random) -> ActionEffect:
        raise AssertionError("must never be invoked through the protocol")

    grid = make_registry()
    admin = ActionDefinition("admin", type(None), trusted_only)
    for registry in (
        replace(grid, actions=(*grid.actions, admin)),
        replace(grid, actions=(replace(admin, key="move"),)),
        replace(grid, actions=()),
    ):
        with pytest.raises(ValueError, match="movement-only"):
            check_controller_registry(registry)
        with pytest.raises(ValueError, match="movement-only"):
            bind_actions(registry, 1, ({"action": "admin", "arguments": {}},))
