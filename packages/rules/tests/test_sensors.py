"""Camera geometry, availability and the authority-to-protocol boundary."""

from dataclasses import replace
from typing import cast

import pytest

from axium_engine import WorldState
from axium_protocol import (
    MAX_SAFE_INTEGER,
    PROTOCOL_VERSION,
    CameraView,
    Observation,
    Request,
    encode_request,
)
from axium_rules import ComponentType, RulesWorld
from axium_rules.controller import controller_capabilities, observe
from axium_rules.sensors import line_of_sight
from axium_rules.spatial import CAMERA, POSITION, WALKING, Camera, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain

DEFAULT_ORIGIN = Position(3, 3)


def scene(
    origin: Position = DEFAULT_ORIGIN, radius: int = 2, walls: tuple[Position, ...] = ()
) -> RulesWorld:
    terrain = GridTerrain(7, tuple(Position(x, y) not in walls for y in range(7) for x in range(7)))
    world, _ = RulesWorld(terrain=terrain).create_entity(
        (POSITION.make(origin), CAMERA.make(Camera(radius)), WALKING.make(Walking()))
    )
    return world


def request(world: RulesWorld) -> Request:
    actor = world.get_entity(1)
    assert actor is not None
    return {
        "protocol_version": PROTOCOL_VERSION,
        "tick": 0,
        "entity_id": 1,
        "observation": observe(WorldState(0, world), 1),
        "capabilities": list(controller_capabilities(actor)),
        "memory": None,
    }


def coordinates(camera: CameraView) -> list[tuple[int, int]]:
    return [(cell["position"]["x"], cell["position"]["y"]) for cell in camera["cells"]]


@pytest.mark.parametrize("value", [True, False, 1.5, "3", None])
def test_camera_range_has_strict_type(value: object) -> None:
    with pytest.raises(TypeError):
        Camera(cast(int, value))


@pytest.mark.parametrize("value", [-1, 0, MAX_SAFE_INTEGER + 1])
def test_camera_range_has_validated_bounds(value: int) -> None:
    with pytest.raises(ValueError):
        Camera(value)


def test_inclusive_square_range_and_row_major_order() -> None:
    camera = request(scene())["observation"]["camera"]
    assert camera["range"] == 2
    assert coordinates(camera) == [(x, y) for y in range(1, 6) for x in range(1, 6)]
    assert camera["entities"] == []
    encode_request(request(scene()))


@pytest.mark.parametrize("origin", [Position(0, 0), Position(6, 0), Position(0, 6), Position(6, 6)])
def test_boundaries_clip_without_dimensions_or_outside_cells(origin: Position) -> None:
    view = request(scene(origin))
    camera = view["observation"]["camera"]
    assert len(camera["cells"]) == 9
    assert all(0 <= x < 7 and 0 <= y < 7 for x, y in coordinates(camera))
    assert camera.keys() == {"range", "cells", "entities"}
    assert len(request(scene(origin, MAX_SAFE_INTEGER))["observation"]["camera"]["cells"]) == 49
    encode_request(view)


def test_wall_visible_but_hides_terrain_and_entities_behind_it() -> None:
    world = scene(Position(1, 3), 5, tuple(Position(2, y) for y in range(7)))
    world, _ = world.create_entity((POSITION.make(Position(3, 3)),))
    view = request(world)
    camera = view["observation"]["camera"]
    assert (2, 3) in coordinates(camera)
    assert not next(c for c in camera["cells"] if c["position"] == {"x": 2, "y": 3})["traversable"]
    assert all(x <= 2 for x, _ in coordinates(camera))
    assert camera["entities"] == []
    encode_request(view)


@pytest.mark.parametrize("sx,sy", [(1, 1), (1, -1), (-1, 1), (-1, -1)])
def test_corner_touches_block_diagonal_peeking(sx: int, sy: int) -> None:
    origin, target = Position(3, 3), Position(3 + sx, 3 + sy)
    for wall in (Position(3 + sx, 3), Position(3, 3 + sy)):
        world = scene(walls=(wall,))
        assert world.terrain is not None
        assert not line_of_sight(world.terrain, origin, target)
        assert not line_of_sight(world.terrain, target, origin)
    assert (target.x, target.y) in coordinates(request(scene())["observation"]["camera"])


def test_rays_are_symmetric_for_floor_endpoints_in_all_octants() -> None:
    terrain = scene(walls=(Position(2, 2), Position(4, 3), Position(3, 5))).terrain
    assert terrain is not None
    floor = [Position(x, y) for y in range(7) for x in range(7) if terrain.is_traversable(x, y)]
    for origin in floor:
        for target in floor:
            assert line_of_sight(terrain, origin, target) == line_of_sight(terrain, target, origin)
    with pytest.raises(ValueError):
        line_of_sight(terrain, Position(-1, 0), Position(0, 0))


def test_minimal_entities_do_not_occlude_and_order_by_id() -> None:
    world = scene(Position(0, 0), 3)
    for position in (Position(2, 0), Position(1, 0), Position(6, 6)):
        world, _ = world.create_entity((POSITION.make(position), CAMERA.make(Camera(1))))
    world, _ = world.create_entity(())  # Unpositioned entity is not observable.
    camera = request(world)["observation"]["camera"]
    assert camera["entities"] == [
        {
            "entity_id": 2,
            "position": {"x": 2, "y": 0},
            "hardware": [
                {"component": "camera", "integrity": 1, "maximum": 1, "functional": True},
            ],
        },
        {
            "entity_id": 3,
            "position": {"x": 1, "y": 0},
            "hardware": [
                {"component": "camera", "integrity": 1, "maximum": 1, "functional": True},
            ],
        },
    ]
    encode_request(request(world))


def test_presence_is_required_and_registry_metadata_is_not_public() -> None:
    world = scene()
    private = ComponentType("secret", str, ("admin.inspect",))
    world = world.attach_component(1, private.make("private payload"))
    registry = replace(make_registry(), components=(*make_registry().components, private))
    registry.check_world(world)
    assert request(world)["capabilities"] == ["grid.camera", "grid.move"]
    blind = world.remove_component(1, CAMERA.key)
    assert request(blind)["capabilities"] == ["grid.move"]
    own_only: Observation = {
        "position": {"x": 3, "y": 3},
        "previous_outcomes": [],
        "hardware": [
            {"component": "position", "integrity": 1, "maximum": 1, "functional": True},
            {"component": "walking", "integrity": 1, "maximum": 1, "functional": True},
        ],
    }
    assert request(blind)["observation"] == own_only
    unpositioned = world.remove_component(1, POSITION.key)
    assert "camera" not in request(unpositioned)["observation"]
    encode_request(request(unpositioned))


def test_hidden_changes_leave_complete_wire_request_identical() -> None:
    world = scene(Position(1, 3), 5, tuple(Position(2, y) for y in range(7)))
    world, visible = world.create_entity((POSITION.make(Position(1, 2)), CAMERA.make(Camera(1))))
    world, hidden = world.create_entity((POSITION.make(Position(3, 3)),))
    original = encode_request(request(world))
    changed = world.replace_component(hidden, POSITION.make(Position(6, 6)))
    # Visible condition is public; its sensor range and hidden hardware are not.
    changed = changed.replace_component(visible, CAMERA.make(Camera(999)))
    changed = changed.attach_component(hidden, CAMERA.make(Camera(999)))
    assert changed.terrain is not None
    cells = list(changed.terrain.traversable)
    cells[4 * 7 + 4] = False
    changed = replace(changed, terrain=GridTerrain(7, tuple(cells)))
    assert encode_request(request(changed)) == original
    # Projection is fresh JSON, never aliased to authoritative state.
    view = request(world)["observation"]["camera"]
    view["cells"][0]["position"]["x"] = 999
    view["entities"].clear()
    assert encode_request(request(world)) == original
