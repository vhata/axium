# Test inventory

This page records what the automated tests cover, area by area, and the
guarantees they exist to defend. It is for maintainers and reviewers
deciding whether a change is adequately tested or where a codebase
review should look. To run the tests, read
[Development setup](../DEVELOPMENT.md#run-the-checks); for what a change
must add, read the [test policy](../QUALITY.md#test-policy).

The descriptions below were written as each area was accepted and stood
in the Development setup and Quality pages until December 2026. The
counts were taken on December 10, 2026, when
`bash scripts/test.sh` passed with 1339 pytest cases and 60 `unittest`
cases. A pytest case is one test function with one set of parameters,
so the counts are higher than the number of test functions. The
descriptions were checked against the test files' names on that date,
not line by line. The tests themselves are the authority.

## Where the tests are

| Area | Location | Pytest cases |
| --- | --- | --- |
| Kernel | `packages/engine/tests/` | 25 |
| Protocol messages | `packages/protocol/tests/` | 264 |
| Rules and the controller adapter | `packages/rules/tests/` | 489 |
| Controller subprocess runtime | `packages/runtime/tests/` | 45 |
| Storage and recovery | `packages/persistence/tests/` | 155 |
| Server | `packages/server/tests/` | 177 |
| Client | `packages/client/tests/` | 42 |
| Example programs and example controllers | `examples/`, `examples/controllers/` | 142 |

The `unittest` suite in `scripts/tests/` has 15 cases for
`scripts/setup.sh` and the Git hooks, 32 for the documentation
preparation script and 13 for the world export script.

## Contracts the tests defend

These are the guarantees a reviewer should expect a test to exist for.
The pages linked at the end of each item state them in full.

- **Reproducibility.** The same starting state, accepted inputs, rules
  and seed reproduce the same state and events, within the limits the
  runtime documents. ([Simulation kernel](../KERNEL.md))
- **Failure.** An expected rejection of an action leaves state and the
  random number generator unchanged. An unexpected failure in trusted
  rule code leaves the previous committed tick in place.
  ([Trusted rules](../RULES.md))
- **Separation.** Rules stay outside the kernel. Authoritative internals
  never appear in a controller's observation, and nothing is claimed to
  be a sandbox for untrusted code.
  ([Architecture](../ARCHITECTURE.md))
- **Movement.** Whether a move is admitted depends on the state at the
  start of the tick. Input order grants no initiative. At most one
  blocking entity occupies a cell, and stationary non-blocking fixtures
  may share one.
  ([Ruleset internals](../RULESETS.md#grid-and-movement))
- **Resources.** Admission reserves starting balances and capacity, and
  a rejected action consumes no matter or energy.
  ([Ruleset internals](../RULESETS.md#resources))
- **Observations.** A controller sees its own state, the cells and
  entities its components let it see, its own permitted resources and
  nearby contacts its hardware allows. The host decides which entity a
  controller acts for, limits subprocess input and output, and commits
  memory only together with a successful world tick.
  ([Runtime internals](../RUNTIME.md))
- **Radio.** Messages are delayed and reach only their recipient.
  Acceptance of a send reveals nothing about whether the recipient can
  receive it. Messages, physical actions, outcomes and memories are
  published together. Detecting loss and deciding what to do about it
  is left to the player's software.
  ([Ruleset internals](../RULESETS.md#radio))
- **Combat.** Attacks are admitted from the shared state at the start of
  the tick, operations complete, then damage is applied in aggregate, so
  mutual attacks have no input-order initiative. Failed hardware loses
  its capabilities and views. Structural failure retires the active
  deployment's memory and leaves finite wreckage.
- **Recovery and repair.** Recovering wreckage conserves matter, repair
  spends matter, and structural loss dissipates battery energy
  explicitly. A protected base has an explicit component; service
  hardware grants no implicit immunity. A final radio send survives the
  sender's loss, and delivery needs surviving receiver hardware.
  ([Ruleset internals](../RULESETS.md#combat))
- **Persistence.** A complete tick is staged before the SQLite commit
  and published only after it. Recovery verifies ordered history, hashes
  and controller continuation without running any controller. Missing
  or changed controller files stop continuation. A crash around a commit
  leaves exactly one durable head. Time spent stopped is not caught up,
  and players have no access to authoritative storage.
  ([Persistence internals](../PERSISTENCE.md))
- **Tooling.** The hooks and checks inspect the content they claim to
  inspect, keep partial staging intact, and leave unrelated files and
  other Git repositories untouched.

## What each area's tests cover

### Kernel

Kernel tests use synthetic integer and tuple state. They cover seed and
input-trace reproduction, event ordering, snapshot continuation, and a
failed tick leaving state and random number state unchanged. One test
replays across fresh processes with different Python hash seeds.

### Rules

Rules tests exercise entity and component state, capability changes,
malformed and unavailable actions, ordered outcomes, replay of accepted
inputs, and snapshot continuation of both entity allocation and
randomness. Extra trusted definitions written inside the tests show
that a rule can be added without changing the kernel. Fresh-process
tests vary Python hash seeds and the insertion order of registries and
components. Failure tests cover both the expected rejection of a single
action and rollback of a whole tick after earlier actions have
allocated entities and consumed random numbers.

Spatial tests cover strict construction of terrain and coordinates,
reproducible generation, obstacles and occupancy, capabilities,
competition for a destination, swaps and rotations, duplicate movement,
and delayed entry into a cell another entity has left. Permuting the
inputs leaves final states and each actor's outcome unchanged.

Camera tests cover range, occlusion, map boundaries, deterministic
projection, and that changes to hidden state leave the request sent to
a controller byte-for-byte identical.

Resource tests cover conservation, charging, empty batteries, cargo and
storage capacity, simultaneous extraction and transfers, competition
between moving and spawning, manufacturing allocation and non-blocking
fixtures.

Radio tests cover range and hardware, the separate transmission
allowance, silent failure at the recipient, delayed delivery and expiry,
movement judged from the starting state, snapshot continuation of
pending and received messages, replay of accepted inputs and rollback.

Combat tests cover aggregate component damage, optional structural
loss, explicit protection, finite recovery, repair and receiver
survival.

### Protocol, adapter and runtime

Protocol tests cover strict validation of every message, including the
quantities a contact reveals only to a unit with the right hardware.

Adapter tests (`test_controller.py` and `test_*_controller.py` in the
rules package) cover binding actions to the right actor and filtering
observations to prevent disclosure of remote state.

Runtime tests use real subprocesses and cover the transport, output and
deadline limits, crashes and cleanup, and independent memories.

### Examples and example controllers

Integration tests beside the examples verify that controllers share the
observation taken at the start of a tick, movement conflicts, replay of
accepted inputs, continuation of a session, and rollback of world,
random number state, memory and outcomes after a trusted failure.

The example controllers are tested as player programs. `wander.py` is
run in a fresh Python process without site packages. Their tests also
cover remembered maps, missing hardware, heartbeat age, stale telemetry,
remembered navigation, resource-aware fallback and reconnection after
radio loss. Integration tests cover the retirement of a destroyed
unit's deployment and continued autonomy after radio loss.

[Gatherer tests](../../examples/controllers/test_gather.py) check the
energy reserve for the trip home, including detours around walls.
[Resource example tests](../../examples/test_resource_grid.py) check
that a newly manufactured unit stays idle until a controller is
deployed on a later tick.

### Storage and recovery

Persistence tests cover strict encoding and hashes, journal ordering,
corruption, transactions, unavailable controller files and recorded
continuation. Tests beside `examples/persistence_grid.py` restart real
processes with pending radio messages, damage, a retired deployment,
material transfers and a manufacturing allocation in flight. The
[persistence validation record](PERSISTENCE_VALIDATION.md) describes
that demonstration.

Management tests (deployment changes made between ticks) cover recovery
of a history that mixes ticks and non-ticking revisions, durable retry
receipts, a commit whose outcome is ambiguous, immutability, and
keeping compatible memory.

### Server and client

Server tests use a controllable clock and synchronization barriers to
test the tick schedule, skipped opportunities, serialized commands,
shutdown and races, and to show that management traffic cannot starve
ticks indefinitely. They also cover real storage failures, missing
controller files, ownership of the data directory and continuity across
a restart.

HTTP tests check the operator and player response schemas,
authentication, request validation, the liveness and readiness
endpoints, command completion, waiting without blocking, and what
happens when a client disconnects.

Player-side tests cover immutable publication, where a deployment is
physically allowed, manufactured units, views limited to the home base,
credentials and persistence of backlog notes.

`examples/test_server_lifecycle.py` starts real server subprocesses; the
[server validation record](SERVER_VALIDATION.md#local-lifecycle-demonstration)
describes what it does.

The client is tested alone, and `test_civilization.py` runs the
`civilization-starter/` controllers without importing any server-side
package.

[Tutorial tests](../../examples/test_player_tutorial.py) use the
workspace's installed CLI and SDK over loopback HTTP. They check the
first controller's delivery ticks, manufacturing and patrol, then run
the copied starter workflow in a separate world. Both tests stop and
restart real server processes.

## What the tests do not establish

- A balanced or enjoyable game.
- Determinism of arbitrary controllers; only the engine's handling of
  their accepted output is reproducible.
- Isolation of untrusted code. Controllers run as trusted local
  processes; see [Trust and safety](../CONCEPTS.md#trust-and-safety).
- Replay across different versions of the code.
- Behaviour of the container image. CI does not build it; the
  [server validation record](SERVER_VALIDATION.md#container-lifecycle)
  records a manual check.
- Anything about multiplayer, which does not exist; see
  [What exists today](../STATUS.md).
