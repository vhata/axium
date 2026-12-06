"""Synthetic rules exercise the kernel without defining Axium gameplay."""

import os
import random
import subprocess
import sys
import time
from dataclasses import replace
from random import Random

import pytest

from axium_engine import Event, Simulation, TickEvent, Transition, WorldState


def sample(world: WorldState[int], inputs: tuple[int, ...], rng: Random) -> Transition[int]:
    value = world.data
    events = []
    # Input order affects both arithmetic and assignment of random draws.
    for operand in inputs or (0,):
        draw = rng.randrange(1_000_000)
        value = value * 3 + operand + draw
        events.append(Event("sample", (("operand", operand), ("draw", draw))))
    return Transition(value, tuple(events))


def simulation(seed: int = 42) -> Simulation[int, int]:
    return Simulation(0, seed=seed, ruleset_version="synthetic-v1", transition=sample)


@pytest.mark.parametrize("seed", [0, 1, 42, -8, 2**100])
def test_seed_and_ordered_input_trace_reproduce_world_rng_and_events(seed: int) -> None:
    trace = ((1, 2), (), (9,), (-3, 4, 5)) * 20
    first, replay = simulation(seed), simulation(seed)

    assert [first.step(inputs) for inputs in trace] == [replay.step(inputs) for inputs in trace]
    assert first.snapshot() == replay.snapshot()


def test_inputs_and_events_keep_declared_order() -> None:
    sim = simulation()
    expected_rng = Random(42)
    draws = [expected_rng.randrange(1_000_000) for _ in range(3)]

    result = sim.step((7, 3, 9))

    assert result.world == WorldState(1, ((7 + draws[0]) * 3 + 3 + draws[1]) * 3 + 9 + draws[2])
    assert result.events == tuple(
        TickEvent(1, index, Event("sample", (("operand", operand), ("draw", draw))))
        for index, (operand, draw) in enumerate(zip((7, 3, 9), draws, strict=True))
    )
    assert sim.step().events[0].index == 0
    assert simulation().step((9, 3, 7)).world != result.world


def test_distinct_seeds_change_random_outcomes() -> None:
    assert list(simulation(12).run(10)) != list(simulation(13).run(10))


def test_manual_accelerated_and_chunked_execution_match() -> None:
    manual, accelerated, chunked = simulation(), simulation(), simulation()

    expected = [manual.step() for _ in range(50)]
    assert list(accelerated.run(50)) == expected
    assert list(chunked.run(17)) + list(chunked.run(0)) + list(chunked.run(33)) == expected
    assert manual.snapshot() == accelerated.snapshot() == chunked.snapshot()


def test_clock_starts_at_zero_and_advances_only_when_consumed() -> None:
    sim = simulation()
    initial = sim.snapshot()
    pending = sim.run(3)

    assert sim.world == WorldState(0, 0)
    assert sim.snapshot() == initial
    assert next(pending).world.tick == 1
    assert sim.world.tick == 1
    assert [result.world.tick for result in pending] == [2, 3]
    assert list(sim.run(0)) == []
    assert sim.world.tick == 3


def test_transition_reads_starting_tick_and_can_emit_no_events() -> None:
    def remember_tick(
        world: WorldState[tuple[int, ...]], inputs: tuple[None, ...], rng: Random
    ) -> Transition[tuple[int, ...]]:
        return Transition((*world.data, world.tick))

    sim: Simulation[tuple[int, ...], None] = Simulation(
        (), seed=0, ruleset_version="ticks-v1", transition=remember_tick
    )
    results = list(sim.run(4))

    assert sim.world == WorldState(4, (0, 1, 2, 3))
    assert all(result.events == () for result in results)


def test_execution_does_not_read_or_wait_for_wall_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("the kernel must not use wall-clock time")

    for name in ("time", "monotonic", "perf_counter", "sleep"):
        monkeypatch.setattr(time, name, forbidden)
    sim = simulation()

    assert len(list(sim.run(10))) == 10


def test_other_simulations_and_global_randomness_do_not_interfere() -> None:
    expected = list(simulation().run(20))
    actual, unrelated = simulation(), simulation(99)
    global_state = random.getstate()
    try:
        for result in expected:
            random.seed(result.world.tick)
            random.random()
            unrelated.step()
            assert actual.step() == result
    finally:
        random.setstate(global_state)


def test_kernel_does_not_consume_global_randomness() -> None:
    before = random.getstate()
    list(simulation().run(10))
    assert random.getstate() == before


def test_snapshot_continuation_and_forks_are_isolated() -> None:
    original = simulation()
    list(original.run(7))
    snapshot = original.snapshot()
    restored = Simulation.from_snapshot(snapshot, ruleset_version="synthetic-v1", transition=sample)
    fork = Simulation.from_snapshot(snapshot, ruleset_version="synthetic-v1", transition=sample)
    trace = ((4, 2), (), (8,)) * 10

    expected = [original.step(inputs) for inputs in trace]
    list(fork.run(100))

    assert [restored.step(inputs) for inputs in trace] == expected
    assert restored.snapshot() == original.snapshot()
    assert snapshot.world.tick == 7
    assert fork.world.tick == 107


def test_snapshot_requires_matching_ruleset_version() -> None:
    with pytest.raises(ValueError, match="ruleset version"):
        Simulation.from_snapshot(
            simulation().snapshot(), ruleset_version="different-v2", transition=sample
        )


def test_failed_tick_preserves_state_rng_and_retry_result() -> None:
    def reject_negative(
        world: WorldState[int], inputs: tuple[int, ...], rng: Random
    ) -> Transition[int]:
        result = sample(world, inputs, rng)
        if any(value < 0 for value in inputs):
            raise ValueError("synthetic failure after drawing randomness")
        return result

    sim = Simulation(0, seed=42, ruleset_version="synthetic-v1", transition=reject_negative)
    sim.step((1,))
    before = sim.snapshot()
    expected = Simulation.from_snapshot(before, ruleset_version="synthetic-v1", transition=sample)

    with pytest.raises(ValueError, match="synthetic failure"):
        sim.step((-1,))

    assert sim.snapshot() == before
    assert sim.step((2,)) == expected.step((2,))
    assert sim.snapshot() == expected.snapshot()


def test_run_failure_preserves_earlier_successful_ticks() -> None:
    def fail_third(world: WorldState[int], inputs: tuple[int, ...], rng: Random) -> Transition[int]:
        result = sample(world, inputs, rng)
        if world.tick == 2:
            raise ValueError("third tick fails")
        return result

    sim = Simulation(0, seed=42, ruleset_version="synthetic-v1", transition=fail_third)
    expected = simulation()
    list(expected.run(2))

    with pytest.raises(ValueError, match="third tick"):
        list(sim.run(5))

    assert sim.snapshot() == expected.snapshot()


@pytest.mark.parametrize("ticks", [-1, -100])
def test_negative_run_length_is_rejected_without_advancing(ticks: int) -> None:
    sim = simulation()
    with pytest.raises(ValueError, match="nonnegative"):
        sim.run(ticks)
    assert sim.world.tick == 0


@pytest.mark.parametrize("ticks", [True, 1.5, "2"])
def test_noninteger_run_length_is_rejected(ticks: object) -> None:
    with pytest.raises(TypeError, match="integer"):
        simulation().run(ticks)  # type: ignore[arg-type]


def test_seed_and_ruleset_are_required_metadata() -> None:
    with pytest.raises(TypeError, match="integer"):
        Simulation(0, seed=True, ruleset_version="v1", transition=sample)
    with pytest.raises(ValueError, match="empty"):
        Simulation(0, seed=0, ruleset_version="", transition=sample)


def test_negative_snapshot_tick_is_rejected() -> None:
    snapshot = replace(simulation().snapshot(), world=WorldState(-1, 0))
    with pytest.raises(ValueError, match="nonnegative"):
        Simulation.from_snapshot(snapshot, ruleset_version="synthetic-v1", transition=sample)


def test_replay_across_processes_and_python_hash_seeds() -> None:
    script = """
from random import Random
from axium_engine import Event, Simulation, Transition

def transition(world, inputs, rng):
    draw = rng.randrange(1000)
    return Transition(world.data + sum(inputs) + draw, (Event('draw', (('value', draw),)),))

sim = Simulation(0, seed=91, ruleset_version='process-test-v1', transition=transition)
for inputs in ((4, 2), (), (9,)) * 5:
    print(sim.step(inputs))
print(sim.snapshot())
"""
    outputs = [
        subprocess.check_output(
            [sys.executable, "-c", script],
            env={**os.environ, "PYTHONHASHSEED": hash_seed},
            text=True,
        )
        for hash_seed in ("1", "2", "random")
    ]
    assert outputs[0] == outputs[1] == outputs[2]
