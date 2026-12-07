# Grid world and movement

`axium_rules.terrain` and `axium_rules.spatial` implement the first actual
spatial ruleset. They are trusted authoritative implementation code. The
kernel has no map, position, locomotion or collision knowledge. This grid
is one initial ruleset, not a requirement for all future worlds.

## Terrain and spatial state

`GridTerrain(size, traversable)` describes a finite `size × size` square
world of square cells. Size is a positive integer. Coordinates are integers
from zero through `size - 1`; x increases east/right, y south/down. Cells
are a tuple of Booleans in row-major order, indexed by `y * size + x`.
True means traversable; False means impassable. Queries reject out-of-range
coordinates instead of wrapping or using Python's negative indexing.

`RulesWorld.terrain` is optional: the illustrative nonspatial rules still
use None. The grid ruleset requires terrain. Creation and component edits
preserve it. Terrain, entities, positions and the ID allocator all reside
in immutable world state and therefore in snapshots and prepared batches.
No map is hidden in a registry closure or regenerated on snapshot restore.
There is no terrain-editing action in this ruleset.

`Position(x, y)` is a typed component with strict integer fields; Boolean
and fractional coordinates are invalid. Every positioned entity is located
on one traversable cell. It blocks movement by default, including without
locomotion. `Nonblocking()` / `NONBLOCKING` explicitly makes a fixture
nonblocking; any number of these may share floor with one blocking entity.
Walking and Nonblocking cannot coexist in this initial stationary-fixture
policy. Entities without Position do not occupy a cell. The spatial world
validator checks bounds, terrain and blocker uniqueness; invalid trusted
state raises even on an empty tick. These are programming errors rather
than rejected player proposals. [Resource fixtures](RESOURCES.md) use this
composition for bases and deposits; the kernel has no occupancy knowledge.

## Reproducible generation

`generate_terrain(size, seed=..., obstacle_percent=20)` uses a dedicated,
explicitly seeded Python RNG during scenario initialization. It draws
`randrange(100)` once per cell in row-major order, even at 0% or 100%, and
marks the cell traversable when the draw is at least `obstacle_percent`.
Size, seed and obstacle percentage are strict integers. Generation uses no
global RNG, guarantees neither connected terrain nor valid spawn cells,
and performs no pathfinding or terrain smoothing.

The terrain seed is a scenario input, distinct from the simulation seed.
Generation does not advance the simulation RNG. Movement consumes no
randomness. Future random effects must use the kernel-supplied transition
RNG. Replay assumes the same runtime and rules implementation; snapshots
retain the resulting terrain and resume without generation.

## Components, actions and conflicts

`POSITION` defines Position; `WALKING` defines the empty `Walking()`
locomotion component and grants `grid.move`. `spatial.make_registry()`
registers these, [Camera](SENSORS.md), Nonblocking and the `move` action under
ruleset version `grid-v3`. The movement-only grid does not consume energy;
`resource-v1` adds the [battery and resource admission policy](RESOURCES.md).
`ActionIntent(actor, "move", Move(dx, dy))` proposes one orthogonal step:
both deltas must be integers and `abs(dx) + abs(dy) == 1`. A zero step,
diagonal or larger step is rejected. Submit no move to wait.

Preparation uses one shared tick-start world, before any effects:

1. Validate each intent's identity, action, arguments and capability, then
   its Position, destination bounds, terrain and tick-start occupancy.
   Invalid intents retain their original rejection and do not compete.
2. If an actor has multiple otherwise-valid moves, reject all of them as
   `multiple_moves`. These moves no longer reserve any destination.
3. Among the remaining candidates, reject every move sharing a destination
   as `destination_conflict`. There is no ID, submission-order or random
   winner. All other moves succeed.

| Situation | Result in this increment |
| --- | --- |
| Out of bounds or obstacle | `out_of_bounds` or `impassable_terrain` |
| No locomotion or no Position | `missing_capability` or `missing_position` |
| Destination blocked at tick start | `occupied`, even if its occupant moves |
| Two or more valid moves to one empty cell | All contenders rejected |
| Swap, rotation, or following into a just-vacated cell | Blocked by tick-start occupancy |
| Independent moves to different initially empty cells | All succeed |

A vacated cell becomes available on the following tick. A convoy therefore
cannot advance together every tick. This conservative rule avoids a graph
of movement dependencies and cascading failures. Allowing swaps/cycles and
chains would be more permissive but needs those additional rules; choosing
one destination winner would require an initiative/fairness policy. Neither
is necessary yet. This is an explicit versioned movement policy for the
first slice, not a permanent movement or combat decision.

The registry still applies effects in input order, but this is not movement
initiative: admitted moves have distinct actors and destinations, and none
targets a starting occupied cell. Their updates are independent. Input
permutations produce the same final state and actor-specific outcomes;
event order follows the submitted trace. Each success emits `action_outcome`
then `moved` (entity, source and destination coordinates); a rejection emits
only its outcome. No RNG is consumed on either path.

The grid-only registry contains only movement. The separate [resource
ruleset](RESOURCES.md) explicitly combines movement, extraction, delivery,
charging and manufacturing: moves and spawns share destination competition,
with tick-start balance reservations and one valid physical action per actor.
The [radio ruleset](COMMUNICATIONS.md) permits a separate transmission in
that tick. Both endpoints use their send-start positions for eligibility;
movement does not change a pending message's destination or eligibility.
Removal, mutable terrain, hardware damage and combat require additional
policy. The illustrative registry retains its separate sequential policy.

## Replay and failure

Use the existing `registry.prepare(simulation.world, intents)` followed by
`simulation.step((batch,))`. Batch rejection decisions are retained in
`PreparedTick` for replay. The batch is bound to its starting tick, complete
state (including terrain), and ruleset version. Authoritative batches and
registries are not player APIs; manually bypassing preparation is unsupported.

Expected move failures are outcomes and do not stop independent moves or
the tick. Unexpected trusted failures propagate and roll back the entire
tick, including earlier movement, events and RNG draws, under the existing
[kernel contract](KERNEL.md). In-memory continuation is not durable storage.

## Terminal demonstration

Run `uv run --no-sync python examples/grid.py` after setup. The small
`grid-demo-v1` scenario uses terrain seed 7, simulation seed 11 and a 7×7
map with 25% obstacle probability. Four entities start on explicitly chosen
traversable cells. It prints the map and every action outcome for five ticks:
obstacle/boundary failures, competing destinations, an attempted swap, and
a cell vacated in tick 4 that another entity enters successfully in tick 5.

The rendering exposes the entire authoritative world to the developer.
Intents are trusted scripted data, not a controller, public protocol,
observation API, fog-of-war implementation or navigation algorithm.
