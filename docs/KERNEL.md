# Simulation kernel — increment 0.1

`axium_engine` is authoritative game implementation code. It is not a player API and must never be passed to a player controller. The kernel defines no entities, components, map, intents, scheduler, storage or transport. The separate [rules package](RULES.md) builds entity/component/action contracts on its existing transition seam.

## Logical time and transitions

`Simulation(initial_state, seed=..., ruleset_version=..., transition=...)` starts at tick 0. The caller provides trusted rules with this shape:

```python
def transition(world, inputs, rng):
    # world is the committed state at tick n.
    # inputs is a tuple of already-accepted inputs in caller-defined order.
    # rng is the only random source the rules should use.
    return Transition(next_data, events=(Event("something_happened"),))
```

`simulation.step(inputs)` calls the transition once and produces tick `n + 1`. The engine assigns the new tick; rules replace world data and return events. Input order and event order are preserved. This establishes an ordered internal seam, not a simultaneous-action conflict rule. The trusted authority validates intents and establishes their accepted order before they reach this seam; see [Rules](RULES.md) and the [controller coordinator](CONTROLLERS.md).

Ticks have no duration in seconds. The kernel never reads a clock or sleeps. Player absence and server downtime are different: the design calls for the world to continue without a player, while D029 pauses logical time when the server is down. Live cadence remains a future scheduler decision.

`simulation.run(n)` returns an iterator of `n` calls to `step()` with empty inputs. It runs as fast as the caller consumes it; constructing the iterator does nothing. Zero ticks is a no-op; negative, fractional and Boolean counts are rejected. Iterate to completion for accelerated execution:

```python
for result in simulation.run(1_000):
    # Consume or discard each result; the engine keeps no history.
    pass

# Replay an accepted input trace with the same step machinery:
for inputs in recorded_trace:
    result = simulation.step(inputs)
```

One caller owns a simulation. Concurrent or recursive stepping is unsupported. There is no thread pool, event loop, callback registry or scheduler.

## State, randomness and failure

World data, inputs and event fields must be recursively immutable: use scalars, tuples and frozen dataclasses whose contents are also immutable. The engine's frozen wrappers do **not** freeze nested lists or dictionaries. Rules must not mutate arguments, retain mutable external state, use global randomness or time, perform I/O, or invoke other simulations. This is a trusted implementation contract, not a runtime security boundary.

Each simulation uses an integer seed and its own Python `random.Random` state. Each step starts a temporary RNG from the last committed RNG state. The transition, event stamping and next RNG state are computed before committing the replacement world. If a transition raises, the tick, world and RNG position remain unchanged, provided the rules obey the contract. A retry with the same valid inputs uses the same random draws. External effects or mutations by a misbehaving rule cannot be rolled back.

The RNG passed to a transition is temporary; rules should not retain it. Simulations and snapshots do not share mutable RNG objects. Draw order is the transition's explicit execution order. Use stable iteration order in rules; a seeded RNG cannot repair iteration over unordered collections.

`run(n)` commits each successful tick independently. If a later tick fails, previous ticks remain committed and the iterator raises. It does not retain partially produced events for the failed tick.

## Events and snapshots

Rules return a tuple of `Event(kind, fields)` values. `fields` is a tuple of scalar key/value pairs (`str`, `int`, `float`, `bool` or `None`). The engine wraps them as `TickEvent(tick, index, event)` in the returned `TickResult`, using the resulting tick and a zero-based index within that tick. `(tick, index)` identifies order within one simulation history, not across worlds or forks. Empty event tuples are valid. There is no event bus, subscriber lifecycle or retained journal.

These are internal diagnostic structures, not a durable serialization format or player protocol. They may contain authoritative information. The [controller adapter](CONTROLLERS.md) projects only permitted own-action outcomes into separate protocol values; raw events never cross that boundary.

`simulation.snapshot()` captures the world, original seed, caller-supplied ruleset version and current RNG state. `Simulation.from_snapshot(snapshot, ruleset_version=..., transition=...)` resumes or forks this in-memory state; it rejects a different ruleset identifier. The caller must provide the same rule implementation: a matching string does not verify code identity. Snapshots share immutable world data by contract.

Deterministic replay is scoped to the same Python runtime, rules implementation, initial state, seed and accepted input sequence. Python RNG helpers and rule code may change across versions; this increment makes no cross-version replay promise. In-memory snapshot objects are not a stable disk format. The separate
[persistence package](PERSISTENCE.md) implements versioned durable records,
canonical hashes and transactional recovery for supported rules sessions.
It uses this existing snapshot/transition seam without adding storage
concerns or changing failure semantics in the kernel.
