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
reports presence, not connectivity. Position is required to transmit or
receive; a positionless Radio still advertises its installed capability.
Radio has no energy cost in this initial ruleset, including at zero
battery charge. Damage and disabled hardware are future mechanics.

`transmit(recipient, payload)` addresses one distinct world-local entity
ID. There is no directory, broadcast, neighbor discovery, global mailbox,
network graph or connected-to-base flag. Controllers learn addresses
through legitimate observations, received messages or initial deployment
instructions. IDs retain the existing allocation-sequence limitation
recorded in [TODO](../TODO.md); radio does not expose allocation counters.

Both sender and recipient must have Position and Radio at the send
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
moving into range does not rescue an ineligible send. An entity created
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
each deployment's private memory for continuation. This is in-memory
recovery under the same implementation, not durable or cross-version
storage. The radio transition is a small ruleset-specific operation; it
does not introduce a general scheduler or gameplay phase framework.

## Controller boundary

[Protocol version 4](CONTROLLERS.md) exposes own radio range and only that
entity's received messages. Each message has authoritative `sender`,
`sent_tick` and a fresh decoded `payload`. Player-supplied payload data is
untrusted application content: an embedded sender or telemetry claim is
not an authority field. The action has no sender argument; the host binds
its actor from the deployment. Other entities' radios, ranges, inboxes,
positions and memories are not added to observations.

The base must timestamp received telemetry and distinguish the report's
observation time from reception time and present time. Even a newly
received report describes an earlier state. Losing contact cannot stop
deployed controllers from running. Heartbeat thresholds, acknowledgements,
fallback navigation and retaining reports are independent player policies.

Deployment remains an explicit trusted local operation. There is no
radio-carried software installation, remote management endpoint or remote
update mechanism. Manufacturing retains its existing recipe without a
radio; scenario setup can compose radio-equipped entities directly.

## Demonstration

Run the communicating expedition after [setup](DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.communication_grid
```

The demonstration's versioned configuration, measured comparison and
player policy details are recorded with its implementation. Developer
world/network diagnostics are separate from the base's message-derived
last-known telemetry. Neither panel supplies information back to a
controller.
