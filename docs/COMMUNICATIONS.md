# Radio and disconnected autonomy

`axium_rules.radio` composes the resource rules with direct addressed
radio in `radio-v1`. The engine has no communications knowledge. Radio
is simulated hardware; controller processes cannot use host networking,
shared files or another controller's memory as legitimate gameplay APIs.
The trusted local runtime is still not a security sandbox.

## Hardware and addressing

`RADIO` holds `Radio(range)` and grants `radio.transmit`. Range must be an
integer from 1 through 9007199254740991. Booleans, fractions, infinities,
NaN and values outside that interval are invalid. Hardware discovery
reports operational availability, not connectivity. Position is required to transmit or
receive; a positionless Radio still advertises its installed capability.
Radio has no energy cost in this ruleset, including at zero battery
charge. A failed installed radio grants no transmission or inbox view;
its controller still executes locally. [Combat](COMBAT.md) defines damage
and additional receiver-survival checks.

`transmit(recipient, payload)` addresses one distinct world-local entity
ID. There is no directory, broadcast, neighbor discovery, global mailbox,
network graph or connected-to-base flag. Controllers learn addresses
through legitimate observations, received messages or initial deployment
instructions. IDs retain the existing allocation-sequence limitation
recorded in [TODO](../TODO.md); radio does not expose allocation counters.

Both sender and recipient must have Position and operational Radio at the send
tick's start. Delivery eligibility requires:

```text
max(abs(sender.x - recipient.x), abs(sender.y - recipient.y))
    <= min(sender.range, recipient.range)
```

Range includes its boundary and permits co-located entities. Terrain and
other entities do not interfere. There is no routing or probabilistic
failure. A receiver need not currently have deployed software; eligible
messages still expire normally if no controller consumes their view.

## Transmission and physical actions

The radio ruleset grants one transmission allowance separate from the
existing one-physical-action allowance. Move, extract, deliver, charge and
manufacture retain the [resource admission rules](RESOURCES.md): starting
balances and capacity, shared movement/spawn contention, and tick-start
blocking occupancy. Radio cannot fund, reorder or otherwise enable them.

Within each allowance, multiple otherwise-valid candidates all fail.
Malformed or locally unavailable proposals do not consume an allowance.
For example, one valid move and one valid transmission can both apply;
two valid transmissions fail while that move can still succeed. Two
valid physical actions fail while one transmission can still proceed.

Recipient eligibility is evaluated using the send tick's starting world,
regardless of where either endpoint moves during that tick or while the
message is pending. Moving out of range does not cancel an eligible send;
moving into range does not rescue an ineligible send. In combat-v1, already-emitted
messages survive sender loss, while delivery requires a positioned receiver
with operational radio after damage; failed receivers silently lose delivery. An entity created
later in the tick cannot receive an earlier addressed transmission.

An `applied` transmission outcome confirms only local acceptance. Unknown,
self, unpositioned, unequipped and out-of-range recipients all cause silent
loss. No delivery acknowledgement or failure reason comes from the engine.
These cases consume the same transmission allowance, so changing a target
cannot expose hidden existence through batch admission. Invalid arguments
or exceeding the allowance yield `invalid_action`; missing own hardware
or position yields `unavailable`. Player software can implement replies
and acknowledgements, but silence alone does not identify its cause.

## Payloads, time and retention

Payloads are JSON values, including scalars, arrays and objects, with the
protocol's finite-number, interoperable-integer and Unicode requirements.
The maximum is 1024 bytes of canonical UTF-8 JSON, with a maximum nesting
depth of eight (root depth zero). This bounds each gameplay transmission;
the runtime's separate request/output limits protect the real host.

| Logical state | Message state |
| --- | --- |
| Observation n | Sender proposes a transmission; nobody can receive it yet. |
| Committed n+1 | The locally accepted send is resolved; an eligible message is pending. |
| Committed n+2 | The pending message becomes recipient-visible. |
| Committed n+3 | That received message expires. |

Eligible sends follow accepted proposal order. The coordinator submits
actors in ID order and retains each response's action order. There are no
global sequence numbers in player views and no engine retries or duplicate
delivery. Repeating a send on a later tick creates a distinct transmission;
application sequence numbers and deduplication belong to player software.

Inbox retention is one committed tick, including when the recipient's
controller fails or is absent. This is a lossy radio interface, not durable
mail. A failed trusted tick publishes nothing: pending/received messages,
world, RNG, previous outcomes and all controller memories stay at the
previous committed state. Retrying that tick therefore does not duplicate
committed delivery. Empty ticks still progress and expire radio messages.

Immutable pending and received tuples reside in authoritative world state.
Snapshots preserve both, and accepted-input replay reproduces transport
without rerunning controllers. A Session checkpoint additionally preserves
each deployment's private memory for continuation. The separate
[persistence package](PERSISTENCE.md) commits this same state atomically
with the tick and verifies it during process restart. Cross-version
compatibility is not implied. The radio transition is a small ruleset-specific operation; it
does not introduce a general scheduler or gameplay phase framework.

### Message lifetime at a glance

```mermaid
flowchart LR
  A["Observation n: propose send"] --> B["Commit n+1: pending"]
  B --> C["Commit n+2: recipient inbox"]
  C --> D["Commit n+3: expired"]
```

Eligibility uses send-start geometry; combat adds the surviving receiver
check at delivery. A locally accepted send is not a delivery acknowledgement.
See [Combat](COMBAT.md) for damage semantics.

### Why disconnected autonomy matters

```mermaid
flowchart TD
  A[Base exchanges reports with expedition] --> B[Expedition leaves physical radio reach]
  B --> C[Base ages last known report]
  B --> D[Onboard software misses heartbeats]
  D --> E[Wait for contact]
  D --> F[Return using remembered terrain]
  E --> G[Operational deadlock if moving is needed to reconnect]
  F --> H[Physical reach restored]
  H --> I[Delayed messages restore knowledge]
```

This is a conceptual rendering of the matched experiment below, not
authoritative connectivity supplied to controllers. The waiting unit is
still powered and able to move. Its failure is a software policy failure,
not an engine-imposed defeat.

## Controller boundary

[Protocol version 5](CONTROLLERS.md) exposes own radio range and only that
entity's received messages. Each message has authoritative `sender`,
`sent_tick` and a fresh decoded `payload`. Player-supplied payload data is
untrusted application content: an embedded sender or telemetry claim is
not an authority field. The action has no sender argument; the host binds
its actor from the deployment. The radio interface adds no remote ranges, inboxes, positions or memories.
A current camera view may independently identify public radio condition
under the [combat observation policy](COMBAT.md#protocol-5-observations).

The base must timestamp received telemetry and distinguish the report's
observation time from reception time and present time. Even a newly
received report describes an earlier state. Losing contact cannot stop
deployed controllers from running. Heartbeat thresholds, acknowledgements,
fallback navigation and retaining reports are independent player policies.

## Player management boundary

The authenticated [player interface](PLAYER.md) exposes the current committed
home-base observation through the same rules adapter. If the home has
operational positioned Radio, that view includes only its currently received
messages. It does not expose another entity's inbox, pending/undelivered
messages, remote private observations or controller memory. A payload's
telemetry remains a dated claim by player software, not a live authority
query about its sender.

HTTP observation reads neither consume messages nor extend their lifetime.
The same inbox can be read while its committed tick remains current, then
expires on the next successful logical tick even if no player read it.
There is no message-history endpoint or automatic player-visible archive.
A controller may retain reports in its own private memory, but management
does not provide a convenience read of that memory. Historical projections
remain separate 0.9d work.

The server can publish immutable trusted standalone software, but publication
does not install it remotely. [Deployment eligibility](CONTROLLERS.md#managed-publishing-and-local-deployment)
is restricted to the home itself and currently home-camera-visible owned
entities within Manhattan distance one. Ownership comes from initialization
or verified home manufacturing, and targets must not be wreckage; installed
Structure must be functional when present. A remembered address, telemetry
report or working radio link does not expand this physical service reach.
There is no radio-carried software installation or remote in-game update
mechanism. Manufacturing retains its existing recipe without a radio;
scenario setup can compose radio-equipped entities directly.

Deployment activation commits at the current logical tick and leaves pending
and received transport untouched. It does not deliver a message early or
refresh an inbox. Explicit memory reset can discard a controller's retained
reports; retaining memory requires matching declared memory-schema labels.
The deployed program continues to make its own communication and fallback
decisions using only legitimate observations and private memory.

## Demonstration

Run the communicating expedition after [setup](DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.communication_grid
```

`communication-expedition-v1` uses `radio-v1`, protocol 5, simulation seed
11 and two independent 40-tick trials on the same fixed 15x15 map. There
is no terrain-seed selection: floor occupies `(1, 7)` through `(12, 7)`.
The base at `(1, 7)` has radio range three, storage capacity 40 starting
empty, and charging rate six. The expedition starts there with radio
range three, camera range two, 24 energy and empty capacity-four cargo.
Deposits at `(4, 7)` and `(11, 7)` hold one and 30 matter respectively.
The base has no camera. Software is `base` version 2 and `expedition`
version 2, with memory schema 1. Only the expedition's fallback selector
differs between trials; the engine, mission, resources and hardware match.

The base knows the expedition's initial address and sends a heartbeat
with gathering instructions. It retains reports only from that known
sender, records both observation and reception ticks, and marks a report
missing when its observation age exceeds six ticks. Its return instruction
after receiving cargo uses its own local storage. It never queries the
expedition's true state, radio reach or memory.

The expedition uses camera observations and resource contacts to gather
and build its own map. It retains discovered deposit locations, last-seen
times and separately dated quantities; camera sightings do not refresh an
old quantity. Both policies reserve a known route to charging reach plus
two energy, and remember the latest authenticated base heartbeat's send
tick. A gap exceeding six ticks is the software's suspicion of loss,
not an authoritative network condition.

The resilient policy then latches a return decision, navigating observed
floor with current occupancy, cargo and energy checks. A delayed gathering
heartbeat cannot cancel that return. The comparison policy waits where
it is and continues attempting contact. Reports rotate retained deposit
discoveries so information learned beyond radio range can reach home
after reconnection. Neither policy can inspect a remote peer's live state.

| 40-tick result | Resilient return | Wait for contact |
| --- | --- | --- |
| Matter delivered | 2 | 0 |
| Energy spent | 21 | 13 |
| Tick-start positions outside range | 12 | 32 |
| Physical actions while software suspects loss | 8 | 0 |
| First missing base report / onboard loss detection | 14 / 14 | 14 / 14 |
| Software-observed reconnections | 1 | 0 |
| Final cargo / energy | 0 / 24 | 2 / 12 |
| Final onboard mode | complete | wait_contact |

The timeline demonstrates distinct physical and information states:

1. At observation tick 2, initial instructions and telemetry arrive.
2. At tick 8, the unit is outside physical coverage with gathered cargo.
3. At tick 14, both programs independently detect missing messages. The
   resilient expedition is at x=10 with two matter and turns home using
   its onboard map. Its physical actions keep advancing the world while
   the base's report remains stale.
4. At tick 20, it is physically back in range at x=4, but the base still
   holds the tick-7 report, now age 13. Restored reach is not immediate
   knowledge of reconnection.
5. At tick 22, messages restore software-observed contact; the unit is at
   x=2 and delivers. At tick 23 its onboard mode becomes complete, and it
   recharges and continues reporting.

The final base panel comes from the decision at observation 39, while the
developer world snapshot has committed tick 40. Its most recent report
describes tick 37, received at 39, age two. It can include the distant
deposit's retained amount 29 measured at tick 14 and last seen at tick 15;
that quantity is explicitly old, even in a freshly received report.
The wait policy's unit remains alive and powered with cargo. Its failure
is an operational deadlock caused by waiting for contact it cannot regain
without moving, not destruction or energy exhaustion. Its final energy
is 12: 24 initially, minus 13 spent, plus one charged at tick 4.

Developer world/network diagnostics are labelled separately from the
base's message-derived last-known telemetry. They are measured after
controller execution and never supplied to either program. Every trial
checks matter/energy accounting and replays accepted inputs from the
initial state and a pending-message checkpoint without executing software.
Tests also resume complete Sessions, preserving private memories.

These two local synthetic trials demonstrate one policy trade-off, not
general superiority or gameplay balance. Fixed six-tick timeouts are
suitable for this one-expedition example; a larger round-robin roster
needs coordinated heartbeat periods. The return route can become blocked,
and a unit without a known clear path or sufficient energy can still fail.
Aggregate receive limits, fleet scheduling, dynamic routes and protocol
migration remain [queued concerns](../TODO.md).
