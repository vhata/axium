# Architecture — ratified direction

The twelve architectural decisions below were accepted on December 5, 2026. Specific wire formats, schemas, conflict rules and dependency versions remain implementation choices. Do not build a generic engine before building gameplay.

## Simulation kernel

Use logical ticks and explicit state transitions. Given the same initial snapshot, ruleset, random seeds and accepted action sequence, the world should reproduce the same outcomes. Define deterministic ordering for simultaneous actions, component updates, events and RNG use. Do not let wall-clock time leak into simulation rules. Live scheduling determines when ticks run, not what they mean.

Player code itself may be nondeterministic; replay must therefore record accepted inputs/actions, not rely solely on rerunning arbitrary code. Version rules, scenarios, controller builds and state schemas. Benchmarking controllers may additionally require seeded controller randomness and controlled external inputs.

Keep the simulation headless, with a lightweight server scheduler, persistence and interfaces around it. Both the live world and laboratory should use the same transition machinery where possible. A lab model can use a deliberately different ruleset representing player knowledge. Laboratory runs must never mutate the live world or leak hidden live-world information.

## Components and rules

Entities have stable identities, state and attached components. Components advertise capabilities, define action validation and produce effects or events through a governed interface. Prefer a small registry and explicit contracts over an elaborate generic ECS framework at this stage. Avoid game-specific classes such as Scout or Tank in the kernel.

The authority validates actions against current component availability, energy, range, ownership and other applicable rules. A declared capability is not proof that its invocation will succeed. Controllers must cope with damage and changes between observation and action.

The [trusted rules layer](RULES.md) provides stable entity IDs, typed component composition, fixed definitions and prepared action batches. Its illustrative actions validate against tick-start state and resolve in submission order with current-state rechecks. Increment 0.3 adds a separate [grid movement ruleset](SPATIAL.md): immutable terrain in rules state, Position and Walking components, and batch rejection of movement conflicts. Movement uses tick-start occupancy; all destination contenders lose, and swaps or moves into just-vacated cells are blocked. The surviving effects are independent. Stationary Nonblocking fixtures separate position from occupancy. The
[resource ruleset](RESOURCES.md) adds finite deposits, energy, transfers and
manufacturing, reserving starting resources and rejecting oversubscribed
pools and move/spawn destinations before effects. It admits at most one
otherwise-valid physical action per actor. The [radio ruleset](COMMUNICATIONS.md)
adds a separate one-transmission allowance, with eligibility evaluated from
send tick-start positions. Accepted sends expose no delivery result; delayed
pending and received messages are immutable world state. The [combat ruleset](COMBAT.md) adds tick-start attacks and repair, then
applies accumulated damage and structural failure after admitted operations.
It retains explicit recovery reservations and receiver survival checks.
Mutable terrain remains undefined; topology stays outside the kernel. The rules adapter exposes own state plus component-granted camera observations and binds each proposal to its trusted deployment entity. [Camera visibility](SENSORS.md) is trusted square-grid gameplay logic, with no sensor knowledge in the kernel. Multiplayer ownership remains undefined.

Build standard mechanics through a coherent extension interface, but do not expose unrestricted rule code to players. Future player-authored mechanics will require versioning, resource accounting, isolation, validation, permissions and a migration policy. Do not implement that system before gameplay demonstrates a need.

## Boundaries and data flow

```mermaid
flowchart TD
  P[Player or coding agent] --> S[Deployment and management API]
  S --> C[Controller runtime]
  C -->|Proposed actions| E[Authoritative simulation]
  E -->|Filtered observations| C
  E --> W[World snapshots and event journal]
  E --> V[Player-visible telemetry projection]
  V --> UI[Browser spectator and analysis UI]
  V --> P
  L[Laboratory runner] --> M[Isolated scenario simulation]
  P --> L
  M --> R[Experiment reports]
  R --> P
```

The UI is not a privileged channel into hidden state during normal play. Debug tooling for game developers is distinct from the player interface. Enforce observation permissions on the server, not merely by hiding fields in the client. Controller-to-base messaging is subject to simulated communication constraints. Distinguish simulation execution location from logical location: a unit controller can run on a server while receiving only onboard observations.

### Implemented package boundaries (0.9c)

The arrows below mean imports/dependencies, not separate services.
The independent client communicates with the server only over HTTP.

```mermaid
flowchart TD
  Client[axium_client] -. HTTP .-> Server[axium_server]
  Server --> Persistence[axium_persistence]
  Server --> Rules[axium_rules]
  Server --> Protocol[axium_protocol]
  Server --> Runtime[axium_runtime]
  Server --> Engine[axium_engine]
  Persistence --> Engine[axium_engine]
  Persistence --> Rules
  Persistence --> Runtime
  Persistence --> Protocol
  Rules --> Engine
  Rules --> Protocol
  Runtime --> Protocol
```

The planned laboratory and spectator are not implemented packages.
A civilization source repository is distinct from these implementation
packages; it uses legitimate client and controller interfaces.

## Controller runtime

The narrow [controller contract](CONTROLLERS.md) uses version-5 JSON in the independent protocol package, bounded trusted local subprocesses in runtime, and an explicit own-state/camera/local-contact/radio adapter in rules. Runtime depends only on protocol and never receives authoritative objects. The small trusted `axium_persistence.session` coordinator builds all views from one starting tick, invokes controllers in entity order and resolves one existing prepared batch; examples delegate to this same path. Rules depends on protocol for explicit conversion; the server owns production scheduling and authority composition. This is a concrete dependency choice, not a new service or generic orchestration framework.

The implemented request exposes tick, own entity identity and position, explicit public capabilities, filtered previous outcomes, instance memory and optional component-granted camera observations of visible terrain and entities,
permitted own condition and operational battery/cargo/storage, current
camera-identifiable public target hardware, local resource/recovery/repair
contacts and
recipient-only radio messages. The base retains last-known reports in its
own memory; no authority-provided remote connectivity or live telemetry
is projected. Heartbeat loss and autonomous fallback are player software.
Visible service labels never include remote inventory; remembered maps
and resource-return policies remain player software. The host commits valid replacement memory even for rejected actions, retains old memory after controller failures, and publishes no world/message/memory/outcome changes after a failed trusted tick. Candidate simulation snapshots provide staging; the SQLite owner commits the complete tick before publishing it. Destroyed compositions retire their active deployment and memory in the
same transaction. Earlier checkpoints are trusted artifacts, not player
salvage. Software identities/versions are caller labels. Durable deployments additionally pin supported executable/script bytes and fail explicitly if those artifacts are unavailable or changed. Subprocess deadlines and diagnostics are host concerns outside the logical clock.

Initial interface: a versioned controller receives a bounded observation and returns one or more action intents. Explicit local memory may persist between ticks. A base controller receives only messages and observations available to the base; unit controllers retain local autonomy. A disconnected unit must continue without remote requests, unless its own software fails to handle the situation.

Provide examples, a CLI/SDK and structured errors. Python is the initial implementation and SDK language; the controller protocol remains language-neutral. Keep transport and language choices separable from the protocol.

For a local trusted prototype, controllers may be trusted subprocesses or functions with clearly documented limitations. Before accepting arbitrary remote code, use real process/container or equivalent isolation, resource limits, restricted filesystem/network access and secrets separation. An application-level API filter alone is not a sandbox. CPU/time and transport limits protect the real host and should be generous and predictable; they are not simulated hardware specifications. Simulated energy, storage, bandwidth or compute budgets are separate gameplay decisions and should exist only where they produce interesting trade-offs. Avoid arbitrary source-code caps.

The implemented [player workflow](PLAYER.md) keeps civilization software logically independent from Axium implementation. The starter controller can live in examples as a demonstration, but the intended player workflow allows a separate source tree or repository, ordinary development tools and coding agents, versioned deployments and benchmarks through legitimate interfaces. A copyable civilization project and independent client wheel support a separate player source repository without splitting the engine monorepo.

## Persistence, replay and observability

Use periodic authoritative snapshots plus a durable ordered action/event journal. Store seed, ruleset version, initial state, tick, action results and controller version identifiers. Define restart and crash recovery semantics; D029 already specifies that logical time pauses during server downtime, without catch-up. Verify replay via canonical state hashes. Provide player-filtered telemetry and replay; avoid exposing privileged journals to players.

The implemented [persistence package](PERSISTENCE.md) depends inward on
engine, rules, protocol and runtime. It owns SQLite and explicit durable
codecs; those packages do not import it. Its shared single-tick staging
module is reused by both in-memory examples and durable sessions, keeping
the kernel generic and using the existing rules transition.
The outer [server](SERVER.md) owns a dedicated thread for the Store and
operational settings, a serialized command queue and monotonic live cadence.
FastAPI authenticates management access, reads immutable committed status and awaits queued command completion;
SQLite and controller execution never occupy the HTTP event loop. Lifetime
local filesystem leases exclude competing schedulers while Store stale-head
checks continue to protect the durable mutation boundary.

Schema 3 gives every tick, deployment activation or migration boundary a durable revision.
Management revisions atomically replace deployments/memory at the current
logical tick without executing controllers or advancing world/RNG/messages.
Durable operation receipts make unchanged deployment retries safe. The
server stores immutable artifact metadata and player notes separately on
its owner thread; publication and note editing never run a tick. Home-base
visibility, ownership and physical servicing reach constrain deployment;
current observations reuse the existing home controller projection.
The client package depends only on the standard library and HTTP.

One tick atomically commits compact accepted inputs, ordered events,
controller continuation and diagnostics, message state and any scheduled
checkpoint. Recovery verifies hashes and replays accepted inputs without
controller subprocesses. Version labels, source implementation identity,
protocol and artifact identity are distinct compatibility checks.

### Explicit implementation epochs

A persistent civilization crosses a supported implementation change through
an offline copy-and-verify migration. The original implementation verifies its
committed session; the target validates a versioned handoff and creates a
separate origin with durable provenance. This small epoch boundary preserves
the source civilization identity and committed tick while starting a new
implementation-bound journal. It consumes one revision and changes no gameplay
state. Old actions remain unmodified and are never replayed under new rules.

The initial path accepts one pinned schema-2 source to schema 3 with unchanged
engine/rules/protocol/runtime source and the same Python identity/executable.
It preserves historical pins, operation receipts and home-manufactured
ownership alongside the complete session and player metadata. Explicitly
relocated controller paths receive verified bindings; exact memory and source
bytes survive. The destination starts paused. See the
[boundary contract and diagrams](PERSISTENCE.md#migration-boundary-and-continuity)
and [operator flow](UPGRADING.md).

This representation separates three claims: source-runtime replay, verified
migration evidence/state, and target-runtime replay of the new segment.
Retained source databases and images support the first claim; hashes and
closed converters support the second. A historical runtime registry or
arbitrary migration loader would add scope without improving this first
unchanged-gameplay conversion. Full replay across implementations, repeated
future upgrade paths, compaction and player historical investigation remain
explicitly separate work.

The Obelisk is a distinct player-facing archive, not a substitute for operational server backups or a database restore. Its snapshot contents and recovery semantics are gameplay decisions.

## Experiments

Run independent scenarios from comparable starting states and matched seed sets. Report sample counts, distribution and failure modes alongside averages; distinguish tuning seeds from held-out evaluation seeds. Parallelize when useful, without sharing mutable state across trials. Provide machine-readable outputs and the ability to replay an interesting failure. A benchmark should not modify the live world's resources, progression or random state.

## Deployment and scale

First target a single local or self-hosted server with one player. Keep the UI thin, and avoid premature distributed architecture. Use Python, SQLite, FastAPI and Docker Compose initially. Tick cadence and protocol transport details remain configurable or to be specified. Multi-player trust, availability, world sharding, autonomous AI opponents and arbitrary extensions are later concerns.

## Ratified implementation direction

- Logical ticks: configurable live cadence, accelerated laboratory execution; all controllers observe the same logical starting state, with filtered views. Resolve intents deterministically; an intent is not a guaranteed result.
- Deployable autonomous controllers: versioned language-neutral messages containing observations, messages, local memory and tick; outputs contain intents, updated memory and diagnostics. Initial runtime uses trusted local Python controllers, preferably subprocesses. Subprocesses are not a security sandbox. No untrusted code execution.
- Communications: no shared logical controller memory or direct calls; messages and remote deployments respect simulated connectivity. Player-facing interfaces must not expose hidden state.
- Entities: composable components and registered rules; defer arbitrary player-authored rule installation.
- Space: finite square grid initially; increment 0.3 implements four-direction movement as a versioned ruleset, not a kernel invariant.
- Persistence: SQLite, periodic snapshots and ordered input/event journal; replay from accepted inputs and versioned rules. Operational backups and the Obelisk are separate.
- Downtime: pause world time; resume from last committed tick, without wall-clock catch-up.
- Language: Python-first; introduce Rust only for demonstrated needs.
- Infrastructure: one server, FastAPI, SQLite, Docker Compose. No distributed infrastructure requirement.
- Repository: monorepo with explicit boundaries for engine, rules, protocol, runtime, server, SDK, laboratory and CLI; these need not be independent services.
- Interface: management API and CLI first; browser spectator and analysis interface, filtered by player knowledge.
- Scope: single-player, trusted local controllers initially.

The workspace uses Python 3.12, uv, pytest, Ruff and mypy; see [Development](DEVELOPMENT.md) for package responsibilities and checks, [Kernel](KERNEL.md) for tick semantics, and [Rules](RULES.md) for entities/components/actions. The engine, rules, protocol, runtime, persistence, server and client packages are implemented; see [Spatial rules](SPATIAL.md) and [Controllers](CONTROLLERS.md) for their current contracts. SQLite durable storage is implemented using the standard library. FastAPI and Uvicorn provide the operational service, with a Docker Compose configuration for one local-only server and a persistent data volume. No external services are required.

Proposed tooling, not independently ratified: Hypothesis, Typer, WebSockets, TypeScript/React and Canvas. Choose exact versions and verify compatibility when their functionality is needed.
