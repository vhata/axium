# Controller protocol and runtime

Increment 0.4 executes trusted local software through a filtered JSON boundary.
`axium-protocol` defines messages without importing engine or rules types.
`axium-runtime` depends only on protocol and executes a configured command.
The trusted rules adapter constructs observations and binds proposals; the
[example coordinator](../examples/controller_grid.py) composes these with the
existing kernel. There is no server, deployment endpoint or public management
API yet. Authoritative snapshots and registries remain trusted implementation
objects.

## Run the demonstration

After [development setup](DEVELOPMENT.md), on macOS or Linux:

```bash
uv run --no-sync python -m examples.controller_grid
```

The `controller-grid-v1` scenario runs twelve logical ticks with `grid-v1`,
terrain seed 7, simulation seed 11 and two instances of `wander` version `1`.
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

## Protocol version 1

The transport is UTF-8 JSON over stdin/stdout, one new subprocess per request.
The host writes one JSON object and closes stdin. The controller must write
exactly one response object to stdout and exit successfully. Whitespace and a
trailing newline are allowed; logging or a second object on stdout is invalid.
Use response diagnostics or stderr for diagnostic text.

All fields below are required except response `diagnostics`. Unknown fields
are rejected in the envelopes, observations, positions, outcomes and proposed
actions. Memory and action argument objects may contain arbitrary JSON keys;
game rules separately validate argument semantics. The Python validators in
[axium-protocol](../packages/protocol/src/axium_protocol/__init__.py) implement
this language-neutral contract; controllers need not import that package.

| Request field | Meaning |
| --- | --- |
| `protocol_version` | Integer `1`; other versions are rejected. |
| `tick` | Nonnegative logical starting tick, independent of wall time. |
| `entity_id` | Positive ID of the entity assigned by the trusted host. |
| `observation` | Object containing `position` and `previous_outcomes` only. |
| `capabilities` | Array of unique nonempty strings; the authority sorts it. Currently `grid.move` comes from Walking. |
| `memory` | Any JSON value, initially `null` unless deployment supplies one. |

`position` is `null` or exactly `{"x": integer, "y": integer}`. It describes
the controlled entity only. No terrain, map size, other entities, internal
components, registry, authoritative snapshot or RNG is included.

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
movement arguments and multiple otherwise-valid moves produce `invalid_action`.
Unknown future internal rejection reasons map to `unavailable`; arbitrary
trusted event details never pass through. No events from other entities are
included. A failed controller proposes nothing and receives no action outcomes
for that tick. Runtime diagnostics are host records, not these gameplay events.

| Response field | Meaning |
| --- | --- |
| `protocol_version` | Integer `1`. |
| `actions` | Ordered array of proposals, possibly empty. |
| `memory` | Complete replacement JSON value, not a patch. |
| `diagnostics` | Optional array of strings for the host; no gameplay effect. |

Each proposal is exactly `{"action": nonempty_string, "arguments": object}`.
The current adapter accepts `move` with exactly integer `dx` and `dy`; the
rules require `abs(dx) + abs(dy) == 1`. Unknown action names and bad movement
arguments are structurally valid proposals and become normal rejected action
outcomes. They do not invalidate an otherwise valid response. An actor or
entity identity field in an envelope/proposal is a malformed response;
embedding one in move arguments makes that move invalid. Neither can redirect
an action. The host always supplies the actor from the deployment.

For example, this request permits only an own-state decision:

```json
{"protocol_version":1,"tick":0,"entity_id":1,"observation":{"position":{"x":2,"y":2},"previous_outcomes":[]},"capabilities":["grid.move"],"memory":null}
```

A response proposes eastward movement and remembers a heading:

```json
{"protocol_version":1,"actions":[{"action":"move","arguments":{"dx":1,"dy":0}}],"memory":{"heading":0},"diagnostics":[]}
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

## Deployments and execution

Trusted host code creates `Software(identity, version, command)` and a
`Deployment(entity_id, software, memory_json="null")`. Identity and version
are explicit caller-provided provenance labels, not content hashes or verified
builds. Commands are argv tuples, executed without a shell; use absolute paths
for scripts and non-system executables. Updating software is an explicit new
deployment value. Memory is reset unless the caller explicitly supplies the
old memory. There is no remote deployment or ownership/authentication service.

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
sequentially, so a tick may take roughly the sum of their deadlines. There is
no live scheduler or wall-clock catch-up policy.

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
a malicious process from accessing the machine. The example uses Python
`-I -S`, but this does not change that trust model. No arbitrary remote code,
container isolation or security certification is implemented.

## Authority, ordering and commit semantics

The pure `axium_rules.controller` adapter depends on protocol plus existing
rules/engine contracts. It exposes only the current movement registry and
requires an explicit conversion before another registered action can become
controller-callable. Merely registering a trusted definition never grants
protocol access. Production orchestration still belongs to the future server;
this increment keeps it in a small trusted executable example.

The coordinator builds all observations from tick n, invokes deployments by
ascending entity ID, preserves each response's action order, then prepares one
batch for tick n + 1. Existing [movement admission](SPATIAL.md) is unchanged:
all destination contenders lose, tick-start occupied cells block swaps and
entry into cells vacated during this tick, and multiple otherwise-valid moves
from one actor all fail. Invocation order grants no movement initiative.

| Result | Memory at the next committed tick |
| --- | --- |
| Valid response, applied actions | Commit replacement memory. |
| Valid response, rejected or empty actions | Commit replacement memory. |
| Controller invocation failure | Retain that instance's previous memory; other controllers proceed. |
| Trusted rules or projection fail the whole tick | Retain all previous memories, world/RNG state and previous outcomes. |

`advance` runs a candidate Simulation restored from the starting snapshot and
returns a replacement immutable Session only after resolution and next-view
projection succeed. The caller publishes that Session as one value. Snapshots
share immutable world values rather than copying the map. Controller filesystem
or network side effects cannot be rolled back, and retrying a failed tick may
execute software again.

A Session contains the engine snapshot, deployments with software versions and
memories, and previous internal events needed to rebuild filtered outcomes.
It supports trusted in-memory continuation with the same implementation.
The demonstration returns prepared inputs so tests can replay world state and
events without invoking controllers. Arbitrary software, scheduling and timeouts
may be nondeterministic: deterministic simulation replay uses recorded accepted
inputs, never an assumption that controller reexecution reproduces them. Replay
of later memory updates additionally needs recorded responses; a Session
checkpoint restores memory for continuation at that point. Runtime diagnostics
need separate host records, since responses omit crashes, timeouts and stderr.
Durable records, cross-version compatibility, content-hash verification and
recovery across host crashes remain undefined.

The deferred [controller continuation records](../TODO.md#needs-triage) task
captures the recovery, diagnostic and provenance questions for persistence work.
