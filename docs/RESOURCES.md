# Base, energy and resources — increment 0.6

`axium_rules.resources` defines the first acquisition loop as the trusted
`resource-v1` ruleset. It composes the existing grid and camera mechanics
with finite matter, batteries and a small manufacturing recipe. The kernel
has no resource, spatial, base or controller knowledge.

## Components and spatial fixtures

A base is an entity assembled from Position, Nonblocking, Storage, Charger
and Fabricator. A camera can support its own controller. A deposit is an
entity with Position, Nonblocking and Deposit. A mobile gatherer combines
Position, Walking, Camera, Battery, Cargo and Extractor. These are example
configurations, not entity classes or kernel exceptions.

Positioned entities block movement by default. Nonblocking fixtures can
share a traversable cell with each other and one blocking entity. Every
position must still be in bounds and on traversable terrain. The current
policy rejects Walking combined with Nonblocking: moving fixtures and
multiple mobile occupants need separate movement rules. Resource services
and deposits are stationary, positioned, nonblocking fixtures. See
[Spatial rules](SPATIAL.md) for occupancy and destination competition.

The resource ruleset defines no damage actions. In [combat-v1](COMBAT.md),
the central base explicitly installs Protection; storage, charging and
manufacturing hardware alone grants no immunity. Trusted scenario-editing
APIs are implementation tools, not player powers.

| Component | Fields and constraints | Public capability |
| --- | --- | --- |
| Battery | `charge`, `capacity`; `0 <= charge <= capacity` | `resource.charge` |
| Cargo | `amount`, `capacity`; `0 <= amount <= capacity` | `resource.deliver` |
| Extractor | Empty marker | `resource.extract` |
| Deposit | Nonnegative `amount` | Observable deposit service |
| Storage | `amount`, `capacity`; `0 <= amount <= capacity` | Observable storage service; own inventory |
| Charger | Positive `rate` | Observable charging service |
| Fabricator | Empty marker | `resource.manufacture` |

Balances, capacities and rates are strict integers within the protocol's
safe integer range. Booleans and fractions are invalid. Capacities and
rates must be positive. Component constructors enforce their field
invariants; ruleset validation also enforces fixture composition and
spatial invariants. Invalid trusted state raises, rather than becoming a
normal rejected player action.

Capabilities describe operational hardware, not a promise that an action
is currently affordable. A zero-charge unit remains present, retains its
memory and camera, and can still charge or deliver. It cannot move or
extract. Removing or disabling hardware removes its capability. Installed payloads
remain available to trusted accounting even when the hardware fails;
[Combat](COMBAT.md) defines damage, repair and structural loss.

## Accounting and interactions

There is one material, matter, measured in indivisible integer units.
Interaction targets must be distinct from the actor and within Manhattan
distance one at tick start: the same cell or one orthogonal neighbor.
Diagonal adjacency is insufficient. Camera range does not extend action
reach. Targets are explicit entity IDs; a controller cannot substitute
another actor's identity.

| Action | Requirements and successful effect | Energy cost |
| --- | --- | --- |
| `move(dx, dy)` | Walking, Position and Battery; one orthogonal step into admissible floor | 1 |
| `extract(target)` | Extractor, Cargo and Battery; transfer exactly one matter from a nearby nonempty Deposit into cargo with free capacity | 2 |
| `deliver(target, amount)` | Cargo; transfer the requested positive amount into nearby Storage, with sufficient cargo and destination capacity | 0 |
| `charge(target)` | Battery and nearby Charger; add `min(rate, capacity - charge)` | 0 |
| `manufacture(dx, dy)` | The actor's Fabricator and Storage; spend six matter and create the documented component configuration at an adjacent admissible floor cell | 0 |

Charging is an explicit external energy source at a stationary base,
not a transfer from another battery. Only a successful charge may inject
energy. A full battery cannot charge. Manufacturing also reserves the remaining protocol-safe entity IDs; if
otherwise-valid manufacturers exceed them, all such requests are rejected.
Rejected actions change no balances,
consume no energy and allocate no IDs. There is no passive drain and no
energy cost for waiting, camera observation or controller execution.
Delivery and manufacturing have no additional energy charge in this first
ruleset; the operational decisions are travel, extraction and returning
to the charging infrastructure. Power generation, source depletion and
richer manufacturing costs remain future work.

For a run without trusted scenario edits:

- Deposit matter + cargo matter + stored matter + matter spent on
  manufacturing remains constant.
- Battery energy + energy spent = initial battery energy + successful
  charging input. New manufactured batteries start empty.

These equations are developer validation tools. They do not grant player
software access to distant inventories or the authoritative journal.

## Simultaneous admission and resolution

All controllers observe tick n. Every proposal is validated against that
same starting world before any effect runs. Resource admission is an
explicit conservative policy, distinct from illustrative sequential rules:

1. Preserve invalid proposals' original rejections. If an actor has more
   than one otherwise-valid action, reject all its candidates. An invalid
   proposal cannot consume that actor's one valid-action opportunity.
2. Reject every contender for a shared move or manufacturing destination.
   Tick-start blockers also prevent entry, including a blocker moving away
   this tick. Swaps, rotations and following into vacated cells remain
   blocked. Nonblocking fixtures do not reserve cells.
3. If accepted candidates collectively request more extraction than a
   deposit's starting matter, reject all those extraction requests.
4. If incoming delivery requests collectively exceed a storage's starting
   free capacity, reject all those deliveries. Manufacturing does not free
   capacity for same-tick deliveries, and deliveries cannot fund same-tick
   manufacture. Each manufacturing actor uses its own starting inventory.

The separate [radio ruleset](COMMUNICATIONS.md) applies these reservations
to physical actions and allows one transmission alongside them. Its
transmission eligibility does not change resource admission. The original
`resource-v1` ruleset has no radio action.

There is no partial fill and no winner chosen by entity ID, arrival order
or RNG. Independent sufficient claims all succeed. Charging services have
no shared power budget; each eligible battery receives its own bounded
charge. This initial policy can stall repeated contention, which is
recorded as deferred work rather than hidden by an arbitrary priority.

The registry applies admitted effects in submission order with its normal
current-state rechecks. Starting reservations and one action per actor
make admitted balance and position updates independent; event order and
new entity ID allocation follow the submitted trace. The controller
coordinator submits actors in ID order and preserves each response's
proposal order. This defines deterministic allocation, not a scarce
resource initiative advantage. Prepared inputs retain all refusal choices
for [accepted-input replay](RUNTIME.md#replay).

A newborn ID does not exist during preparation, so proposals for it are
rejected even if an earlier effect will create it. Expected failures
produce ordinary outcomes. Unexpected validation, effect or observation
errors roll back the entire candidate tick, including world, RNG,
allocator, outcomes and controller memory.

## Manufacturing and deployment

The single recipe costs six stored matter and creates a composition with
Walking, a range-two Camera, a capacity-24 Battery with zero charge, a
capacity-four Cargo with zero matter, and Extractor at the selected
position. No recipe argument can install arbitrary components or code.
The destination must be one orthogonal step from the fabricator and empty
of blockers at tick start. It competes with move and other spawn requests
under the same destination rule. Nonblocking fixtures may share it.

Accumulated deliveries fund the fixed recipe and enable more collection
capacity. Constants are deliberately small for a short
headless demonstration, not permanent balance values or a technology tree.
The empty battery prevents manufacturing from creating free usable energy;
a new unit must charge at the adjacent base before travel.

Controller software is not a manufactured component. The trusted local
example explicitly opts in to assigning chosen software and home memory
from committed `manufactured` events. It creates deployments only in the
next Session, after the creation tick has committed. Without this local
host policy, a new unit is idle and merely eligible for deployment.
Existing software instances keep independent memories. This is not a
remote deployment, ownership or communication service.

## What controllers can know

The version-five [protocol](CONTROLLERS.md) exposes permitted own Battery,
Cargo and Storage values. Remote inventories and other entities' private
components or memories are never projected. Cameras may advertise a
visible entity's deposit, storage, charging or manufacturing service and
whether it blocks movement, but do not reveal quantities or capacities.
Seeing a deposit does not reveal how much matter it holds.

Local contact observations require corresponding hardware and Manhattan
distance at most one: Extractor permits a deposit's current amount, Cargo
permits storage's current amount/capacity, and Battery permits a charger's
rate. These are onboard interaction interfaces and work without a camera.
There are no empty target placeholders or global counts. A remembered
remote deposit or home base receives no updates while out of contact.
Own-state-only units retain their existing observations. Resource target
failures are coarse and must not reveal an unseen target's existence,
components, quantities or location.

Initial home identity and location are legitimate instructions supplied
when the local host deploys gathering software. They are not a live feed
of home inventory. The controller must discover deposits and routes from
its observations and retain any map in its own instance memory.


## Headless expedition

After [setup](DEVELOPMENT.md), run:

```bash
uv run --no-sync python -m examples.resource_grid
```

`resource-expedition-v1` uses `resource-v1`, protocol 5, simulation seed 11
and a fixed hand-authored 15×15 map. There is no terrain-seed selection:
a corridor connects a small base room at `(1, 7)` with a deposit at
`(12, 7)`. The deposit starts with 30 matter, base storage with zero of
40 capacity, and the charger supplies six energy per successful charge.
The first unit starts at the base with 24 energy, capacity-four cargo
and a range-two camera. Software is `gather` version 3 and `manufacture`
version 3. Each policy runs for 100 ticks from an independent identical
starting state. Two synthetic trials demonstrate a decision, not balance
or general superiority across worlds.

The gatherer discovers deposits through camera services and local
contacts. It stores terrain, visits and last-known deposits in its own
JSON memory, then searches known floor for a deposit or unvisited cells.
The safe policy reserves the shortest currently known path to home
charging reach plus two energy, checking this before both travel and
extraction. It accepts a partial load when further extraction would
consume the reserve. It returns, delivers and recharges before leaving
again. The reckless comparison disables that return reserve, fills its
cargo and runs out of energy on the return route. Neither controller
receives the authoritative terrain, deposit quantity at a distance or
aggregate metrics.

| Policy | Matter delivered | Energy spent | Returns | Rejected actions | Stranded | Manufactured | Successful child actions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Safe | 6 | 108 | 3 | 0 | 0 | 1 | 26 |
| Reckless | 0 | 25 | 0 | 0 | 1 | 0 | 0 |

These are local results on the documented Python toolchain. Energy spent
sums successful movement and extraction across all units, including the
manufactured worker. A return is a positive delivery action in this
scenario. Stranded means a zero-charge positioned unit outside every
charger's interaction reach at the end; it does not predict all possible
future deadlocks or count a newborn waiting beside its charger. The
reckless controller stops proposing movement once depleted, so stranding
is possible with zero rejected actions. The program checks matter and
energy conservation and replays every accepted trace without invoking
controllers again.

The base's own software manufactures once after its starting inventory
reaches six matter. The new worker receives a separate instance of the
same gathering software only after creation commits, then charges and
moves. This proves additional operational capacity; it does not establish
fleet coordination. Dynamic occupancy can block a remembered return
route or leave multiple gathering units waiting. The reserve assumes the
known route remains usable; it is not a universal safety guarantee.

The terminal labels the developer's complete map, the first gatherer's
last delivered camera view and its remembered map separately. Panels use
the last delivered starting tick; aggregate metrics include the final
committed tick. Player-view extents come only from observed/remembered
cells. The complete map and accounting totals are host diagnostics, never
controller inputs. The separate [radio demonstration](COMMUNICATIONS.md) adds physical
communications and disconnected fallback. The [combat ruleset](COMBAT.md) also reserves recovery and repair, retains
matter in wreckage, and explicitly accounts for dissipated battery energy.
Its manufactured gathering units additionally carry Structure. No full laboratory, server,
durable records or remote deployment is implemented.
