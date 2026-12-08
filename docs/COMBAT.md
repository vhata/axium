# Damage, combat and recovery

`axium_rules.combat` implements `combat-v1`, composing resource and radio
mechanics with physical damage. The kernel remains unaware of combat.
The world supplies interactions and consequences; player software chooses
objectives. There is no universal alive, defeated or victory field.

## Installed and operational hardware

Every installed component carries `integrity` and `max_integrity`, defaulting
to one. Both are strict interoperable integers; the maximum is positive and
integrity lies between zero and that maximum. Integrity greater than zero
is operational. Partial damage above zero does not reduce performance.

`get_component` queries installation; `get_operational_component` queries
functioning hardware. Capabilities come only from operational providers.
Position and physical obstruction remain properties of the installed body:
losing locomotion does not make a unit disappear or become nonblocking.
Resource affordability still depends on balances, not only capabilities.
A depleted but intact battery can charge; a failed battery cannot.

Trusted payload replacement preserves condition. Explicit damage or repair
changes integrity. Component removal detaches the installed component;
zero integrity leaves failed hardware installed and potentially repairable.
Neither operation creates a transferable inventory item.

Structure is an optional component. Its integrity is the integrity of that
body, not a mandatory entity hit-point field. Computational hardware,
execution budgets and storage penalties are not modeled. A damaged radio
or camera never stops otherwise functioning local software.

## Components and operations

| Component | Contract |
| --- | --- |
| `Structure` | Optional structural failure boundary; zero integrity destroys the active composition. |
| `Weapon(range, damage=1, energy_cost=2)` | Grants `combat.attack`; positive Chebyshev range and damage, positive energy cost. |
| `Protection` | Explicit attack immunity for the designated central base; not inferred from service hardware. |
| `Recovery` | Grants `combat.recover`; requires operational cargo for material transfer. |
| `Repair` | Grants `combat.repair`; a stationary service spending its own stored matter. |
| `Wreckage(amount)` | Stationary nonblocking remains with finite recoverable matter. |

All numeric fields reject Booleans, fractional values and values outside
the protocol's safe integer range. Trusted composition validation rejects
invalid world state before player actions run. Structured compositions bound
the sum of cargo/storage capacities and deposit matter to one interoperable
integer, so destruction can always produce a valid single wreckage amount.

| Action | Admission and effect |
| --- | --- |
| `attack(target, component)` | Own operational Weapon, Camera and Battery; sufficient energy; distinct visible target within weapon range; installed functioning public target component; no Protection. Consume weapon energy and accumulate weapon damage. |
| `recover(target, amount)` | Own operational Recovery and Cargo; positive amount; distinct wreckage within Manhattan distance one, sufficient starting matter and cargo capacity. Transfer exactly that amount; no energy cost. |
| `repair(target, component)` | Own operational Repair and Storage; own or adjacent public hardware below maximum; at least one stored matter. Spend one matter to restore one integrity; no energy cost. |

The initial targetable set is `camera`, `radio`, `structure`, `walking`
and `weapon`. Attacks require the same current camera visibility used by
observations, including terrain occlusion. A guessed private key, hidden
entity or unseen hardware cannot identify a target through detailed
rejection messages. Target condition must be observed again to learn the
result; an applied attack outcome does not report damage, a kill or private
state. The authority's detailed damage events are developer diagnostics.

The central base in the encounter explicitly has Protection. This grants
attack immunity to its composition, including its services. Other storage,
charging or manufacturing installations receive no automatic immunity.
Omitting Protection permits an optionally vulnerable configuration.

## Tick-start admission and deferred damage

All controllers observe tick n before any operation resolves. Attack,
recovery and repair share the existing one-physical-operation allowance;
one radio transmission may accompany that operation. Invalid proposals
do not consume an allowance. Multiple otherwise-valid physical proposals
from one actor all fail.

Existing move/spawn destination and resource reservations remain in force.
Tick-start blockers prevent entry even if they move or are destroyed later
that tick. Deliveries cannot fund same-tick manufacture or repair, and
spending matter cannot free delivery capacity. Recoveries reserve finite
starting wreckage matter. Oversubscribed recoveries or repairs reject all
contenders instead of choosing an actor by ID or submission order.

Admitted operations complete using their starting eligibility. Attack
visibility, range and energy eligibility do not change when a target moves.
Repair precedes new damage. Damage to each target component is accumulated
and applied after admitted operations; integrity is clamped at zero.
Consequently mutually lethal attacks both apply, and an entity can move,
operate or emit a final radio message before losing the relevant hardware.
New observations and capabilities reflect the committed damage.

Expected refusals preserve resources and RNG. Unexpected trusted failures
discard the entire candidate tick, including damage, transport, allocation,
outcomes and replacement controller memories. Accepted-input replay and
in-memory snapshots use this same specialized transition. The separate
[persistence package](PERSISTENCE.md) stores durable sessions and accepted
inputs without adding a general phase framework or another combat path.

### Mixed-action resolution

```mermaid
flowchart TD
  A[Shared tick-start filtered observations] --> B[Prepare intents and reservations]
  B --> C[Complete admitted physical operations and radio sends]
  C --> D[Apply accumulated damage]
  D --> E[Convert failed structures to wreckage]
  E --> F[Filter delivery by surviving receiver hardware]
  F --> G[Publish committed world and surviving controller memory]
```

This is the specialized combat-v1 contract, not a universal engine phase
framework. Mutually lethal admitted attacks both take effect. Losing
locomotion or a weapon alone does not cause structural loss.

```mermaid
flowchart LR
  A[Installed hardware] --> B{Integrity positive?}
  B -->|Yes| C[Operational]
  B -->|No| D[Installed but nonfunctional]
  D -->|Repair where eligible| C
  A -->|Trusted removal| E[Detached]
  D -->|Failed Structure only| F[Composition becomes wreckage]
```

The diagram is conceptual: transferable detached hardware, physical
computation and richer salvage are future directions. Current combat
does not expose a general component-removal action.

## Structural loss, messages and recovery

When Structure reaches zero, the active composition becomes nonblocking
Wreckage at the same position and identity. Old hardware is removed from
that composition; the ID is not reassigned and the allocator is unchanged.
Other components reaching zero do not destroy the entity.

The remaining cargo, storage and deposit matter becomes the wreckage's
finite matter amount. Battery charge dissipates, with its quantity recorded
in developer events. No material is created from component counts or
integrity. Zero-amount wreckage may remain; repeated recovery cannot extract
more than the remaining balance. Newly created wreckage cannot be recovered
by an action admitted before it existed.

Accounting for a closed scenario is:

- Deposit + cargo + storage + wreckage matter + matter spent on
  manufacturing and repair equals initial matter.
- Battery energy + energy spent + energy dissipated equals initial energy
  plus successful external charging input.

These are host checks, not player observations. The initial repair service
does not restore destroyed entities, detach hardware, transfer energy or
rescue a stranded unit. Richer salvage and recovery remain future work.

Structural failure retires the entity's deployment from the committed
Session. Its active local memory is discarded. Earlier trusted Session
checkpoints may retain it for debugging and continuation, but there is no
player memory-recovery or software-scanning API. Remaining controllers and
empty Sessions continue ticking. Invalid deployments naming never-existing
entities remain configuration errors.

Radio send eligibility uses operational endpoints and range at tick start.
Already-emitted pending messages survive sender destruction or radio loss.
At delivery, the receiver must still be positioned with operational radio
after that tick's damage; otherwise delivery is silently lost. Range is
not checked again. Inboxes remain recipient-only and expire after one
committed tick. A failed sender/receiver never produces an authoritative
remote-destruction notice or delivery acknowledgement.

## Protocol 5 observations

The [controller contract](CONTROLLERS.md) uses deliberate version 5, with
older versions rejected. Own `hardware` contains known installed component
conditions as `{component, integrity, maximum, functional}`. It does not
serialize arbitrary registered payloads. Capabilities, camera/radio views
and resource access follow operational hardware. Own weapon metadata gives
range, damage and energy cost.

Current camera entities may expose conditions for the five public target
components, including failed installed parts. This identifies legitimate
component targets without exposing cargo, battery charge, internal modules,
software or private memory. Camera service labels advertise recovery and
repair without remote material quantities.

Nearby `recovery: {amount}` requires operational recovery and cargo hardware.
Nearby `repair: {hardware}` requires operational repair and storage hardware
and exposes only public component conditions. These are local interaction
observations within Manhattan distance one; they work without a camera.
They do not refresh remembered remote information.

## Executable encounter

Run after [setup](DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.combat_grid
```

The example uses independent standalone controller invocations and private
memories. The host supplies scenario configuration and deployment-time
instructions; decisions consume only legitimate observations and messages.
Avoidance, incapacitation and destruction policies share starting hardware
and world conditions. Their material, energy, damage and mission outcomes
are scenario metrics, not an engine victory classification.

`guarded-deposit-v1` uses `combat-v1`, protocol 5, simulation seed 11 and
32 ticks per policy. Its fixed 9×9 terrain has floor at x=1..7, y=1..5.
The protected repair/radio base is at (1,3), the expedition starts at (3,3),
and an autonomous guard and deposit share (6,3). The guard's own policy
patrols within one cell of its instructed post and challenges observed
weapon-bearing entrants. It receives no player-state query or enemy ID.

Software is `combat-base`, `combat-expedition` and `combat-guard` version 1,
with memory schema 1. The three starting snapshots and other deployments
are identical; only expedition policy memory changes. The base starts with
six matter for repairs. The guard carries two matter; the deposit holds
finite material. Normal weapons have range two, damage one and cost two.
The expedition has three structural integrity and one-point camera/radio;
the guard has two structural integrity. Camera-known terrain and retained
contact information support navigation after sensor loss.

| Policy | Delivered | Recovered from wreckage | Extracted | Expedition energy spent | Repair matter |
| --- | ---: | ---: | ---: | ---: | ---: |
| Avoid | 0 | 0 | 0 | 1 | 0 |
| Incapacitate | 4 | 0 | 4 | 21 | 1 |
| Destroy | 4 | 2 | 2 | 17 | 2 |

Avoidance returns without hardware loss. Incapacitation disables the guard's
weapon and locomotion while leaving it structurally intact; the expedition
loses radio but completes fourteen physical actions without it, collects
material and returns for repair. The guard retains camera, radio, charging
and cargo capabilities. Destruction leaves finite wreckage; the expedition
loses camera and radio, completes thirteen physical actions without radio
and twelve without a camera, recovers material and returns for two repairs.
The surviving expedition's operational capabilities are restored at base.

A separate `guarded-deposit-lethal-v1` exposure uses a guard with damage
three and structure-first targeting; it is explicitly outside the matched
comparison. The expedition is destroyed, its deployment retires and its
remaining battery energy dissipates. Its final report describes observation
1, arrives at base at tick 3 and remains aged thirty ticks at observation 31.
The base retains that legitimate old report; it receives no destruction
notification or recovered private memory.

The executable prints damage by hardware and remaining capabilities,
expedition versus all-entity energy, dissipated energy and dated base
reports. It checks matter/energy conservation and every accepted-input
replay, including continuation from a pending-message checkpoint. Tests
also continue complete damaged Sessions with their private memories.
These are four fixed synthetic trials, three matched and one lethal.

Fixed synthetic encounters establish the interaction contracts. They do not
establish balance across generated worlds, competitive ownership, durable
recovery, gameplay enjoyment or untrusted-code isolation. Controller
processes remain trusted local software rather than a security sandbox.
