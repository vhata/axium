"""Finite square terrain for the first spatial ruleset, not a kernel topology."""

from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class GridTerrain:
    """Row-major cells: True is traversable, False is impassable.

    Coordinates run from zero through size - 1, with x increasing east and
    y increasing south. The immutable cells belong in authoritative state.
    """

    size: int
    traversable: tuple[bool, ...]

    def __post_init__(self) -> None:
        _check_size(self.size)
        if type(self.traversable) is not tuple or any(
            type(cell) is not bool for cell in self.traversable
        ):
            raise TypeError("traversable cells must be a tuple of booleans")
        if len(self.traversable) != self.size * self.size:
            raise ValueError("terrain must contain exactly size squared cells")

    def contains(self, x: int, y: int) -> bool:
        return type(x) is int and type(y) is int and 0 <= x < self.size and 0 <= y < self.size

    def is_traversable(self, x: int, y: int) -> bool:
        if not self.contains(x, y):
            raise ValueError("coordinates must identify a cell inside the grid")
        return self.traversable[y * self.size + x]


def generate_terrain(size: int, *, seed: int, obstacle_percent: int = 20) -> GridTerrain:
    """Generate a scenario using its own seeded RNG, without global RNG use.

    Draw exactly once per cell in row-major order, including at 0% and 100%.
    This creates no connectivity or spawn guarantees. Generation happens
    before simulation; snapshots retain the resulting terrain, not this RNG.
    """
    _check_size(size)
    if type(seed) is not int:
        raise TypeError("terrain seed must be an integer")
    if type(obstacle_percent) is not int or not 0 <= obstacle_percent <= 100:
        raise ValueError("obstacle_percent must be an integer from 0 through 100")
    rng = Random(seed)
    return GridTerrain(
        size, tuple(rng.randrange(100) >= obstacle_percent for _ in range(size * size))
    )


def _check_size(size: int) -> None:
    if type(size) is not int or size < 1:
        raise ValueError("terrain size must be a positive integer")
