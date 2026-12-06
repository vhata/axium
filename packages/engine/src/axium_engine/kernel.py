"""A logical clock and an explicit, trusted transition per tick.

World data and inputs must be recursively immutable. Transitions must use
only their arguments and the supplied RNG, with no external effects. This
contract is for game implementation code; it is not a sandbox.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from random import Random

type EventValue = str | int | float | bool | None


@dataclass(frozen=True)
class Event:
    """An internal event, in the order returned by the transition.

    Fields are immutable scalar key/value pairs, not a wire protocol.
    """

    kind: str
    fields: tuple[tuple[str, EventValue], ...] = ()


@dataclass(frozen=True)
class TickEvent:
    """A committed event identified by its resulting tick and zero-based index."""

    tick: int
    index: int
    event: Event


@dataclass(frozen=True)
class WorldState[StateT]:
    """Authoritative data after exactly `tick` successful transitions."""

    tick: int
    data: StateT


@dataclass(frozen=True)
class Transition[StateT]:
    """Replacement world data and ordered events produced by trusted rules."""

    data: StateT
    events: tuple[Event, ...] = ()


@dataclass(frozen=True)
class TickResult[StateT]:
    world: WorldState[StateT]
    events: tuple[TickEvent, ...]


@dataclass(frozen=True)
class Snapshot[StateT]:
    """In-memory continuation state for the same Python/rules implementation.

    This is neither a storage schema nor player-visible state. `data` inside
    `world` must be recursively immutable; frozen wrappers do not enforce it.
    """

    world: WorldState[StateT]
    seed: int
    ruleset_version: str
    random_state: tuple[object, ...]


type TransitionFunction[StateT, InputT] = Callable[
    [WorldState[StateT], tuple[InputT, ...], Random], Transition[StateT]
]


class Simulation[StateT, InputT]:
    """Single-owner simulation with isolated, seeded randomness.

    The transition receives the starting world at tick n and inputs in caller
    order, and returns data for tick n + 1. Inputs are trusted, already-accepted
    values, not player intents. No action validation or conflict policy exists
    yet. A successful step commits the world and RNG together; a raised
    exception leaves them unchanged, provided the transition obeys the
    immutability and no-external-effects contract.
    """

    def __init__(
        self,
        initial_state: StateT,
        *,
        seed: int,
        ruleset_version: str,
        transition: TransitionFunction[StateT, InputT],
    ) -> None:
        if type(seed) is not int:
            raise TypeError("seed must be an integer")
        if not ruleset_version:
            raise ValueError("ruleset_version must not be empty")
        self._world = WorldState(0, initial_state)
        self._seed = seed
        self._ruleset_version = ruleset_version
        self._transition = transition
        self._random_state = Random(seed).getstate()

    @property
    def world(self) -> WorldState[StateT]:
        return self._world

    def snapshot(self) -> Snapshot[StateT]:
        return Snapshot(self._world, self._seed, self._ruleset_version, self._random_state)

    @classmethod
    def from_snapshot(
        cls,
        snapshot: Snapshot[StateT],
        *,
        ruleset_version: str,
        transition: TransitionFunction[StateT, InputT],
    ) -> Simulation[StateT, InputT]:
        """Resume a trusted snapshot; the caller supplies the matching rules."""
        if snapshot.ruleset_version != ruleset_version:
            raise ValueError("snapshot ruleset version does not match")
        _nonnegative_integer(snapshot.world.tick, "snapshot tick")
        simulation = cls(
            snapshot.world.data,
            seed=snapshot.seed,
            ruleset_version=ruleset_version,
            transition=transition,
        )
        rng = Random(0)
        rng.setstate(snapshot.random_state)
        simulation._world = snapshot.world
        simulation._random_state = rng.getstate()
        return simulation

    def step(self, inputs: tuple[InputT, ...] = ()) -> TickResult[StateT]:
        """Compute and commit one tick, without reading or waiting for time."""
        rng = Random(0)
        rng.setstate(self._random_state)
        transition = self._transition(self._world, inputs, rng)
        next_world = WorldState(self._world.tick + 1, transition.data)
        events = tuple(
            TickEvent(next_world.tick, index, event)
            for index, event in enumerate(transition.events)
        )
        result = TickResult(next_world, events)
        next_random_state = rng.getstate()
        self._world = next_world
        self._random_state = next_random_state
        return result

    def run(self, ticks: int) -> Iterator[TickResult[StateT]]:
        """Yield `ticks` steps with empty inputs, as fast as the caller consumes.

        Creating the iterator does not advance time. Results are streamed, not
        retained by the engine. For an input trace, call `step(inputs)` for each
        tuple in order. Earlier successful ticks remain committed on failure.
        """
        _nonnegative_integer(ticks, "ticks")
        return (self.step() for _ in range(ticks))


def _nonnegative_integer(value: int, name: str) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} must be nonnegative")
