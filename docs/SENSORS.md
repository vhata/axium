# Cameras and fog of war

The trusted grid ruleset `grid-v3` registers `Camera(range)` as `CAMERA`,
granting the discoverable passive capability `grid.camera`. The range is
an integer from 1 through 9007199254740991; booleans, fractions and values
outside that interval are invalid. This upper bound is the protocol's
interoperable integer limit. Visibility work is clipped to the finite map,
even when a camera's range exceeds it. Cameras need Position and terrain
to produce observations; a positionless camera still advertises hardware
availability but produces no view. Removing or disabling the component
removes its capability and view. Camera observation has no energy cost, including at
zero battery charge. [Combat](COMBAT.md) defines camera damage and repair;
software may retain its previously observed map after losing the sensor.

## Visibility contract

Each invocation observes the same tick-start world used for movement
admission. The camera passively returns a fresh view on every invocation;
there is no sensing action or navigation in the rules. The generic kernel
is unchanged and knows nothing about visibility or spatial mechanics.

- Range is inclusive Chebyshev distance: a cell is eligible when
  `max(abs(dx), abs(dy)) <= range`. This is an axis-aligned square around
  the observer, including its own cell, clipped to the grid.
- Visibility follows a straight segment between cell centers. Every
  intermediate cell touched by the segment must be traversable. The
  integer supercover traversal checks both side cells at exact corner
  crossings: either impassable side blocks diagonal peeking.
- An impassable target cell is visible when the ray reaches it. It blocks
  cells beyond it. Traversable terrain is transparent. Entities do not
  occlude light. Blocking entities obstruct movement; stationary Nonblocking
  fixtures may share cells.
- Out-of-bounds cells are omitted. Coordinates never wrap. The view has
  no size, edge markers, hidden-cell placeholders or global counts.
  Omission alone does not distinguish range, occlusion and world edges.
  The current grid's nonnegative coordinate convention is public.
- Visible terrain is ordered by y then x. Other positioned entities in
  visible cells are ordered by ID; self is excluded. Their fields are ID
  and position, plus optional `blocking: false` and advertised service
  names. Co-located entities retain separate IDs. Services reveal only
  deposit, storage, charging, manufacturing, recovery or repair availability,
  never quantities or inventories. The adapter may also expose current
  condition for the public camera/radio/structure/walking/weapon set,
  identifying legitimate component targets. Ranges, costs, internal
  modules and arbitrary component payloads remain private. Stable IDs are world-local identifiers, not ownership
  or controller information; allocation-sequence privacy remains deferred.

The rules adapter projects only approved protocol fields. A camera never
exposes arbitrary component lists, controller capabilities, memory, RNG
state, terrain behind walls or the full world. Units without operational cameras have
no camera view. Own resources and nearby contact quantities require the
separate hardware described in [Resources](RESOURCES.md); own position and
coarse prior outcomes remain available. Boundary, terrain, occupancy and
competition failures still all report `blocked`, including with a camera;
there is no extra refusal detail. Runtime diagnostics receive no world
state. Trusted processes remain unsandboxed, as described in
[Controllers](CONTROLLERS.md).

## Current knowledge and player memory

The authority stores no discovered map and never refreshes remembered
cells for a controller. Every camera view is current visibility only.
A controller may retain those observations in its own instance memory.
Absence from a later view does not erase or update that memory, and a
remembered entity would not imply current presence. Terrain is immutable
in this ruleset, but remembered knowledge is still a separate JSON value,
not an alias to authoritative state. Future mutable terrain needs no
magical update to unseen remembered cells.

The standalone `explore` controller stores observed terrain and visited
positions, then breadth-first searches known traversable cells for the
nearest unvisited cell, with east/south/west/north tie ordering. Moving to
new cells reveals more terrain; routing through already visited cells
lets it backtrack around obstacles. It never assumes unknown cells are
safe. It stops when no unvisited known floor is reachable, so omitted
exterior cells do not create perpetual frontier targets. Currently
visible blocking entities temporarily obstruct its routes without becoming
permanent terrain. Without a camera or movement capability it waits, retaining its
map. This is an example policy, not guaranteed exploration in dynamic
multi-unit worlds or a general pathfinding service.

## Headless comparison

After [setup](DEVELOPMENT.md), run:

```bash
uv run --no-sync python -m examples.exploration_grid
```

`camera-exploration-v2` uses `grid-v3`, protocol 5, simulation seed 11,
terrain seeds `(0, 1, 2)`, 9×9 generated maps, 25% obstacle probability,
the first row-major traversable spawn and 64 ticks per run. Camera range
is 2. Software is `wander` version 5 or `explore` version 4 (memory schema
1). Each seed runs three independent arms with identical terrain, spawn
and tick budget: blind wandering, exploration without a camera, and
exploration with a camera. Nine runs are a demonstration, not a laboratory
or a statistical estimate. No seeds are discarded or regenerated.

| Seed | Software | Camera | Unique cells / reachable | Visited coverage | Failed moves | Delivered terrain cells |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | wander 5 | no | 10 / 62 | 16.1% | 30 | 0 |
| 0 | explore 4 | no | 1 / 62 | 1.6% | 0 | 0 |
| 0 | explore 4 | yes | 52 / 62 | 83.9% | 0 | 75 |
| 1 | wander 5 | no | 15 / 63 | 23.8% | 9 | 0 |
| 1 | explore 4 | no | 1 / 63 | 1.6% | 0 | 0 |
| 1 | explore 4 | yes | 50 / 63 | 79.4% | 0 | 69 |
| 2 | wander 5 | no | 1 / 1 | 100% | 64 | 0 |
| 2 | explore 4 | no | 1 / 1 | 100% | 0 | 0 |
| 2 | explore 4 | yes | 1 / 1 | 100% | 0 | 4 |

These are local synthetic results on the documented Python toolchain.
Visited cells include the initial position and every committed arrival.
The host alone computes reachable floor in the initial component for the
coverage denominator; neither that count nor the full map enters a
controller request. Delivered terrain counts unique camera cells across
actual invocations, including walls and possibly disconnected visible
floor; it is not a coverage fraction. Blind software receives no terrain
cells even though its own positions provide useful information.

Seed 2's spawn is an isolated cell. All arms attain 100% visited coverage,
but the camera explorer can avoid futile moves. Seeds 0 and 1 demonstrate
more exploration with camera hardware and map-building software. This does
not isolate every software/hardware effect or prove superiority in other
worlds, dynamic occupancy, enjoyment or balance.

The example labels the complete developer map, currently visible terrain
and controller-remembered terrain separately. Its sample panels all refer
to the last delivered starting tick (63), after that decision has stored
its observations; aggregate metrics include the final movement to tick 64.
Knowledge render extents come only from supplied cells and own position,
never from authoritative dimensions. `?` means unknown within that extent;
remembered cells are not current visibility. Every run replays accepted
inputs without executing controllers and checks world, events and RNG.
This is in-memory verification, not durable memory or diagnostic replay.
