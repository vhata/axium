# Controller protocol and runtime

The runtime executes trusted local software through a filtered JSON boundary.
`axium-protocol` defines messages without importing engine or rules types.
`axium-runtime` depends only on protocol and executes a configured command.
The trusted rules adapter constructs observations and binds proposals; the
shared trusted `axium_persistence.session` coordinator composes these with
the existing kernel. The [example](../examples/controller_grid.py) delegates
to it, and [durable sessions](PERSISTENCE.md) add transactional storage.
The [server](SERVER.md) provides operational controls and explicit trusted
starter initialization. [Player management](PLAYER.md) publishes immutable
standalone software and installs it through the home base's physical service
boundary. Authoritative snapshots and registries remain trusted
implementation objects.

## Run the demonstration

After [development setup](DEVELOPMENT.md), on macOS or Linux:

```bash
uv run --no-sync python -m examples.controller_grid
```

The `controller-grid-v3` scenario runs twelve logical ticks with `grid-v3`,
terrain seed 7, simulation seed 11 and two instances of `wander` version `5`.
The terminal renders the complete world for the developer, alongside each
instance's filtered outcomes, memory and diagnostics. This render never enters
a controller request.

For the invocation at starting tick 4, the host temporarily deploys an
`intentional-failure` version `1` fixture to entity 1. Its nonzero exit produces
a diagnostic; tick 5 commits, that instance retains its memory and the other
instance continues. The host restores `wander` with the retained memory for
the next invocation. After tick 12, the example replays its recorded accepted
inputs from the initial snapshot and checks every authoritative result and
final RNG state without executing controllers. These records are in memory,
not a durable journal.

[wander.py](../examples/controllers/wander.py) is standalone Python using only
the standard library. Each invocation reads one request, chooses a direction,
writes one response and exits. It remembers its heading and eight recent own
positions, turns after rejected moves or revisits, and checks its movement
capability. It has no map, seed, other-entity data or authority imports. This
is a small wandering demonstration, not pathfinding, guaranteed exploration
or evidence of gameplay balance. Controllers can use any language capable of
the same JSON exchange; runtime tests also exercise a shell executable.

The separate [camera exploration demonstration](SENSORS.md#headless-comparison)
compares blind wandering with standalone `explore` software. Navigation and
remembered terrain live entirely in that player program.

The [resource loop](RESOURCES.md) adds standalone gathering and fabrication
programs. Their home instructions, resource selection, maps and energy
policies live in deployment configuration and private controller memory.
The [communication demonstration](COMMUNICATIONS.md#demonstration) adds
separate base and expedition programs with heartbeat loss detection and
an onboard return policy.

## Protocol version 5

Only version 5 is supported. Versions 1–4 and unknown versions are rejected,
with no negotiation, downgrade or automatic schema migration. Hosts and
controllers must agree on version 5 even for own-state-only requests.
An incompatible response is `malformed_output`: no actions, old memory
retained, and other instances continue. Snapshots require their original
ruleset version (`grid-v3`, `resource-v1`, `radio-v1` or `combat-v1`
for the current examples). Durable sessions use explicit versioned records and exact implementation
checks. The supported [world migration](UPGRADING.md) preserves protocol 5,
controller bytes and exact private memory between explicitly supported
implementations. Cross-protocol continuation and cross-version historical
action replay remain unsupported; broader compatibility work remains in
[Docket](../TODO.md#needs-triage).

The transport is UTF-8 JSON over stdin/stdout, one new subprocess per request.
The host writes one JSON object and closes stdin. The controller must write
exactly one response object to stdout and exit successfully. Whitespace and a
trailing newline are allowed; logging or a second object on stdout is invalid.
Use response diagnostics or stderr for diagnostic text.

Envelope fields are required except response `diagnostics`. Observations
require own `position` and `previous_outcomes`; `camera` is present exactly
when operational camera hardware and Position exist. Resource and radio fields below
are conditional.
Unknown fields are rejected in envelopes, observations, positions, outcomes
and proposed actions. Memory and action argument objects may contain arbitrary JSON keys;
game rules separately validate argument semantics. The Python validators in
[axium-protocol](../packages/protocol/src/axium_protocol/__init__.py) implement
this language-neutral contract; controllers need not import that package.

| Request field | Meaning |
| --- | --- |
| `protocol_version` | Integer `5`; other versions are rejected. |
| `tick` | Nonnegative logical starting tick, independent of wall time. |
| `entity_id` | Positive ID of the entity assigned by the trusted host. |
| `observation` | Own state, prior outcomes, camera, permitted resource/contact fields and recipient-only radio inbox as described below. |
| `capabilities` | Array of unique nonempty strings; the authority sorts it. `grid.move` and `grid.camera` describe movement/sensing hardware. `radio.transmit` describes operational radio hardware. `combat.attack`, `combat.recover` and `combat.repair` describe the new interaction hardware. Resource names below describe interaction hardware; only explicitly supported names are exposed. |
| `memory` | Any JSON value, initially `null` unless deployment supplies one. |

`position` is `null` or exactly `{"x": integer, "y": integer}`. It describes
the controlled entity only. Units without cameras receive no camera terrain
or entity view; resource hardware may grant the short-range contacts below.
No request includes world size, arbitrary internal components, registries,
authoritative snapshots or RNG state.

A `camera` object has exactly these fields:

| Camera field | Meaning |
| --- | --- |
| `range` | Positive interoperable integer; inclusive square radius in cells. |
| `cells` | Visible terrain, ordered by y then x, without duplicate positions. Each item is exactly `{"position":{"x":integer,"y":integer},"traversable":boolean}`. Includes the observer's traversable cell. |
| `entities` | Other visible positioned entities, ordered by unique positive ID. Required fields are `entity_id` and `position`; optional fields are `blocking: false` (omission means blocking) and nonempty sorted unique `services`, drawn from `charging`, `deposit`, `manufacturing`, `recovery`, `repair`, `storage`. Optional `hardware` reports only the five public targetable component conditions described below. No self, quantities, capacities, arbitrary components, ownership or software fields. |

Cells have nonnegative coordinates within range. Entities occupy visible
traversable cells and may share positions, including the observer's cell.
Trusted spatial validation enforces blocker occupancy. Unknown fields and
invalid cross-field combinations are rejected. Schema validation cannot establish line of sight or truth without
a world; trusted rules enforce those through [camera projection](SENSORS.md).
No camera field is allowed without `grid.camera` and own position. A camera
without Position advertises hardware presence but has no sensory view.

Resource observation fields are explicit DTOs, never serialized components:

| Observation field | Availability and shape |
| --- | --- |
| `battery` | Own Battery: exactly `{"charge":integer,"capacity":integer}`; present with `resource.charge`. |
| `cargo` | Own Cargo: exactly `{"amount":integer,"capacity":integer}`; present with `resource.deliver`. |
| `storage` | Own Storage only: exactly `{"amount":integer,"capacity":integer}`. No remote inventory is included here. |
| `nearby` | Optional ID-sorted contacts within Manhattan distance one, described below. |

Capacities are positive; balances are nonnegative and cannot exceed capacity.
All values satisfy the protocol's safe-integer bound. `resource.extract`
comes from Extractor and `resource.manufacture` from Fabricator. These names
advertise hardware eligibility; energy, proximity and capacities are validated
when an action is proposed. A depleted battery retains charging capability.

Each nearby contact has `entity_id` and `position`, plus at least one permitted
field: `deposit: {"amount":integer}` with extraction hardware,
`storage: {"amount":integer,"capacity":integer}` with cargo hardware, or
`charger: {"rate":integer}` with battery hardware. Self, duplicates, unknown
fields, negative amounts, nonpositive rates and out-of-reach coordinates are
invalid. Contacts are available without a camera but never without matching
interaction hardware. They do not update remembered distant information.

The optional `radio` observation is present exactly when own operational Radio and
Position exist. It has exactly `range` (a positive interoperable integer)
and `messages` (an array, empty when nothing is received). Each message is
exactly `{"sender": positive_integer, "sent_tick": nonnegative_integer,
"payload": JSON_value}`. The authoritative sender excludes self and occurs
at most once in a delivery tick. `sent_tick + 2` equals the request tick.
Messages follow accepted send order; neither a global index nor remote
topology or current position is exposed by the radio interface. Camera
hardware observations are independent of radio message delivery.

Payloads are at most 1024 canonical UTF-8 bytes and depth eight with root
at zero. These gameplay limits apply independently of host transport
bounds. Unknown fields, duplicate senders, self-addressed received
messages and wrong delivery ticks are invalid protocol requests. The
rules adapter decodes a fresh payload for the recipient; modifying that
JSON cannot mutate another view, message state or controller memory.
See [Communications](COMMUNICATIONS.md) for physical eligibility and
one-tick inbox retention.

Own `hardware` is an optional sorted unique list of
`{component, integrity, maximum, functional}` records. The trusted adapter
includes only explicitly known built-in keys; arbitrary registered payloads
remain private. Integrity is a nonnegative integer no greater than the
positive maximum; `functional` is exactly `integrity > 0`. Capabilities
agree with operational condition. Installed failed hardware remains visible
in this own list without retaining its capability or hardware-gated view.

Camera-entity `hardware` and nearby `repair.hardware` are restricted to
`camera`, `radio`, `structure`, `walking` and `weapon`. They describe current
legitimate observations, never remote memory or a complete component dump.
Own `weapon: {range, damage, energy_cost}` is present with `combat.attack`;
all three are positive interoperable integers.

Nearby contacts may also contain `recovery: {amount}` with operational
recovery and cargo hardware, or `repair: {hardware}` with operational repair
and storage hardware. The same Manhattan-distance-one and sorted unique-ID
rules apply. Recovery reports finite wreckage matter; repair identifies
only public hardware. Self-repair uses own condition instead of a self
contact. [Combat](COMBAT.md) specifies action eligibility and accounting.

`previous_outcomes` is an array containing only this instance's actions from
the immediately preceding committed tick. At tick 0 it is empty. Each item
has exactly these fields:

| Outcome field | Meaning |
| --- | --- |
| `index` | Nonnegative ordinal local to this instance's submitted actions, starting at zero. It is not a global action/event index. |
| `action` | Nonempty action name from that proposal. |
| `status` | `applied` or `rejected`. |
| `reason` | `null` for applied; `blocked`, `unavailable` or `invalid_action` for rejected. |

Boundaries, impassable terrain, occupied cells and competing destinations all
produce `blocked`. Controllers cannot distinguish those causes from an outcome.
Missing capabilities or position produce `unavailable`. Unknown actions, bad
arguments and multiple otherwise-valid actions within one allowance produce
`invalid_action`.
Unknown future internal rejection reasons map to `unavailable`; arbitrary
trusted event details never pass through. No events from other entities are
included. A failed controller proposes nothing and receives no action outcomes
for that tick. Runtime diagnostics are host records, not these gameplay events.

| Response field | Meaning |
| --- | --- |
| `protocol_version` | Integer `5`. |
| `actions` | Ordered array of proposals, possibly empty. |
| `memory` | Complete replacement JSON value, not a patch. |
| `diagnostics` | Optional array of strings for the host; no gameplay effect. |

Each proposal is exactly `{"action": nonempty_string, "arguments": object}`.
The explicit adapter supports these argument objects:

| Action | Exactly required argument keys |
| --- | --- |
| `move` | Integer `dx`, `dy`; one orthogonal step |
| `extract` | Positive integer `target` |
| `deliver` | Positive integers `target`, `amount` |
| `charge` | Positive integer `target` |
| `manufacture` | Integer `dx`, `dy`; adjacent spawn from the acting fabricator |
| `transmit` | Positive integer `recipient`, bounded JSON `payload` |
| `attack` | Positive integer `target`, string `component` from currently visible public hardware |
| `recover` | Positive integers `target`, `amount` |
| `repair` | Positive integer `target`, string public `component` |

The grid-only registry permits movement only; `resource-v1` permits the
resource actions, `radio-v1` adds `transmit`, and `combat-v1` adds attack,
recovery and repair. Rules validate semantics,
energy, hardware, proximity and simultaneous
claims as specified in [Resources](RESOURCES.md). Remote, absent, self or
unsuitable resource targets produce the same coarse `unavailable` outcome.

A locally valid `transmit` consumes its own allowance alongside one
physical action. Its `applied` outcome means local send acceptance, never
recipient delivery. Missing, self, unequipped, unpositioned and out-of-range
recipients silently lose the transmission with the same sender outcome.
Thus an address probe cannot test hidden remote existence or hardware.
Too many locally valid sends produce `invalid_action`; malformed radio
payloads also become ordinary action rejections. A player-supplied `sender`
argument is invalid and cannot override deployment binding.

Unknown action names and bad arguments are structurally valid proposals and
become normal rejected action outcomes. They do not invalidate an otherwise valid response. An actor or
entity identity field in an envelope/proposal is a malformed response;
embedding one in move arguments makes that move invalid. Neither can redirect
an action. The host always supplies the actor from the deployment.

For example, this request permits only an own-state decision:

```json
{"protocol_version":5,"tick":0,"entity_id":1,"observation":{"position":{"x":2,"y":2},"previous_outcomes":[]},"capabilities":["grid.move"],"memory":null}
```

A response proposes eastward movement and remembers a heading:

```json
{"protocol_version":5,"actions":[{"action":"move","arguments":{"dx":1,"dy":0}}],"memory":{"heading":0},"diagnostics":[]}
```

JSON booleans are not integers. Integers must lie within
`[-9007199254740991, 9007199254740991]`, floats must be finite, and strings must
contain valid Unicode without unpaired surrogates. Duplicate object keys,
NaN/Infinity, non-UTF-8 input and trailing values are invalid. Object keys must
be strings. Maximum JSON nesting depth is 64, with root depth zero. These are
interoperability and parser bounds, not controller source-size restrictions.
Byte limits are a separate runtime concern. Encoders use sorted object keys;
array order is preserved. This encoding is not a durable journal or a
cross-language state-hashing standard.

## Managed publishing and local deployment

The authenticated [player workflow](PLAYER.md) publishes a trusted standalone
Python script with an identity, version and memory-schema label. The server
checks its syntax without executing it and retains its exact bytes in the
persistent artifact directory. Each catalog identity/version pair binds one
content hash and memory-schema label, including after its deployments are
removed or retired. Republishing different content under that pair is a
conflict. Publishing alone neither installs the program nor changes a
controller's active deployment.

Managed execution uses the supported Python interpreter with `-I -S` and a
verified artifact file. Ordinary restarts keep that file and its identity;
editing a working source file cannot silently update deployed software.
The durable Store also verifies executable/script pins before continuation.
The explicit upgrade path retains original bindings and adds verified new
absolute paths; it never silently selects a different script version or
transforms memory. Its initial runtime policy requires the same Python build
and executable bytes. An unsupported deployment causes migration to fail.
This support covers standalone scripts, not arbitrary dependency/resource
closures or a hermetic runtime. Protocol 5 remains language-neutral; the
managed artifact format does not change its wire messages.

The initial deployment service operates at the original home base. An
eligible target must meet all of these conditions at the serialized command
boundary:

- It belongs to the initialized civilization: an original owned entity or
  an entity manufactured by the home base in verified committed history.
- It is the home entity itself or appears in the home base's current camera
  view. Remembered sightings and radio reports do not establish visibility.
- It and the home have positions, at Manhattan distance at most one. This
  includes the home and co-located entities, but excludes diagonal neighbors.
- It is not wreckage. If it has Structure, that component must be functional;
  absence of Structure does not make an otherwise eligible entity unavailable.

The target list exposes only these currently eligible entities and their
installed software labels. It is not a global ownership or deployment-health
query. Radio contact, a known address, or past deployment success cannot
permit remote installation. Radio loss does not stop deployed software.
An expedition must return to this local service boundary before a new
installation request can succeed; wider installation mechanisms remain
future gameplay work.

Install, replace and remove are explicit management requests. Every request
selects `memory_mode`: `reset` starts the installed program with supplied
initial JSON memory, or `null` when omitted; `retain` is allowed only for a
replacement whose old and new catalog entries name the same memory schema.
Matching labels express the player's compatibility claim, not an automatic
migration or proof that arbitrary programs interpret memory identically.
Removal uses `reset` and discards the active deployment's memory. The API
never reveals that memory to perform a retention request.

The owner serializes deployment changes with ticking and commits them without
advancing logical time or invoking a controller. A successful response follows
the durable commit; the next logical tick uses the committed deployment.
World state, pending/received messages and previous outcomes remain unchanged.
Operation IDs and [durable receipts](PERSISTENCE.md#deployment-commits-and-retry-receipts)
make a successful retry return its original result rather than reset memory
again. Installation records describe acknowledged intentions, not current
remote existence, hardware condition or private observations.

The player's observation endpoint exposes only the current committed home
view through the existing rules adapter, without private controller memory.
With operational home radio it includes only the home's currently received
inbox. Messages retain their one-committed-tick lifetime; reading does not
archive them. Remote unit observations, remote memories and historical player
replay are not provided by this interface.

## Deployments and execution

Trusted host code creates `Software(identity, version, command)` and a
`Deployment(entity_id, software, memory_json="null")`. Identity and version
are explicit caller-provided provenance labels in this lower-level model.
The durable entry point additionally pins supported standalone Python
executable/script artifacts and refuses missing or changed software; see
[durable software identity](PERSISTENCE.md#software-identity-and-restart).
The server catalog imposes the stronger managed-publication binding described
above. Commands are argv tuples, executed without a shell; use absolute paths
for scripts and non-system executables. Updating software is an explicit new
deployment value. At this trusted construction boundary, memory defaults to
`null` unless the caller supplies a value; player requests use the explicit
retain/reset policy above.

Memory is stored as validated canonical JSON text in each immutable deployment
and decoded afresh per invocation. Two entities can run the same Software and
still have independent memories. The coordinator rejects duplicate deployments
or missing entities before invoking any controller.

`execute` returns an `Invocation` containing proposed actions, a provisional
replacement deployment, structured diagnostics and a success flag. It never
changes a simulation or an existing deployment. Defaults in `ExecutionLimits`:

| Limit | Default |
| --- | --- |
| Invocation deadline | 1 second |
| Request | 1 MiB |
| stdout | 1 MiB |
| stderr | 64 KiB |

The deadline covers writing stdin, concurrently draining bounded stdout and
stderr, and waiting for exit. A controller that never reads stdin or closes
its pipes but continues running still times out. The runtime uses a monotonic
host clock; this never advances simulation time. Instances currently execute
sequentially, so a tick may take roughly the sum of their deadlines. The live
[server scheduler](SERVER.md#lifecycle-and-scheduler-policy) skips missed
opportunities and never catches up world time after downtime.

`request_limit`, `deadline_exceeded`, `output_limit`, `launch_failed`, `crashed`
and `malformed_output` are invocation failures: no proposed actions, old memory
retained. Nonzero exit discards even a valid response. Bounded stderr is a
`stderr` diagnostic; response messages become `controller_message` diagnostics.
These records may contain external text and must be escaped when rendered.
Invalid trusted configuration/requests and unexpected host or rule errors
raise instead of disguising programming errors as controller failures.

Each invocation uses a disposable working directory, an environment containing
only the system default PATH, and a new POSIX process group. Cleanup kills the
group on both failure and direct-child completion, closes pipes and reaps the
direct child. This is best-effort cleanup on macOS/Linux. Windows is unsupported.
Process creation and uninterruptible OS cleanup cannot have a hard deadline.

**This is not a security sandbox.** Only deploy trusted local code. The process
still runs as the host user: files, network, CPU/memory and descendants that
escape its process group are not isolated. A minimal environment and filtered
JSON reduce accidental sharing; they do not prevent
a malicious process from accessing the machine. The example and managed scripts use Python
`-I -S`, but this does not change that trust model. Only publish software the
operator trusts. HTTP authentication and service-container packaging do not
provide separate controller isolation or security certification.

## Authority, ordering and commit semantics

The pure `axium_rules.controller` adapter depends on protocol plus existing
rules/engine contracts. It supports the exact grid, resource, radio and combat action sets
and their approved projections, requiring an explicit conversion before
another action can become controller-callable. Merely registering a trusted
definition never grants protocol access. Public capabilities are selected explicitly rather than copied
from the registry; camera views depend on operational typed hardware.
Production scheduling and serialized player deployment management belong
to the outer [server](SERVER.md), without changing the controller protocol.
The shared session module stages a single tick without storage I/O; the
SQLite owner adds [durable publication](PERSISTENCE.md#transaction-boundary).

The coordinator builds all observations from tick n, invokes deployments by
ascending entity ID, preserves each response's action order, then prepares one
batch for tick n + 1. Resource admission allows one otherwise-valid physical
action per actor, shares move/spawn destination competition and reserves
starting matter
and storage capacity. Incoming transfers or later-created entities cannot
enable actions already rejected at preparation. [Movement admission](SPATIAL.md)
rejects all destination contenders; tick-start blocking occupants prevent swaps and
entry into cells vacated during this tick, and multiple otherwise-valid moves
from one actor all fail. Invocation order grants no movement initiative.
Radio admission independently allows one transmission per actor. Endpoint
positions/ranges use the send-start world, so later movement cannot enable
or cancel delivery. A send proposed at n becomes pending at committed n+1
and received at n+2, then expires at n+3. Send acceptance and heartbeat
replies are different facts; only player software decides that contact
has been lost. Pending transport progresses even with empty action batches
or a failed controller invocation. In combat-v1, attacks and repair retain
starting eligibility, then aggregate damage applies after admitted operations.
An emitted send survives sender destruction; a received message additionally
requires surviving positioned receiver radio after damage.

| Result | Memory at the next committed tick |
| --- | --- |
| Entity becomes wreckage | Retire deployment and discard its active memory, regardless of its final response. |
| Valid response, applied actions, surviving entity | Commit replacement memory. |
| Valid response, rejected or empty actions | Commit replacement memory. |
| Controller invocation failure | Retain that instance's previous memory; other controllers proceed. |
| Trusted rules or projection fail the whole tick | Retain all previous memories, world/RNG state, pending/received messages and previous outcomes. |

`advance` runs a candidate Simulation restored from the starting snapshot and
returns a replacement immutable Session only after resolution and next-view
projection succeed. The caller publishes that Session as one value. Snapshots
share immutable world values rather than copying the map. Controller filesystem
or network side effects cannot be rolled back, and retrying a failed tick may
execute software again.

A Session contains the engine snapshot (including pending and received radio
messages), active deployments with software versions and
memories, and previous internal events needed to rebuild filtered outcomes.
It supports trusted in-memory continuation with the same implementation.
The persistence package serializes complete checkpoints, per-tick
continuation values and non-ticking management records for recovery across
processes.
The demonstration returns prepared inputs so tests can replay world state and
events without invoking controllers. Arbitrary software, scheduling and timeouts
may be nondeterministic: deterministic simulation replay uses recorded accepted
inputs, never an assumption that controller reexecution reproduces them. Replay
of later memory updates additionally needs recorded responses; a Session
checkpoint restores memory for continuation at that point. Runtime diagnostics
need separate host records, since responses omit crashes, timeouts and stderr.
The [persistence contract](PERSISTENCE.md) defines durable checkpoints,
compact accepted-input records, invocation diagnostics, artifact pins and
transactional restart behavior. It never reruns controllers to recover
committed memory. Cross-version compatibility and broader artifact packaging
remain deferred in [TODO](../TODO.md#needs-triage). Production lifecycle
management is provided by the server without changing controller semantics.
