from dataclasses import FrozenInstanceError
from random import getstate

import pytest

from axium_rules.terrain import GridTerrain, generate_terrain


def test_cells_are_immutable_and_addressed_in_row_major_order() -> None:
    terrain = GridTerrain(3, (True, False, True, False, False, True, True, True, False))
    assert (
        tuple(
            terrain.is_traversable(x, y) for y in range(terrain.size) for x in range(terrain.size)
        )
        == terrain.traversable
    )
    assert terrain.is_traversable(2, 1)
    assert not terrain.is_traversable(1, 1)
    with pytest.raises(FrozenInstanceError):
        terrain.size = 4  # type: ignore[misc]


@pytest.mark.parametrize(("x", "y"), [(0, 0), (0, 2), (2, 0), (2, 2)])
def test_all_boundary_cells_are_inside_the_grid(x: int, y: int) -> None:
    terrain = GridTerrain(3, (True,) * 9)
    assert terrain.contains(x, y)
    assert terrain.is_traversable(x, y)


@pytest.mark.parametrize(
    ("x", "y"),
    [(-1, 0), (0, -1), (3, 0), (0, 3), (1.0, 0), (0, 1.0), (True, 0), (0, False)],
)
def test_invalid_queries_cannot_alias_another_cell(x: int, y: int) -> None:
    terrain = GridTerrain(3, (True,) * 9)
    assert not terrain.contains(x, y)
    with pytest.raises(ValueError, match="inside the grid"):
        terrain.is_traversable(x, y)


@pytest.mark.parametrize("size", [0, -1, True, 1.0])
def test_constructor_and_generator_reject_invalid_sizes(size: int) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        GridTerrain(size, ())
    with pytest.raises(ValueError, match="positive integer"):
        generate_terrain(size, seed=0)


@pytest.mark.parametrize("cells", [(), (True,), (True,) * 3, (True,) * 5])
def test_terrain_requires_exactly_one_cell_per_coordinate(cells: tuple[bool, ...]) -> None:
    with pytest.raises(ValueError, match="exactly size squared"):
        GridTerrain(2, cells)


@pytest.mark.parametrize("cells", [[True], (1,), (None,), ("open",)])
def test_cell_storage_rejects_mutability_and_non_boolean_values(cells: tuple[bool, ...]) -> None:
    with pytest.raises(TypeError, match="tuple of booleans"):
        GridTerrain(1, cells)


def test_seeded_generation_is_reproducible_without_changing_global_randomness() -> None:
    global_state = getstate()
    first = generate_terrain(8, seed=17, obstacle_percent=35)
    assert first == generate_terrain(8, seed=17, obstacle_percent=35)
    assert first != generate_terrain(8, seed=18, obstacle_percent=35)
    assert any(first.traversable) and not all(first.traversable)
    assert getstate() == global_state


def test_generation_has_an_explicit_seeded_row_major_layout() -> None:
    # Python 3.12 randrange(100) for seed 7 starts 41, 19, 50, 83.
    terrain = generate_terrain(2, seed=7, obstacle_percent=50)
    assert terrain == GridTerrain(2, (False, False, True, True))
    assert not terrain.is_traversable(1, 0)
    assert terrain.is_traversable(0, 1)


@pytest.mark.parametrize(("percent", "cell"), [(0, True), (100, False)])
def test_generation_extremes(percent: int, cell: bool) -> None:
    assert generate_terrain(3, seed=-1, obstacle_percent=percent).traversable == (cell,) * 9


@pytest.mark.parametrize("percent", [-1, 101, True, 0.5])
def test_invalid_obstacle_percentages_are_rejected(percent: int) -> None:
    with pytest.raises(ValueError, match="integer from 0 through 100"):
        generate_terrain(2, seed=0, obstacle_percent=percent)


@pytest.mark.parametrize("seed", [True, 1.0, "seed"])
def test_seed_must_be_an_integer(seed: int) -> None:
    with pytest.raises(TypeError, match="seed must be an integer"):
        generate_terrain(2, seed=seed)
