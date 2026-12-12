# Runtime internals

This page is for contributors changing how Axium runs controllers. It
covers the two packages that carry a request to a controller process and
bring a response back, the trusted code that builds observations and
resolves a tick around them, and where each limit is defined. What a
controller author sees is described in
[Controller protocol](CONTROLLERS.md); read that first.

## The pieces

Four modules take part in a tick. The first two know nothing about the
game.

| Module | Role | Depends on |
| --- | --- | --- |
| [`axium_protocol`](../packages/protocol/src/axium_protocol/__init__.py) | The request and response types, strict JSON decoding and encoding, and validation of every field. Standard library only. | Nothing |
| [`axium_runtime`](../packages/runtime/src/axium_runtime/runtime.py) | Starts one controller process, exchanges one request and one response within byte and time limits, and reports what happened. | `axium_protocol` |
| [`axium_rules.controller`](../packages/rules/src/axium_rules/controller.py) | The adapter between game state and the protocol. Builds each observation and capability list from the world, and turns proposed actions into rule intents bound to the deployment's entity. | Engine, rules, `axium_protocol` |
| [`axium_persistence.session`](../packages/persistence/src/axium_persistence/session.py) | Stages one tick: observe, run every controller, resolve the actions, and return the next state. No storage I/O. | All of the above |

The runtime never receives world state. It is handed an observation that
the adapter has already filtered, so nothing in the runtime or protocol
packages can leak state a controller should not see.

The [durable store](PERSISTENCE.md) wraps the same `advance` function in
a SQLite transaction, and the [server](SERVER.md) calls the store on a
schedule. The example programs under `examples/` call `advance` directly.
The demos and the server share this one tick path.

## How a tick runs controllers

[`advance(session, registry)`](../packages/persistence/src/axium_persistence/session.py)
does the following.

1. Restores a candidate simulation from the session's snapshot. The
   session passed in is never modified.
2. Sorts deployments by entity ID and rejects duplicates. A deployment
   whose entity does not exist raises. A deployment whose entity has
   become wreckage is skipped.
3. Builds every observation and capability list from the same starting
   world, before any controller runs.
4. Calls `execute` for each deployment in entity ID order. Controllers run
   one after another, so a tick can take up to the sum of their
   deadlines.
5. Binds each response's actions to its deployment's entity and passes
   all of them to the registry's `prepare` as one batch. Preparation
   validates each action against the starting world and then applies the
   batch rules: one physical action and one transmission per actor, and
   contested cells and oversubscribed resources rejected for every
   contender. Invocation order gives no priority.
6. Steps the candidate simulation with the prepared batch.
7. Drops deployments whose entity was destroyed during the tick, then
   builds the next observation for each survivor to check that it
   validates.
8. Returns a `Turn` holding the replacement `Session`, the tick result,
   the prepared inputs and every invocation with its diagnostics.

If a rule or a projection raises anywhere in this sequence, no `Turn` is
returned and the caller still holds the old session: world, RNG state,
pending and received radio messages, memories and previous outcomes are
all unchanged. Side effects a controller had outside its process, such as
files or network calls, cannot be undone, and a retried tick runs the
controllers again.

### What happens to memory

| Result of the tick | Memory in the next session |
| --- | --- |
| Valid response, whatever happened to its actions | The response's memory. |
| Controller run failed | That deployment's previous memory. Other deployments proceed. |
| Entity became wreckage | The deployment is retired and its memory dropped, whatever it responded. |
| A rule or projection raised | Every previous memory, with the rest of the old session. |

### Outcome projection

Rules reject actions with specific internal reasons. The adapter's
`observe` reduces them to the three public reasons before they reach
`previous_outcomes`, so that an outcome cannot be used to probe hidden
state.

| Public reason | Internal reasons |
| --- | --- |
| `blocked` | `out_of_bounds`, `impassable_terrain`, `occupied`, `destination_conflict` |
| `invalid_action` | `unknown_action`, `invalid_arguments`, `multiple_moves`, `multiple_actions`, `multiple_transmissions` |
| `unavailable` | Everything else, including any reason added later |

Only events for the deployment's own entity from the immediately
preceding tick are projected, and `index` is renumbered per controller.

### Adding a controller-callable action

Registering an action in a rules registry does not expose it to
controllers. `check_controller_registry` accepts only the four known
action sets (movement, resources, radio, combat), and `bind_actions`
converts only the argument shapes it lists. A new action needs an
explicit conversion in `bind_actions`, an entry in the accepted registry
shapes, and, if it comes with new information, an explicit projection in
`observe` and a matching field in `axium_protocol`. Public capability
names are listed explicitly in `controller_capabilities`.

## The Python API

`axium_runtime` exports `Software`, `Deployment`, `ExecutionLimits`,
`execute`, `Invocation` and `Diagnostic`.

- `Software(identity, version, command)` names a program and gives the
  argv tuple that starts it. The command is run without a shell. Identity
  and version are labels supplied by the caller; this layer does not
  verify them. The store and the server add
  [artifact pinning](PERSISTENCE.md#software-identity-and-restart) on
  top.
- `Deployment(entity_id, software, memory_json="null")` attaches software
  to one entity. Memory is held as canonical JSON text and decoded afresh
  for each run, so two deployments never share a memory object.
- `execute(deployment, tick, observation, capabilities, limits)` runs the
  program once and returns an `Invocation`. It changes nothing: the
  caller decides whether to keep `invocation.replacement`.
- `Invocation` has `replacement` (a `Deployment` carrying the new memory,
  or the original deployment after a failure), `actions`, `diagnostics`
  and `succeeded`.

This script runs the example wandering controller once. Run it from the
repository root after [development setup](DEVELOPMENT.md#setup-and-checks),
saved as a file of your own, with `uv run --no-sync python <file>`:

```python
import sys
from pathlib import Path

from axium_runtime import Deployment, Software, execute

script = Path("examples/controllers/wander.py").resolve()
software = Software("wander", "5", (sys.executable, "-I", "-S", str(script)))
deployment = Deployment(entity_id=1, software=software)

invocation = execute(
    deployment,
    tick=0,
    observation={"position": {"x": 2, "y": 2}, "previous_outcomes": []},
    capabilities=("grid.move",),
)
print(invocation.succeeded)
print(invocation.actions)
print(invocation.replacement.memory_json)
print(invocation.diagnostics)
```

It prints:

```text
True
({'action': 'move', 'arguments': {'dx': 1, 'dy': 0}},)
{"heading":0,"visited":[[2,2]]}
()
```

`advance(session, registry, limits)` in `axium_persistence.session` is
the level above. A `Session` holds an engine snapshot (which includes
pending and received radio messages), the active deployments, and the
previous tick's events, from which the next `previous_outcomes` are
built. `advance` returns a `Turn` and the caller publishes `turn.session`
as one value.
[`examples/controller_grid.py`](../examples/controller_grid.py) is the
shortest complete use of it.

## Process handling

`execute` validates and encodes the request first. An invalid request is
a programming error in trusted code and raises `ProtocolError`. It is
not reported as a controller failure.

For a request within the size limit, `execute`:

- creates a temporary directory and starts the command in it, with
  `env={"PATH": os.defpath}`, no shell, and `start_new_session=True` so
  the process leads its own process group;
- writes the request to stdin while draining stdout and stderr through a
  selector, so a controller that never reads its input, or floods its
  output, cannot stall the server;
- kills the process group when the direct child exits, when a limit is
  exceeded and when the deadline passes, then reaps the child and closes
  the pipes;
- decodes stdout with `decode_response` only if the child exited with
  status 0 and no limit was hit.

The deadline is measured on the monotonic host clock from before the
process is started. It has nothing to do with the simulation clock.

Process-group cleanup is best effort. A descendant that leaves the group
survives and can prevent removal of the working directory. The runtime
reports a failed invocation if cleanup raises an operating system error.
The deadline does not bound the time spent creating or reaping a
process. Only POSIX is supported:
`execute` raises `NotImplementedError` elsewhere.

None of this is a sandbox. The process runs as the server's user with
that user's access to files and the network. The temporary directory and
the minimal environment prevent accidental coupling and nothing more. See
[Trust and safety](CONCEPTS.md#trust-and-safety).

### Failure codes

A failed run returns an `Invocation` with `succeeded=False`, no actions,
the original deployment as `replacement`, and one of these diagnostics
first.

| Code | Cause |
| --- | --- |
| `request_limit` | The encoded request exceeds `max_request_bytes`. The process is not started. |
| `launch_failed` | Starting the process raised `OSError`. |
| `deadline_exceeded` | The exchange did not finish within `timeout_seconds`. |
| `output_limit` | stdout or stderr exceeded its byte limit. |
| `crashed` | The process exited with a non-zero status. A valid response on stdout is discarded. |
| `cleanup_failed` | The runtime could not remove the working directory. An earlier output limit or deadline failure takes precedence. |
| `malformed_output` | stdout was not exactly one valid version 5 response. |

Two more codes carry text and do not indicate failure. `stderr` holds
whatever the process wrote to standard error, decoded as UTF-8 with
replacement characters. `controller_message` holds one string from the
response's `diagnostics` list. Both may contain arbitrary text from the
controller and must be escaped when displayed.

Diagnostics are not gameplay events and never appear in an observation.
The store writes each invocation's diagnostics into the tick's journal
record. Nothing reads them back for the player yet. That gap is queued
as `expose-controller-diagnostics-to-players` in
[TODO.md](../TODO.md).

## Where the limits are defined

| Limit | Value | Defined in |
| --- | --- | --- |
| Run deadline | 1 second | `ExecutionLimits.timeout_seconds` in [`runtime.py`](../packages/runtime/src/axium_runtime/runtime.py) |
| Request size | 1,048,576 bytes | `ExecutionLimits.max_request_bytes` |
| stdout size | 1,048,576 bytes | `ExecutionLimits.max_stdout_bytes` |
| stderr size | 65,536 bytes | `ExecutionLimits.max_stderr_bytes` |
| Protocol version | 5 | `PROTOCOL_VERSION` in [`axium_protocol`](../packages/protocol/src/axium_protocol/__init__.py) |
| Integer range | -(2^53 - 1) to 2^53 - 1 | `MAX_SAFE_INTEGER` |
| JSON nesting depth | 64 | `MAX_JSON_DEPTH` |
| Radio payload size | 1,024 bytes of canonical JSON | `MAX_RADIO_PAYLOAD_BYTES` |
| Radio payload depth | 8 | `MAX_RADIO_PAYLOAD_DEPTH` |

`advance` and `Store.advance` take an `ExecutionLimits` argument and
default to `ExecutionLimits()`. The server does not override it.

There is no separate cap on memory. A response whose memory fits within
the stdout limit can still produce a request over the request limit on
the next tick, because the request adds the observation. `execute`
checks the size on each invocation. A `request_limit` failure keeps the
old memory and submits no actions. The next observation can be smaller
because `previous_outcomes` is empty. If the request still exceeds the
limit every tick, the controller cannot reduce its own memory and may
need a [reset](PLAYER.md#memory-reset-or-retain).

## Protocol versions and encoding

Only version 5 is accepted, in both directions. There is no negotiation
and no conversion between versions: a response with any other
`protocol_version` is `malformed_output`.

`decode_json` rejects duplicate keys, `NaN` and `Infinity`, invalid
UTF-8 and trailing data. `encode_json` writes sorted keys with no
insignificant whitespace, and `encode_request` appends a newline. This
canonical form is what memory is stored as. It is not a cross-language
hashing standard.

Validation is strict about unknown fields in the envelope, the
observation, positions, outcomes and actions. Memory, action `arguments`
and radio payloads are open JSON values. `validate_request` also checks
consistency between fields: the camera, radio, battery, cargo and weapon
keys must match the capability list, own hardware condition must match
capabilities, camera entities must stand on visible floor, nearby
contacts must be within one step, and a received message's `sent_tick`
must be two less than the request's tick. These checks run on every
request the server sends, so an adapter bug fails the tick in trusted
code before a controller sees a malformed observation.

The transport is not tied to Python. Any executable that reads the
request from stdin and writes the response to stdout works at this
layer, and the runtime tests include a shell script. Player publishing
through the server accepts Python files only.

## Replay

Controllers are not assumed to be deterministic. A `Turn` records the
prepared inputs the rules accepted, and replaying those inputs from the
starting snapshot reproduces world state, events and RNG state without
running any controller. Memory is not reproduced by that replay. It is
recovered from recorded sessions and invocations, which is what the
[persistence layer](PERSISTENCE.md) stores.

## Run the demonstration

`examples.controller_grid` runs two copies of
[`wander.py`](../examples/controllers/wander.py) on a small generated
map through the real runtime, and prints what the trusted host can see.
It needs the repository checked out and
[development setup](DEVELOPMENT.md#setup-and-checks) done, on macOS or
Linux. Run it from the repository root. It leaves nothing on disk.

```bash
uv run --no-sync python -m examples.controller_grid
```

The run covers 12 ticks. The header names the fixed inputs: the
movement-only ruleset `grid-v3`, terrain generated from seed 7, engine
RNG seed 11, and version `5` of the wander controller. Each tick prints
the whole map, then each entity's outcomes, memory and diagnostics:

```text
controller-grid-v3; rules=grid-v3; protocol=5; terrain_seed=7; simulation_seed=11; wander=5
Developer view: . traversable, # impassable, digits entity IDs

Tick 0
  0123456
0 .#..##.
1 #..#..#
2 #.1#.#.
3 .#.#...
4 .#2..#.
5 #.#..#.
6 #....##

Tick 1
  0123456
0 .#..##.
1 #..#..#
2 #.1#.#.
3 .#.#...
4 .#.2.#.
5 #.#..#.
6 #....##
  entity=1 outcomes=[{'index': 0, 'action': 'move', 'status': 'rejected', 'reason': 'blocked'}]
    memory={"heading":0,"visited":[[2,2]]}
  entity=2 outcomes=[{'index': 0, 'action': 'move', 'status': 'applied', 'reason': None}]
    memory={"heading":0,"visited":[[2,4]]}
```

The map is the host's view of the full world. Each controller's
observation includes its own position, hardware and previous outcomes.
Neither entity has a camera, so neither receives a camera view.

Two things to look for further down the output:

- Before the fifth tick the host swaps entity 1's software for a program
  that exits with status 3. That tick still commits, entity 1 reports no
  outcomes and keeps its memory, and entity 2 carries on. The host then
  restores `wander` with the retained memory.
- The last two lines report that the 12 ticks were replayed from the
  recorded inputs without running a controller, and that world state,
  events and RNG state matched.

```text
Replayed 12 ticks from recorded accepted inputs without executing controllers.
World state, events and RNG match; controller memory and diagnostics are separate records.
```

The other example programs exercise the same path with more hardware.
Each is run the same way, with its module name in place of
`examples.controller_grid`, prints a header naming its fixed inputs and
takes several seconds to finish:

| Module | Hardware | Rule internals |
| --- | --- | --- |
| `examples.exploration_grid` | Cameras | [Cameras](RULESETS.md#cameras) |
| `examples.resource_grid` | Batteries, cargo, a deposit and a manufacturing base | [Resources](RULESETS.md#resources) |
| `examples.communication_grid` | Radios | [Radio](RULESETS.md#radio) |
| `examples.combat_grid` | Weapons, repair and wreckage | [Combat](RULESETS.md#combat) |

## Tests

- `packages/protocol/tests/` covers
  validation of every request and response field.
- [`packages/runtime/tests/test_runtime.py`](../packages/runtime/tests/test_runtime.py)
  covers each failure code, the byte limits at their exact boundary, the
  process environment and descendant cleanup.
- `packages/rules/tests/` has the adapter
  tests (`test_controller.py` and the `*_controller.py` files).
- [`examples/test_controller_grid.py`](../examples/test_controller_grid.py)
  covers the tick sequence: one starting view for all controllers,
  failure isolation, rollback when a rule raises, and replay.
