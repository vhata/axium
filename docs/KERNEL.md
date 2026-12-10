# Simulation kernel

This page is for contributors who need to know what the bottom layer of
Axium does and what it promises. The kernel is the package
`axium_engine`, one module at
[`packages/engine/src/axium_engine/kernel.py`](../packages/engine/src/axium_engine/kernel.py).
It is a tick loop: it counts ticks, owns one seeded random number
generator, and calls a function you give it once per tick to produce the
next state of the world.

The kernel knows nothing about the game. It has no entities, map,
actions, controllers, storage, network or scheduler, and it depends only
on Python's standard library. The game is supplied from outside by the
[rules package](RULES.md). [Architecture](ARCHITECTURE.md) shows where
the kernel sits among the other packages.

`axium_engine` is trusted server-side code. It is not a player
interface, and nothing from it is ever handed to a controller.

## The ideas

| Term | Meaning |
| --- | --- |
| World data | Any immutable value you choose to represent the state of the world. The kernel never looks inside it. |
| Tick | One step of world time. A simulation starts at tick 0, and each successful step adds one. A tick has no length in seconds. |
| Transition function | The function that computes a tick. It receives the current world, this tick's inputs and a random number generator, and returns the next world data and a list of events. The kernel calls it; you write it. |
| Inputs | A tuple of values handed to one step. They are whatever the caller has already decided to accept for this tick. The kernel does not validate or reorder them. |
| Seed | An integer that fixes the sequence of random numbers a simulation will produce. Two simulations with the same seed draw the same numbers in the same order. |
| Event | A small record a transition emits to say what happened, such as "a unit moved". The kernel stamps each with its tick and its position within the tick. |
| Snapshot | Everything needed to continue a simulation from where it is: the world, the tick, the seed and the exact state of the random number generator. |
| Replay | Running the same inputs again, from the same starting point with the same seed and the same transition function, to arrive at the same worlds, events and random numbers. |
| Ruleset version | A label the caller gives the transition function, such as `combat-v1`. A snapshot records it and refuses to resume under a different label. |

## A complete example

This script simulates a running total. Each tick the transition rolls
one die with the kernel's random number generator and adds the roll and
any inputs to the total. The script then replays the run and resumes it
from a snapshot.

Save it as a file of your own, for example `dice.py`, in the repository
root. The names `Tally`, `roll` and `dice-v1` are made up for this
example. Seed 42 and the four input tuples are arbitrary.

```python
from dataclasses import dataclass
from random import Random

from axium_engine import Event, Simulation, Transition, WorldState


@dataclass(frozen=True)
class Tally:
    total: int = 0


def roll(world: WorldState[Tally], inputs: tuple[int, ...], rng: Random) -> Transition[Tally]:
    # world.tick is the tick being left; world.data is the Tally.
    die = rng.randint(1, 6)
    total = world.data.total + die + sum(inputs)
    return Transition(Tally(total), (Event("rolled", (("die", die), ("total", total))),))


def new_simulation() -> Simulation[Tally, int]:
    return Simulation(Tally(), seed=42, ruleset_version="dice-v1", transition=roll)


simulation = new_simulation()
trace = ((), (10,), (), (5, 5))
for inputs in trace[:2]:
    result = simulation.step(inputs)
    print(result.world.tick, result.world.data, dict(result.events[0].event.fields))

snapshot = simulation.snapshot()
for inputs in trace[2:]:
    result = simulation.step(inputs)
    print(result.world.tick, result.world.data, dict(result.events[0].event.fields))

# Replay: a fresh simulation with the same seed and the same inputs.
replayed = new_simulation()
for inputs in trace:
    replayed.step(inputs)
print("replay matches:", replayed.snapshot() == simulation.snapshot())

# Resume: continue from the snapshot taken after tick 2.
resumed = Simulation.from_snapshot(snapshot, ruleset_version="dice-v1", transition=roll)
for inputs in trace[2:]:
    resumed.step(inputs)
print("resume matches:", resumed.snapshot() == simulation.snapshot())
```

After [development setup](DEVELOPMENT.md), run it from the repository
root. It reads and writes no files.

```bash
uv run --no-sync python dice.py
```

It prints the tick, the world data and the event's fields for each of
the four ticks, then the two comparisons:

```text
1 Tally(total=6) {'die': 6, 'total': 6}
2 Tally(total=17) {'die': 1, 'total': 17}
3 Tally(total=18) {'die': 1, 'total': 18}
4 Tally(total=34) {'die': 6, 'total': 34}
replay matches: True
resume matches: True
```

The rolls are the same on every run because the seed is fixed. Tick 2
adds the input 10 and tick 4 adds 5 and 5. The replayed and resumed
simulations end with snapshots equal to the original's, which means the
same world, tick and random number state.

The repository also has a smaller example with an empty world,
[`examples/clock.py`](../examples/clock.py). From the repository root:

```bash
uv run --no-sync python examples/clock.py
```

It runs three ticks with `run(3)` and prints the one event each emits:

```text
tick=1 index=0 kind=clock_advanced
tick=2 index=0 kind=clock_advanced
tick=3 index=0 kind=clock_advanced
```

## The API

`axium_engine` exports seven names. All but `Simulation` are frozen
dataclasses.

| Name | Fields or role |
| --- | --- |
| `WorldState(tick, data)` | The world after exactly `tick` successful steps. `data` is your world data. |
| `Transition(data, events=())` | What a transition function returns: the next world data and a tuple of `Event` values. |
| `Event(kind, fields=())` | `kind` is a string. `fields` is a tuple of `(name, value)` pairs whose values are `str`, `int`, `float`, `bool` or `None`. |
| `TickEvent(tick, index, event)` | An `Event` as committed: the tick it produced and its zero-based position within that tick. |
| `TickResult(world, events)` | What `step` returns: the new `WorldState` and that tick's `TickEvent` values. |
| `Snapshot(world, seed, ruleset_version, random_state)` | The in-memory state needed to continue a simulation. |
| `Simulation` | The tick loop, described next. |

A transition function has this shape:

```python
def transition(world, inputs, rng):
    # world:  WorldState, the committed state at tick n
    # inputs: tuple of this tick's inputs, in the caller's order
    # rng:    random.Random, the only source of randomness to use
    return Transition(next_data, events)
```

`Simulation` has one constructor, one class method, one property and
three methods:

| Member | What it does |
| --- | --- |
| `Simulation(initial_state, *, seed, ruleset_version, transition)` | Creates a simulation at tick 0. `seed` must be an `int` (a Boolean is refused) and `ruleset_version` must not be empty. |
| `simulation.world` | The current `WorldState`. |
| `simulation.step(inputs=())` | Calls the transition once, commits tick `n + 1` and returns a `TickResult`. |
| `simulation.run(ticks)` | Returns an iterator that performs `ticks` steps with empty inputs, one each time the caller asks for the next result. |
| `simulation.snapshot()` | Returns a `Snapshot` of the current state. |
| `Simulation.from_snapshot(snapshot, *, ruleset_version, transition)` | Creates a simulation that continues from a snapshot. It raises `ValueError` if `ruleset_version` differs from the snapshot's. |

Details of `run` that matter in practice:

- Creating the iterator does nothing. Time advances only as the iterator
  is consumed, as fast as the caller consumes it.
- `run(0)` yields nothing. A negative count raises `ValueError`, and a
  fractional or Boolean count raises `TypeError`, both when `run` is
  called.
- The kernel keeps no history. Each `TickResult` is yours to keep or
  discard.
- To feed inputs, call `step(inputs)` yourself in a loop, as the example
  does.

## What the kernel guarantees

- **Ticks count successful steps.** Tick 0 is the initial state. A step
  that succeeds commits tick `n + 1`; the kernel assigns the number.
- **Order is kept.** Inputs reach the transition in the order the caller
  gave them, and events are numbered in the order the transition
  returned them. `(tick, index)` identifies an event within one
  simulation's history, not across simulations or forks.
- **Randomness is isolated.** Each simulation has its own generator,
  seeded from its seed. It never uses or disturbs Python's global random
  state, and two simulations never share a generator.
- **A step is all or nothing.** The next world, the stamped events and
  the next random state are all computed before anything is committed.
  If the transition raises, the tick, the world and the position in the
  random sequence are unchanged, and a retry with the same inputs draws
  the same numbers.
- **`run` commits tick by tick.** If a later tick raises, the earlier
  ticks stay committed and the iterator raises. No events from the
  failed tick are kept.
- **The kernel never reads a clock or sleeps.** A tick takes however
  long the transition takes.
- **The same start, seed, transition and inputs give the same result.**
  That is what makes replay possible. It holds within one Python version
  and one version of the transition's code; see
  [the limits](#limits-of-snapshots-and-replay).

## What the transition function must do

The guarantees above depend on the transition function keeping its side
of the contract. The kernel does not enforce any of this. It is an
agreement between pieces of trusted code and not a security boundary.

- World data, inputs and event fields must be immutable all the way
  down: scalars, tuples, and frozen dataclasses whose contents are also
  immutable. The kernel's own frozen wrappers do not freeze a list or a
  dictionary nested inside your data.
- Do not change the arguments, keep mutable state outside them, do I/O,
  or step another simulation from inside a transition.
- Take all randomness from the `rng` argument. Do not use the `random`
  module's global functions or the time. Do not keep the `rng` object
  after returning: it is a temporary copy, and it becomes the
  simulation's state only when the step succeeds.
- Draw random numbers in a fixed order. Iterate over ordered collections;
  a seed cannot make iteration over a set repeatable.

A transition that breaks these rules can leave effects the kernel cannot
undo. A file it wrote stays written after a failed step.

One caller owns a simulation. Stepping it from two threads at once, or
from inside its own transition, is not supported. The kernel has no
thread pool, event loop or callback registry.

## Events

Events are how a transition reports what happened. An empty tuple is
fine. The kernel has no event bus, no subscribers and no stored journal:
it wraps each event as a `TickEvent`, returns them in the `TickResult`
and forgets them.

Events are internal records. They may describe things a player has not
seen, so they are never sent to a controller as they are. The
[controller adapter](RUNTIME.md#outcome-projection) reads them and
passes on only the outcomes of an entity's own actions. They are also
not a storage format; the
[persistence package](PERSISTENCE.md) has its own encoding for them.

## Limits of snapshots and replay

- **A snapshot is an in-memory object.** It shares the immutable world
  data with the simulation it came from. It is not a file format.
  Writing worlds to disk, hashing them and recovering them after a crash
  is the job of the [persistence package](PERSISTENCE.md), which is
  built on `snapshot`, `from_snapshot` and `step` without changing them.
- **The ruleset version is a label.** `from_snapshot` compares two
  strings. It cannot tell whether the transition function you pass has
  the same code as the one that produced the snapshot. Supplying the
  same code is the caller's responsibility. The persistence package adds
  a check on the source files for stored worlds.
- **Replay is promised only for the same Python and the same code.**
  Python's random number helpers and the rule code can both change
  between versions, and the kernel makes no promise that inputs recorded
  under one version replay identically under another.
- **Forks are independent.** Two simulations resumed from one snapshot
  do not affect each other, and both start from the same random state.

## Ticks and real time

Because a tick has no duration, the same kernel serves two uses.
Example programs and tests run thousands of ticks as fast as the
machine allows. The server runs one tick every few seconds: its
scheduler, in `axium_server.coordinator`, decides when to call the tick
path, and the interval is an operator setting described under
[Scheduling](SERVER_REFERENCE.md#scheduling).

Two situations that look alike are treated differently. A world keeps
ticking while its player is away, because the server is still calling
the kernel. A world does not tick while the server is stopped, and a
restarted server continues from the last committed tick without making
up the ticks that were missed.

## How the rest of Axium uses the kernel

The kernel accepts inputs without judging them. Deciding which of the
controllers' proposed actions are valid, and in what order they take
effect, happens before the inputs reach `step`:

- [Trusted rules](RULES.md) defines the world data (`RulesWorld`), turns
  proposed actions into one prepared batch, and provides
  `registry.transition` as the transition function. The single input to
  each step is that batch.
- [Runtime internals](RUNTIME.md#how-a-tick-runs-controllers) describes
  `advance`, which builds a simulation from a snapshot, runs the
  controllers, prepares the batch and calls `step`.
- [Persistence internals](PERSISTENCE.md) describes how the resulting
  snapshot and the accepted inputs are stored.

## Tests

The kernel's tests are in
[`packages/engine/tests/test_kernel.py`](../packages/engine/tests/test_kernel.py).
They cover each guarantee above, including replay in a separate Python
process. From the repository root:

```bash
uv run --no-sync pytest packages/engine/tests/test_kernel.py
```

This runs only the kernel's tests and should end with a line reporting
that all of them passed.
