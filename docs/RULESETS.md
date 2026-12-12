# Ruleset internals

This page is for contributors changing the rule code in
`packages/rules/src/axium_rules/`. It records what each ruleset's
implementation guarantees beyond what the player pages say: component
invariants, the order in which proposals are checked, the internal
rejection reasons, the order of effects within a tick, the conservation
checks, and what the controller adapter projects into observations.
[Trusted rules](RULES.md) describes the machinery all rulesets share
(worlds, entities, components, registries and prepared ticks), and
[Runtime internals](RUNTIME.md#outcome-projection) has the complete table
of how internal rejection reasons become the three reasons a controller
is shown.

The player-facing statements of the same rules are
[Movement](SPATIAL.md), [Cameras and fog of war](SENSORS.md),
[Resources and manufacturing](RESOURCES.md), [Radio](COMMUNICATIONS.md)
and [Damage and repair](COMBAT.md). When a rule changes, change both.

Each ruleset is a registry with a version string. `grid-v3` has movement
and cameras, `resource-v1` adds energy and matter, `radio-v1` adds
radio, and `combat-v1` adds damage and repair. Each one extends the one
before it. The starter world runs `combat-v1`.

Failure and replay work the same way in every ruleset. An expected
refusal is an outcome that changes neither state nor RNG, and an
unexpected error in trusted code discards the whole tick; see
[Failure and randomness](RULES.md#failure-and-randomness). The batch
refusals described below are kept in the `PreparedTick`, so replaying
the accepted inputs reproduces world state, events and RNG state without
running a controller; see [Replay](RUNTIME.md#replay). The sections
below add only what is specific to one ruleset.

## Grid and movement

### Grid terrain and spatial state

`axium_rules.terrain` and `axium_rules.spatial` implement the square-grid
ruleset. The kernel has no map, position, locomotion or collision
knowledge; the grid is one ruleset, and other topologies would be other
rulesets.

`GridTerrain(size, traversable)` describes a finite `size` by `size` world
of square cells. Size is a positive integer. Coordinates are integers from
zero through `size - 1`; x increases east and y increases south. Cells are
a tuple of Booleans in row-major order, indexed by `y * size + x`. True
means traversable and False means impassable. `contains` and
`is_traversable` reject out-of-range coordinates instead of wrapping or
using Python's negative indexing.

`RulesWorld.terrain` is optional: the illustrative nonspatial rules use
None, and the grid ruleset requires terrain. Terrain, entities, positions
and the ID allocator all live in immutable world state, and therefore in
snapshots and prepared batches. No map is hidden in a registry closure or
regenerated when a snapshot is restored. No registered action edits
terrain.

`Position(x, y)` is a typed component with strict integer fields; Boolean
and fractional coordinates are invalid. Every positioned entity stands on
one traversable cell and blocks movement by default, whether or not it has
`Walking`. `Nonblocking()` makes a positioned entity nonblocking: any
number of nonblocking entities may share a floor cell with at most one
blocking entity. `Walking` and `Nonblocking` cannot be installed together.
Entities without `Position` occupy no cell.

The spatial `validate_world` function checks that every position is in
bounds and on traversable terrain, that no two blocking entities share a
cell, and that no entity has both `Walking` and `Nonblocking`. A violation
raises, including on an empty tick. These are programming errors in
trusted state, never rejected player proposals. The resource ruleset
[adds its own check](#resource-components-and-their-invariants) for
service components.

### Terrain generation

`generate_terrain(size, *, seed, obstacle_percent=20)` is used only by the
example programs. The starter world builds its `GridTerrain` from a fixed
set of floor cells and calls no generator.

Generation uses a dedicated `random.Random(seed)`, never the global RNG.
It draws `randrange(100)` exactly once per cell in row-major order, even
at 0% or 100%, and marks the cell traversable when the draw is at least
`obstacle_percent`. Size, seed and obstacle percentage are strict
integers, and the percentage must lie from 0 through 100. Generation
guarantees neither connected terrain nor valid spawn cells, and performs
no pathfinding or smoothing; example programs choose spawn cells
themselves.

The terrain seed is a scenario input, distinct from the simulation seed.
Generation happens before the simulation exists and does not advance the
simulation RNG. Snapshots retain the generated terrain, so restoring one
never regenerates. Movement consumes no randomness; any future random
movement effect must draw from the kernel-supplied transition RNG.

### Movement admission

`POSITION` defines `Position`. `WALKING` defines the empty `Walking()`
component and grants `grid.move`. `spatial.make_registry()` registers
these with `CAMERA`, `NONBLOCKING` and the `move` action under ruleset
version `grid-v3`. The movement-only registry spends no energy; the
resource registry wraps the same validator and adds the battery check and
the cost of 1 energy (`MOVE_ENERGY`).

`ActionIntent(actor, "move", Move(dx, dy))` proposes one orthogonal step:
both deltas must be integers with `abs(dx) + abs(dy) == 1`.

Preparation judges every intent against one shared tick-start world,
before any effect:

1. Each intent is validated alone: identity, action, arguments and
   capability, then `Position`, destination bounds, terrain and tick-start
   occupancy. An invalid intent keeps its own rejection and does not
   compete for a destination.
2. If an actor has several otherwise-valid moves, all of them are rejected
   as `multiple_moves`, and none reserves a destination. (The resource
   registry generalises this to `multiple_actions` across physical
   actions; see [Batch admission](#batch-admission).)
3. Among the remaining candidates, every move sharing a destination is
   rejected as `destination_conflict`. There is no ID, submission-order or
   random winner. In the resource registry a `manufacture` spawn cell
   competes in the same way.

Internal rejection reasons and the public reason the controller adapter
reports for each (`axium_rules.controller.observe`):

| Internal reason | Cause | Public reason |
| --- | --- | --- |
| `out_of_bounds` | Destination outside the grid | `blocked` |
| `impassable_terrain` | Destination is not traversable | `blocked` |
| `occupied` | A blocking entity stood on the destination at tick start, even if it moves away this tick | `blocked` |
| `destination_conflict` | Two or more valid candidates share the destination | `blocked` |
| `invalid_arguments` | Not exactly one orthogonal step, or wrong argument types | `invalid_action` |
| `multiple_moves`, `multiple_actions` | Several otherwise-valid moves or physical actions from one actor | `invalid_action` |
| `missing_capability`, `missing_position`, `insufficient_energy` | No operational `Walking`, no `Position`, or too little charge | `unavailable` |

Any reason not listed in the adapter's `blocked` or `invalid_action` sets
is reported as `unavailable`, so a new internal reason defaults to the
least specific public one. The later sections name only the reasons
their ruleset adds.

Using tick-start occupancy means swaps, rotations and entry into a cell
vacated on the same tick are all refused, and a vacated cell is available
on the following tick. This avoids a graph of movement dependencies and
cascading failures at the cost of convoy throughput. Permitting swaps,
cycles and chains would need dependency resolution, and choosing one
winner for a contested destination would need an initiative or fairness
policy. D045 in the decision log records the choice.

### Movement effects and ordering

The registry applies admitted effects in input order, but that order is
not movement initiative. Admitted moves have distinct actors and distinct
destinations, and none targets a cell that was occupied at tick start, so
their position updates are independent. Permuting the inputs gives the
same final state and the same outcome for each actor; only event order
follows the submitted order. Each applied move emits `action_outcome`
followed by `moved` (entity, source and destination coordinates). A
rejection emits only its outcome. Neither path draws from the RNG.

Expected move failures are outcomes and never stop independent moves or
the tick. `examples/grid.py` prints these internal outcomes directly from
trusted scripted intents; it runs no controller and applies none of the
observation filtering.

That example is the `grid-demo-v1` scenario. It generates a 7 by 7 map
from terrain seed 7 with a 25% obstacle probability, starts the
simulation with seed 11, and places four walking entities on cells
chosen by hand to be traversable for that seed. Five scripted ticks then
show a wall and a boundary refusal, two entities competing for one
destination, an attempted swap, a refused entry into a cell vacated on
the same tick, and a successful entry into that cell on the next tick.
Run it with `uv run --no-sync python examples/grid.py`.

## Cameras

`Camera(range)` is registered as `CAMERA` in the grid registry and grants
the passive capability `grid.camera`. The range is a strict integer from 1
through `MAX_SAFE_INTEGER` (9007199254740991, the protocol's interoperable
integer limit); Booleans, fractions and values outside that interval are
invalid. The map's area bounds the number of candidate cells even at
maximum range. Visibility also requires tracing a line to each candidate
and scanning the entities to find those in view.

`sensors.camera_view(world, entity_id)` returns a view only when the
entity has an operational camera and a `Position`. A camera without a
position still grants `grid.camera` but produces no view. A camera at zero
integrity grants no capability and no view. Observation has no energy
cost. The kernel knows nothing about visibility.

Each view is computed from the same tick-start world used for movement
admission:

- Range is inclusive Chebyshev distance: a cell is a candidate when
  `max(abs(dx), abs(dy)) <= range`, clipped to the grid. Out-of-bounds
  cells are never emitted and coordinates never wrap.
- `line_of_sight` walks a centre-to-centre supercover ray using integer
  comparisons only. Every intermediate cell the segment touches must be
  traversable. At an exact corner crossing both side cells are checked,
  and either being impassable blocks the ray, which prevents diagonal
  peeking. The target cell itself may be impassable: it is visible when
  the ray reaches it, and it blocks cells beyond it.
- Entities never occlude.
- Cells are emitted ordered by y then x. Entities on visible cells are
  emitted in ID order, excluding the observer; co-located entities keep
  separate entries.

`camera_view` sets `blocking: false` for nonblocking entities and lists
`charging`, `deposit`, `manufacturing` and `storage` services for
operational service components. Under `combat-v1` the controller adapter
then adds a `hardware` list and the `recovery` and `repair` services to
each seen entity; see the
[observation policy](#observation-policy-in-the-controller-adapter).
Nothing else about another entity crosses the boundary: no quantities,
ranges, costs, component payloads, controller capabilities, memory or
RNG state. The view carries no world size, edge markers, hidden-cell
placeholders or global counts.

The authority stores no discovered map. A controller's remembered terrain
is an ordinary JSON value in its own memory, never an alias to
authoritative state, so mutable terrain could be added later without any
mechanism to update what controllers remember. Entity IDs are allocated
sequentially and are visible through cameras; hiding the allocation
sequence is not implemented.

## Resources

`axium_rules.resources` builds the `resource-v1` registry. It adds finite
matter, batteries and one manufacturing recipe to the grid and camera
definitions from `axium_rules.spatial`. The radio and combat registries
extend it without changing these rules. The kernel has no resource, base
or recipe knowledge.

### Resource components and their invariants

| Component key | Payload | Constructor invariant | Capability granted |
| --- | --- | --- | --- |
| `battery` | `Battery(charge, capacity)` | `0 <= charge <= capacity`, `capacity >= 1` | `resource.charge` |
| `cargo` | `Cargo(amount, capacity)` | `0 <= amount <= capacity`, `capacity >= 1` | `resource.deliver` |
| `extractor` | `Extractor()` | Empty marker | `resource.extract` |
| `deposit` | `Deposit(amount)` | `amount >= 0` | None |
| `storage` | `Storage(amount, capacity)` | `0 <= amount <= capacity`, `capacity >= 1` | None |
| `charger` | `Charger(rate)` | `rate >= 1` | None |
| `fabricator` | `Fabricator()` | Empty marker | `resource.manufacture` |

Every quantity is a strict `int` no larger than the protocol's
`MAX_SAFE_INTEGER`. Booleans and floats raise `TypeError`, and
out-of-range values raise `ValueError`, in the payload's `__post_init__`.
Invalid trusted state is therefore a programming error and never a
rejected player action.

`deposit`, `storage` and `charger` grant no capability. Controllers can
discover other entities' services through `services` and `nearby`.
An entity with working storage also receives its own `storage` amount
and capacity. A capability grants eligibility only. Affordability is
checked separately against battery, cargo and storage balances.

The ruleset's `validate_world` runs the spatial world validator and then
requires every entity carrying `deposit`, `storage`, `charger` or
`fabricator` to have both `position` and `nonblocking`. Together with the
spatial rule that `walking` and `nonblocking` cannot be combined, this
makes every resource service a stationary fixture. A charger can
therefore never be carried, which is what keeps it from being a mobile
source of free energy.

`worker_components(position, charge=0)` returns the component tuple used
both by scenarios for a starting unit and by the recipe: `position`,
`walking`, `camera` of range 2, `battery` of capacity 24, empty `cargo`
of capacity 4 and `extractor`. It is a helper for one configuration.
It does not define an entity class.

### Action validation order and internal reasons

Each validator runs against the tick-start world during preparation and
again against the current world during resolution. The checks run in the
order listed, and the first failure decides the internal reason. The
adapter reduces all of these to `unavailable` except `invalid_arguments`
(`invalid_action`) and the spatial reasons (`blocked`); see
[Outcome projection](RUNTIME.md#outcome-projection) for that mapping.

- **Target lookup** (`extract`, `deliver`, `charge`): a target ID that is
  not an integer in `1..MAX_SAFE_INTEGER` is `invalid_arguments`; an
  actor with no position is `missing_position`; a target that does not
  exist, is the actor, has no position or is at Manhattan distance
  greater than 1 is `invalid_target`. The same reason is used for a
  missing target and a distant one so that the outcome does not reveal
  whether an unseen entity exists.
- **`move`**: the spatial validator first, then `missing_battery` or
  `insufficient_energy` for less than 1 charge. A zero-charge move into
  a wall is therefore `impassable_terrain`, not `insufficient_energy`.
- **`extract`**: target lookup; `invalid_target` if the target has no
  operational deposit; `missing_cargo`; `cargo_full`; `deposit_empty`;
  then the energy check for 2 charge.
- **`deliver`**: `invalid_arguments` for an amount that is not an integer
  of at least 1, checked before the target; target lookup;
  `invalid_target` if the target has no operational storage;
  `missing_cargo`; `insufficient_cargo`; `storage_full` when free
  capacity is less than the amount.
- **`charge`**: target lookup; `invalid_target` if the target has no
  operational charger; `missing_battery`; `battery_full`.
- **`manufacture`**: the spatial move validator applied to the actor's
  position and `(dx, dy)`, so the destination obeys exactly the bounds,
  terrain and tick-start blocking rules of a move; then
  `missing_storage`; `insufficient_matter` below 6; `identity_exhausted`
  if the next entity ID would exceed `MAX_SAFE_INTEGER`. The fabricator
  itself is nonblocking and has no `walking`; the capability check
  (`resource.manufacture`) is what gates the action.

Validators query hardware with `get_operational_component`, which
returns nothing for a component at zero integrity. Effects read payloads
with `get_component`, on the grounds that validation has already
established the hardware works.

Charge and integrity are separate. A battery at zero charge is still
operational: it grants `resource.charge`, and `charge` is refused only
when the battery is full. A battery at zero integrity would grant no
capability and every energy check would return `missing_battery`, so it
could neither charge nor pay for an action. No ruleset can produce that
state in play. `resource-v1` and `radio-v1` have no damage, and
`combat-v1` can damage only the components in
[`TARGETABLE_COMPONENTS`](#components-and-world-validation), which
include no resource hardware. A failed battery, cargo hold, storage or
other resource component exists only if trusted code such as a scenario
or a test sets its integrity to zero.

Effects emit these events after the `action_outcome`: `moved` then
`energy_spent`; `extracted` then `energy_spent`; `delivered`; `charged`
(with the amount actually added, `min(rate, capacity - charge)`); and
`manufactured` (with `base`, `entity` and `matter`). A rejected action
emits only its outcome, spends no energy and allocates no ID.

### Batch admission

`_resource_conflicts` is the registry's `validate_batch`. It sees only
actions that passed individual validation, and rejects in this order:

1. **One action per actor.** If an actor has more than one candidate,
   all of that actor's candidates are rejected with `multiple_actions`.
   Proposals that failed individual validation are not candidates, so an
   invalid proposal does not use up the actor's one action.
2. **Shared destinations.** `move` and `manufacture` candidates are
   grouped by destination cell. Any cell with more than one claimant
   rejects all of them with `destination_conflict`. Because individual
   validation already refused cells holding a tick-start blocker, swaps,
   rotations and following into a vacated cell stay rejected. Nonblocking
   fixtures do not reserve cells.
3. **Entity ID supply.** If the remaining `manufacture` candidates
   outnumber the IDs left below `MAX_SAFE_INTEGER`, all of them are
   rejected with `resource_conflict`.
4. **Extraction.** If the number of `extract` candidates for one deposit
   exceeds its tick-start amount, all are rejected with
   `resource_conflict`.
5. **Delivery.** If the summed amounts of `deliver` candidates for one
   storage exceed its tick-start free capacity, all are rejected with
   `resource_conflict`.

There is no partial fill and no winner chosen by entity ID, arrival
order or RNG. Claims that fit together all succeed. Charging has no
shared budget and no batch rule. Manufacturing is validated against the
actor's tick-start storage, so same-tick deliveries cannot fund it, and
delivery room is computed from tick-start storage, so a same-tick
manufacture does not free room.

Repeated identical contention can therefore stall: the same claimants
can be refused tick after tick although some of them could have been
served. This is a known limitation, and resolving it is deferred. No
priority rule has been chosen, and none should be added just to hide the
stall. The deferred work is the `evaluate-resource-contention-progress`
entry in [TODO.md](../TODO.md).

`radio-v1` and `combat-v1` wrap this function. Radio excludes `transmit`
from the one-action count and applies its own one-transmission rule;
combat adds oversubscription rules for `recover` and `repair`.

### Resolution order and entity IDs

The registry still applies admitted actions in submission order and
rechecks each against the current world. Tick-start reservations and the
one-action rule make the admitted effects independent of one another:
no admitted action can invalidate another, so the order affects only the
order of events and which entity ID a `manufacture` receives. The
coordinator submits actors in entity ID order, which makes ID allocation
deterministic. That ordering confers no advantage in claiming a scarce
resource.

An entity created during a tick does not exist during that tick's
preparation. A proposal naming it as actor is rejected with
`unknown_entity` even though an earlier effect in the same tick will
create it.

If trusted code raises during a tick, the ID allocator is discarded with
the rest of the candidate world, so a manufacture in a failed tick uses
up no ID. The coordinator also keeps every controller's previous memory
and outcomes in that case; see
[What happens to memory](RUNTIME.md#what-happens-to-memory).

### Conservation

Under `resource-v1` and `radio-v1`, for a run in which trusted code
makes no edits to the world, two equalities hold after every tick:

- deposit matter + cargo matter + stored matter + matter spent on
  manufacturing = initial matter;
- battery energy + energy spent = initial battery energy + energy
  supplied by applied `charge` actions.

Matter spent is the sum of the `matter` fields of `manufactured` events,
energy spent the sum of `energy_spent` amounts, and energy supplied the
sum of `charged` amounts. Manufactured batteries start at zero charge,
so creation adds no energy. Radio moves neither matter nor energy.

`combat-v1` adds wreckage, repair and destruction, and both equalities
gain terms; the combat forms are under
[Conservation under combat-v1](#conservation-under-combat-v1).

`examples/resource_grid.py` checks both equalities at the end of each
run and raises if either fails. `examples/communication_grid.py` does
the same under `radio-v1`; its scenario has no manufacturing, so it
checks that total matter is unchanged. Both also replay the accepted
inputs and raise if the replayed world or RNG differs.

### Manufacturing and deployment

The one recipe takes no argument that selects components, and controller
software is not part of the created entity. `combat-v1` wraps the
`manufacture` effect to add a structure to the new unit; see
[Combat](#components-and-world-validation).

Deployment of software to a manufactured entity is a host decision made
after the creating tick commits. The server leaves a new unit without a
deployment until the player installs one. `examples/resource_grid.py`
instead installs the gatherer itself from committed `manufactured`
events, which is a property of that example host and not of the rules.

## Radio

### Component and transmit validation

`RADIO` holds `Radio(range)` and grants `radio.transmit`. `range` must be
a strict integer from 1 to `MAX_SAFE_INTEGER`; Booleans, floats and
values outside that interval raise at construction. Radio has no energy
cost, including at zero battery charge.

`transmit` takes `Transmit(recipient, payload_json)`. The controller
adapter encodes the wire payload with `encode_radio_payload` (canonical
JSON: sorted keys, no insignificant whitespace, at most 1,024 UTF-8 bytes
and depth 8 with the root at depth 0), and the validator re-encodes the
text and requires it to be unchanged, so only canonical text enters world
state. The validator rejects a non-integer or out-of-range recipient and
a non-canonical payload as `invalid_arguments`, and an actor without
`Position` as `missing_position`. An actor without an operational radio
fails the capability check first.

The validator never looks up the recipient. A send to an unknown ID, to
the sender itself, to an entity without position or operational radio,
or to one out of range is accepted exactly like a deliverable one, and
consumes the same transmission allowance. This is deliberate: batch
admission must not work as a probe for which IDs exist or carry radios.

A radio without `Position` still grants the capability, so
`controller_capabilities` lists `radio.transmit` for it, but `observe`
adds the `radio` key only when the entity has both an operational radio
and a position.

Of the reasons this ruleset adds, the adapter reports
`multiple_transmissions` (see the next section) as `invalid_action`,
alongside `invalid_arguments`. `missing_position` and
`missing_capability` are reported as `unavailable`. An applied
`transmit` outcome acknowledges only that the send was accepted locally;
no outcome or event tells the sender whether a message was delivered.

### The transmission allowance

`_radio_conflicts` is the radio registry's `validate_batch`. It splits
the individually valid candidates into `transmit` and everything else.
The non-transmit candidates go through the resource registry's
`_resource_conflicts` unchanged, so the one-physical-action rule,
destination contention and resource reservations are exactly those of
the resource rules. Among the transmits, every candidate from an actor
with more than one is rejected as `multiple_transmissions`. Proposals
that failed their own validation are not candidates and do not count
toward either allowance. Radio cannot fund, reorder or enable a physical
action.

### The transport step

`RadioRegistry.transition` runs the ordinary registry transition and
then one fixed transport step. It is a small ruleset-specific operation,
not a general scheduler or phase framework.

1. For each `transmit` whose outcome is `applied`, `_can_deliver` is
   evaluated against the tick-start world passed to the transition, not
   the resolved one. It requires distinct existing entities, an
   operational radio and a position on both, and Chebyshev distance at
   most the smaller of the two ranges. Terrain and other entities do not
   interfere, and nothing is probabilistic.
2. Each deliverable send becomes a `RadioMessage(sender, recipient,
   sent_tick, delivery_tick, payload_json)` with `delivery_tick ==
   sent_tick + 2`, appended in batch input order. The coordinator
   submits actors in entity ID order and keeps each response's action
   order, so a cohort is ordered by sender ID.
3. The previous `pending_messages` become `received_messages`, the new
   list becomes `pending_messages`, and the previous received cohort is
   dropped. One `radio_delivered` event (sender, recipient, sent tick,
   no payload) is emitted per delivered message.

Consequences worth keeping in mind when changing this code:

- Eligibility is fixed by send-start geometry. Movement during the send
  tick or while the message is pending neither cancels nor rescues it.
  An entity created later in the send tick cannot be a recipient.
- `RadioMessage` and `check_messages` enforce the invariants: distinct
  sender and recipient, `delivery_tick` exactly two after `sent_tick`,
  canonical payload text, at most one message per sender in a cohort and
  one delivery tick per cohort. `_check_message_ticks` requires pending
  messages to be due at `tick + 1` and received ones at `tick`, at both
  preparation and transition entry.
- Retention is one committed tick whether or not the recipient has a
  deployment and whether or not its controller run succeeds. Empty ticks
  advance and expire messages like any other tick.
- There are no global sequence numbers in player views, no engine
  retries and no duplicate delivery. A failed trusted tick publishes
  nothing: pending and received messages stay at the previous committed
  state with the rest of the session (see
  [What happens to memory](RUNTIME.md#what-happens-to-memory)), so
  retrying it cannot deliver a committed message twice.
- Payloads are stored as canonical JSON text so that snapshots and
  checkpoints never share mutable data between controllers. `observe`
  decodes a fresh value for each request and projects only messages
  whose `recipient` is the observed entity and whose `delivery_tick` is
  the current tick.

### Snapshots, replay and persistence

`pending_messages` and `received_messages` are immutable tuples on
`RulesWorld`, so they are authoritative world state like terrain and
entities. A snapshot carries both cohorts. Replaying accepted inputs
runs the same `RadioRegistry.transition` and therefore reproduces
transport, including which sends were deliverable, without running any
controller. A session checkpoint additionally keeps each deployment's
private memory, which is what continuing a run needs beyond the world.
`examples/communication_grid.py` checks both: it replays from the
initial state and continues from a checkpoint taken while a message is
pending.

The [persistence layer](PERSISTENCE.md) commits the two cohorts
atomically with the tick and requires them to agree with the tick when a
snapshot is loaded. None of this implies compatibility across ruleset or
implementation versions: a snapshot or recorded input is meaningful only
to the code that produced it.

### The player management boundary

The authenticated player interface serves the home base's current
observation through the same `observe` adapter. Reading it over HTTP
neither consumes messages nor extends their lifetime: the same inbox can
be read repeatedly while its tick is current, and it expires on the next
successful tick whether or not anything read it. There is no message
history endpoint. Activating a deployment commits at the current tick
and leaves pending and received messages untouched; it does not deliver
a message early or refresh an inbox.

## Combat

### Components and world validation

| Component | Contract |
| --- | --- |
| `Structure` | Optional. Its integrity is the body's integrity; there is no mandatory entity hit-point field and no universal alive or defeated flag. |
| `Weapon(range, damage=1, energy_cost=2)` | Grants `combat.attack`. All three fields are strict integers of at least 1. |
| `Protection` | Explicit attack immunity. It is not inferred from service hardware; a storage, charging or manufacturing installation without it can be attacked. |
| `Recovery` | Grants `combat.recover`. |
| `Repair` | Grants `combat.repair`. |
| `Wreckage(amount)` | Finite recoverable matter, a strict integer of at least 0. |

`combat._validate_world` adds these invariants to the radio registry's:

- An entity with `Structure` must have `Position`, so that remains have
  a place.
- An installed `Structure` at zero integrity is invalid world state. The
  transition converts it to wreckage in the same tick.
- For an entity with `Structure`, cargo capacity plus storage capacity
  plus deposit amount must not exceed `MAX_SAFE_INTEGER`, so destruction
  can always produce one valid wreckage amount.
- An entity with `Repair` must also have `Storage`, `Position` and
  `Nonblocking`. Repair is a stationary service.
- An entity with `Wreckage` has exactly the components `nonblocking`,
  `position` and `wreckage`, all operational.

The combat registry replaces `manufacture`'s effect with
`_manufacture_structured`, which runs the resource effect and then
attaches `Structure` with integrity 3 of 3 to the new unit. The recipe
is otherwise the resource registry's. A scenario's starting units get
whatever structure the scenario gives them; `starter-v1` gives its first
unit the default 1 of 1.

`TARGETABLE_COMPONENTS` is `camera`, `radio`, `structure`, `walking` and
`weapon`. Only these can be attacked or repaired, so no other component
can reach zero integrity through play. In particular resource hardware
cannot fail in play; the
[resource validation notes](#action-validation-order-and-internal-reasons)
say what a failed battery would do.

### Admission and internal rejection reasons

Attack, recover and repair are physical actions under the same
`multiple_actions` rule as the resource actions; `_combat_conflicts`
first applies `_radio_conflicts` and then two more reservations:

- Recoveries are grouped by target. If the requested amounts sum to
  more than the wreckage holds at tick start, every recovery of that
  target is rejected as `resource_conflict`.
- Repairs are grouped by target and component. If there are more of
  them than the component has points missing, all are rejected as
  `resource_conflict`.

No actor wins by ID or submission order.

`_validate_attack` returns `invalid_arguments` for a malformed target or
component type, `unavailable` for a missing operational weapon or
position, and the resource rules' `missing_battery` or
`insufficient_energy` for energy. It then checks the attacker's
`camera_view` before it looks at the target entity at all, and returns
`unavailable` if the target is not in view. Only then does it check that
the named component is targetable, installed and operational, that the
target has no operational `Protection`, and that Chebyshev distance is
within weapon range, each failing as `unavailable`. The ordering matters:
a guessed ID, a hidden entity and a nonexistent one are refused on the
same branch.

`_validate_recover` and `_validate_repair` use the resource rules'
`_nearby_target` (Manhattan distance at most 1; `invalid_target`
otherwise), and repair additionally accepts the actor's own ID.

`CombatRegistry.transition` rebinds the `attack` and `repair` validators
so that the in-transition recheck also runs against the tick-start
world. Attack visibility, range and energy eligibility and repair
eligibility therefore do not change when a target moves or matter
arrives during resolution. Move and resource validators keep their
existing current-state rechecks and starting reservations.

The controller adapter maps `invalid_arguments` and `multiple_actions`
to `invalid_action` and every other combat reason (`unavailable`,
`missing_capability`, `missing_battery`, `insufficient_energy`,
`invalid_target`, `missing_position`, `resource_conflict`) to
`unavailable`. No combat reason maps to `blocked`.

### Damage, destruction and delivery order

`CombatRegistry.transition` first runs the radio registry's transition,
which resolves the admitted physical actions (repairs included) and
radio sends. It then does three things in order:

1. Weapon damage from every applied attack is summed per `(target,
   component)`, using the attacker's weapon as it was at tick start, and
   applied in sorted key order. Integrity is clamped at zero. Each
   application emits `hardware_damaged` with the entity, component,
   damage actually removed (`min(amount, integrity)`) and remaining
   integrity. Repairs are admitted actions and were applied when those
   resolved, so in any tick repair precedes new damage.
2. Every entity whose installed `Structure` is no longer operational is
   replaced by an entity with the same ID and exactly `Nonblocking`,
   `Position` and `Wreckage(matter)`, where `matter` is cargo amount
   plus storage amount plus deposit amount. No matter is created from
   component counts or integrity, and a zero-amount wreckage is valid.
   `entity_destroyed` records the matter and the battery charge that
   dissipated. The ID is never reassigned and the allocator is
   unchanged.
3. The received cohort is filtered by `_receiver_survives`: the
   recipient must still exist with a position and an operational radio.
   Range is not rechecked. The inner radio transition's
   `radio_delivered` events are discarded and re-emitted for the
   surviving messages only. Pending messages are not filtered by sender,
   so a message outlives its sender.

Damage events are developer diagnostics. Controllers receive only the
`applied` outcome of their own attack and whatever their next
observation shows.

This transition is the only combat path. Accepted-input replay and
continuation from a snapshot run the same `CombatRegistry.transition`,
and the [persistence layer](PERSISTENCE.md) stores sessions and accepted
inputs without a second implementation of damage. If trusted code raises
anywhere in it, the whole candidate tick is discarded, including damage
already computed, wreckage conversion, message transport and ID
allocation.

### Conservation under combat-v1

Under `combat-v1` the two
[resource equalities](#conservation) gain terms for wreckage, repair and
destruction. For a run in which trusted code makes no edits to the
world, after every tick:

- deposit matter + cargo matter + stored matter + wreckage matter +
  matter spent on manufacturing + matter spent on repair = initial
  matter;
- battery energy + energy spent + energy dissipated on destruction =
  initial battery energy + energy supplied by applied `charge` actions.

Matter spent on repair is the sum of the `matter` fields of `repaired`
events (1 per restored point). Destruction moves an entity's cargo,
storage and deposit matter into its wreckage and so leaves the matter
total unchanged; the charge of its battery is lost and reported as
`energy_dissipated` on the `entity_destroyed` event. Weapon energy is
ordinary `energy_spent`.

`examples/combat_grid.py` checks both after every tick and raises if
either fails. Its scenario has no manufacturing, so its matter check has
no manufacturing term. It also replays the accepted inputs and continues
from a snapshot taken while a message is pending.

### Observation policy in the controller adapter

`_hardware(entity)` projects `{component, integrity, maximum,
functional}` for each installed component whose key is in
`OWN_COMPONENT_KEYS`, and with `visible=True` only for keys in
`VISIBLE_COMPONENT_KEYS` (the five targetable ones). Own `hardware`
therefore includes non-equipment keys such as `position`, `nonblocking`,
`protection` and `wreckage`; it never serializes component payloads.

For each entity in a camera view, `controller.observe` adds a `hardware`
list when the entity has any installed component in
`VISIBLE_COMPONENT_KEYS`, including failed ones. It adds `recovery` to
`services` for any entity with an operational `Wreckage` component,
including one whose amount is zero, and `repair` for an operational
`Repair`, and then sorts the service list.

`nearby` adds `recovery: {amount}` only when the observer has
operational recovery and cargo, and `repair: {hardware}` only when it
has operational repair and storage. Neither needs a camera.

`controller_capabilities` reports `combat.attack` from the weapon alone.
An entity with a working weapon and a failed camera keeps the capability
and the `weapon` key although every attack it sends will be refused.
