# Architecture

This page is for contributors who are about to change Axium's code. It
shows the packages that exist and what each one is responsible for,
follows one tick from the server's scheduler down to the database, and
maps the terms on [How Axium works](CONCEPTS.md) to the modules that
implement them. The parts of the architecture that are planned and not
built are kept apart, in [Planned direction](#planned-direction).

For setting up a checkout and running the checks, read
[Development setup](DEVELOPMENT.md) first.

## The packages

Axium is one repository holding seven Python packages under `packages/`.
They are libraries that import one another inside one server process.
They are not separate services. The client is the exception: it is a
separate program that shares no code with the others and reaches the
server only over HTTP.

In this diagram a solid arrow means "imports". Notice that every arrow
points downward: the engine and the protocol import nothing from Axium,
and nothing below the server knows the server exists.

```mermaid
flowchart TD
  Client[axium_client] -. HTTP .-> Server[axium_server]
  Server --> Persistence[axium_persistence]
  Server --> Rules[axium_rules]
  Server --> Runtime[axium_runtime]
  Server --> Protocol[axium_protocol]
  Server --> Engine[axium_engine]
  Persistence --> Rules
  Persistence --> Runtime
  Persistence --> Protocol
  Persistence --> Engine
  Rules --> Engine
  Rules --> Protocol
  Runtime --> Protocol
```

Each package's directory is `packages/<name>/`, with its source under
`src/` and its tests under `tests/`.

| Package (import name) | What it is responsible for | Imports | Read more |
| --- | --- | --- | --- |
| `engine` (`axium_engine`) | The kernel: a tick counter, one seeded random number generator, and a loop that calls a transition function once per tick. It knows nothing about the game. One module, `kernel.py`. | Standard library only | [Simulation kernel](KERNEL.md) |
| `protocol` (`axium_protocol`) | The JSON request and response a controller exchanges with the server, with strict validation of every field. One module, `__init__.py`. | Standard library only | [Controller protocol](CONTROLLERS.md), [Runtime internals](RUNTIME.md#protocol-versions-and-encoding) |
| `runtime` (`axium_runtime`) | Starts one controller process, sends it one request, reads one response within time and size limits, and reports what happened. It never sees world state. One module, `runtime.py`. | `axium_protocol` | [Runtime internals](RUNTIME.md) |
| `rules` (`axium_rules`) | The game: entities, components, actions and the four rulesets (movement and cameras, resources, radio, combat). Its `controller.py` module is the adapter that turns world state into an observation and a controller's response into rule intents. | `axium_engine`, `axium_protocol` | [Trusted rules](RULES.md), [Ruleset internals](RULESETS.md) |
| `persistence` (`axium_persistence`) | Stores a world in SQLite and recovers it. `session.py` stages one tick (observe, run controllers, resolve); `store.py` wraps that in a transaction; `codec.py` is the stored format; `identity.py` fingerprints the code and pins controller files. | `axium_engine`, `axium_rules`, `axium_protocol`, `axium_runtime` | [Persistence internals](PERSISTENCE.md) |
| `server` (`axium_server`) | The `axium-server` program: creates the starter world, schedules ticks, serves the HTTP API, checks the management token, stores published controllers and decides what the player may deploy where. | All five above, FastAPI, Uvicorn | [Install and run a world](SERVER.md), [Server reference](SERVER_REFERENCE.md) |
| `client` (`axium_client`) | The `axium` command-line tool and the Python SDK the player uses. | Standard library only | [CLI and Python SDK](../packages/client/README.md), [Player commands and API](PLAYER.md) |

The import directions are declared in each package's `pyproject.toml`
and are the same as the imports in the source. Three of them are worth
knowing before you add an import:

- The runtime depends only on the protocol. It is handed an observation
  that has already been filtered, so it has no way to leak world state
  to a controller.
- The rules depend on the protocol. The adapter in
  `axium_rules/controller.py` builds protocol values, `sensors.py`
  returns the protocol's camera view types, and the rulesets use the
  protocol's integer limit and its canonical JSON encoding for radio
  payloads.
- Persistence is imported by the server and by nothing else. SQLite and
  the stored format stay out of the engine and the rules.

Outside `packages/`, the `examples/` directory holds runnable programs
that use these packages directly, and `civilization-starter/` is a
template for a player's own controller repository. A player's
controllers are not part of Axium's code and use only the client and the
controller protocol.

## How a tick flows

A tick (one step of world time) starts in the server and passes through
every package except the client. The sequence below is what happens
when a running world reaches its next tick, or when a player steps a
paused world.

Notice two things in the diagram. Every controller is given an
observation of the same starting world before any of them runs. And the
controllers run inside the store's write transaction, so nothing a tick
produced is visible to anyone until the database commit has succeeded.

```mermaid
sequenceDiagram
  participant C as Coordinator (server)
  participant S as Store (persistence)
  participant A as advance (persistence.session)
  participant R as Registry and adapter (rules)
  participant X as execute (runtime)
  participant K as Simulation (engine)
  C->>S: Store.advance()
  S->>S: begin transaction, check head, verify controller files
  S->>A: advance(session, registry)
  A->>R: observe each deployed entity
  A->>X: run each controller in entity ID order
  X-->>A: proposed actions and new memory
  A->>R: bind_actions, then registry.prepare
  A->>K: step with the prepared batch
  K->>R: registry.transition
  R-->>K: next world and events
  A-->>S: Turn (next session, inputs, invocations)
  S->>S: write journal row, checkpoint if due, commit
  S-->>C: publish the new session
```

In more detail, with the function to read for each step:

1. **Scheduling.** `Coordinator._loop` in
   [`coordinator.py`](../packages/server/src/axium_server/coordinator.py)
   runs on one dedicated thread that owns the database. It waits for
   either a queued command or the next tick deadline, then calls
   `_tick`. The interval between ticks is stored with the world and
   defaults to five seconds (`DEFAULT_INTERVAL` in `settings.py`); the
   [scheduling rules](SERVER_REFERENCE.md#scheduling) are in the server
   reference. The `step` command on a paused world calls the same
   `_tick`.
2. **Interruption marker.** `_tick` saves a `tick_active` flag before it
   calls `Store.advance()` and clears it afterwards. If the process dies
   in between, the next start finds the flag and comes up paused.
3. **Transaction.** `Store.advance` in
   [`store.py`](../packages/persistence/src/axium_persistence/store.py)
   takes SQLite's writer lock, checks that the database head (the last
   committed revision, with its tick and hash) is the one this process
   last published, and checks that every deployed controller's file
   still has the bytes that were pinned when it was deployed.
4. **Staging.** `advance` in
   [`session.py`](../packages/persistence/src/axium_persistence/session.py)
   rebuilds a candidate `Simulation` from the snapshot in the session.
   The session is everything needed to run the next tick: the world
   snapshot, the active deployments with their memories, and the
   previous tick's events. For
   each deployment it asks the adapter (`observe` and
   `controller_capabilities` in `axium_rules/controller.py`) for that
   entity's observation, all from the same starting world.
5. **Controllers.** `execute` in `axium_runtime/runtime.py` runs each
   controller as a fresh process, in entity ID order, and returns its
   proposed actions and replacement memory.
6. **Rules.** `bind_actions` turns each response into `ActionIntent`
   values tied to the deployment's own entity. `registry.prepare`
   validates all of them against the starting world and returns one
   `PreparedTick`. [Trusted rules](RULES.md#how-a-tick-is-resolved)
   explains that step.
7. **Kernel.** `Simulation.step` calls `registry.transition` with the
   prepared batch and the random number generator, and commits the next
   world in memory. [Simulation kernel](KERNEL.md) covers this.
8. **Storage.** Back in `Store.advance`, the accepted inputs, events,
   invocations and resulting deployments are encoded into one row of
   the journal, the table that holds one row per commit. A checkpoint
   (a complete stored session) is added every five ticks by default.
   The transaction commits, and only then does the store replace its
   in-memory session.
9. **After the commit.** The coordinator passes the tick's events to
   `Player.track`, which adds any unit manufactured at the home base to
   the player's set of owned entities. It then updates the status the
   HTTP API reports and sets the next deadline.

If anything raises between steps 3 and 8, the transaction rolls back
and the previous session stays in force. The coordinator does not try
the tick again. `Coordinator._fail` reports the world as failed, closes
the store, and then reopens it once to read the committed head and to
save the settings with the world paused and the `tick_active` flag
cleared. No controller runs during that reopening, and the world stays
failed until the server is restarted; see
[When the world fails](SERVER_REFERENCE.md#when-the-world-fails). The
storage terms used in steps 3 to 8 are defined in the
[persistence terms table](PERSISTENCE.md#terms-used-on-this-page).
[Runtime internals](RUNTIME.md#how-a-tick-runs-controllers) has the
full account of steps 4 to 7, and
[Persistence internals](PERSISTENCE.md#transaction-boundary) of steps 3
and 8.

The [example programs](DEVELOPMENT.md#example-programs) exercise
different parts of this flow. The clock, entity and grid examples use
the kernel or rules directly. The in-memory controller demonstrations
use `examples.controller_grid.advance`, which calls
`axium_persistence.session.advance` for steps 4 to 7. The persistence
example goes through `Store.advance`, and the server lifecycle example
starts actual server processes.

Requests from the client take a different path. FastAPI handlers in
`axium_server/app.py` check the token, put a command on the
coordinator's queue and wait for its result. They never touch SQLite or
run a controller themselves. Publishing a controller, deploying one and
editing backlog notes are handled on the same owner thread between
ticks, and none of them advances the clock.

## Where each concept lives

The left column uses the terms defined on
[How Axium works](CONCEPTS.md#terms). Module names are import paths; the
file for `axium_rules.state` is
`packages/rules/src/axium_rules/state.py`, and so on.

| Concept | Implemented in | What to look for |
| --- | --- | --- |
| World | `axium_rules.state`, `axium_rules.terrain` | `RulesWorld` holds the entities, the grid (`GridTerrain`) and the radio messages in flight. The kernel wraps it with a tick number as `WorldState` (`axium_engine.kernel`). |
| Starter world | `axium_server.starter` | `make_session` builds the base, the unit and the deposit; `initialize` creates the data directory around them. |
| Tick | `axium_engine.kernel` | `Simulation.step` computes one tick. `Coordinator._tick` in `axium_server.coordinator` decides when. |
| Paused, running, interval | `axium_server.settings`, `axium_server.coordinator` | `Settings` is the stored pause flag and interval; `Coordinator._command` handles pause, resume, step and interval. |
| Entity | `axium_rules.state` | `Entity`: an integer ID and a tuple of components. |
| Unit | No class | A unit is an entity whose components let it move. `worker_components` in `axium_rules.resources` is the set the starter unit and manufactured units get. |
| Hardware | `axium_rules.state` | `ComponentType` defines a kind of hardware and `Component` is one installed piece. The kinds are defined in `axium_rules.spatial`, `resources`, `radio` and `combat`. |
| Matter and energy | `axium_rules.resources` | `Deposit`, `Cargo`, `Storage` and `Battery`, with the actions that move matter and spend energy. |
| Home base | `axium_server.starter`, `axium_server.player_store`, `axium_server.player` | The rules have no notion of "home". The server records which entity is the player's base (`PlayerStore.home`) and which entities the player owns (`Player.owned`). |
| Controller | `axium_runtime.runtime` | `Software` names a program and its command line; `execute` runs it once. |
| Request and response | `axium_protocol` | `validate_request`, `validate_response` and `PROTOCOL_VERSION`. |
| Observation | `axium_rules.controller` | `observe` builds it from the world for one entity. `Player.observation` in `axium_server.player` serves the home base's observation to the player through the same function. |
| Capabilities | `axium_rules.controller` | `controller_capabilities`. |
| Action | `axium_rules.actions`, `axium_rules.controller` | `bind_actions` converts a response's actions into `ActionIntent` values; each action's rules are an `ActionDefinition`. |
| Outcome | `axium_rules.actions`, `axium_rules.controller` | `ActionOutcome` is the internal record. `observe` reduces it to what a controller sees in `previous_outcomes`. |
| Memory | `axium_runtime.runtime`, `axium_persistence.session` | `Deployment.memory_json` holds it as JSON text. `advance` decides which memory survives a tick. |
| Publish | `axium_server.player_store` | `PlayerStore.publish` writes the source file under `artifacts/` and records it in the catalog. |
| Memory schema | `axium_server.player_models`, `axium_server.player` | The `memory_schema` field of `SoftwareInfo`; `Player.deploy` compares it when a deployment asks to retain memory. |
| Deploy | `axium_server.player`, `axium_persistence.store` | `Player.deploy` checks ownership and reach, then commits the change with `Store.manage`. |
| Data directory | `axium_server.starter`, `axium_server.ownership`, `axium_persistence.store` | `initialize` creates it, `WorldLease` locks it against a second server, and `Store` owns `world.sqlite3` inside it. |
| Management token | `axium_server.player_store`, `axium_server.auth`, `axium_server.app` | `initialize_player` creates `management.token`; `read_token` loads it; the HTTP middleware in `create_app` checks it on each protected request. |
| Backlog notes | `axium_server.player_store` | `PlayerStore.backlog` and `put_backlog`. |
| Server | `axium_server.cli`, `axium_server.app`, `axium_server.coordinator` | `main` parses `init`, `serve`, `inspect`, `validate` and `upgrade`; `create_app` builds the HTTP application; `Coordinator` owns the world. |
| Client | `axium_client.cli`, `axium_client.client`, `axium_client.transport` | `main` is the `axium` command; `Client` is the SDK; `Transport` makes the HTTP requests. |

"Civilization", "player" and "operator" have no single object. A
civilization is the home entity, the owned entities and the published
controllers taken together. The player and the operator are roles: both
hold the same management token, and the server does not tell them
apart.

## Boundaries the code keeps

These are properties of the code as it stands. A change that breaks one
of them changes the game's design and needs a recorded decision in the
[decision log](DECISIONS.md).

- **The kernel is generic.** `axium_engine` has no entities, map,
  actions, storage or scheduler. Game knowledge starts in `axium_rules`.
- **Rules never read the wall clock.** The scheduler decides when a tick
  runs and has no say in what it does. The same tick gives the same
  result whether the server runs it on a timer, a player steps it or an
  example program runs thousands in a loop.
- **Time stops when the server stops.** A restarted world continues from
  its last committed tick. Nothing catches up on ticks missed during
  downtime.
- **A controller sees an observation and nothing else.** The observation
  is built in one place (`observe`), on the server side. The player's
  view of the world is the home base's observation from that same
  function. No player-facing route reads the database's privileged
  records.
- **Replay does not rerun controllers.** A controller may behave
  differently each time it runs, so the store records the inputs the
  rules accepted and each controller's resulting memory. Recovery
  replays the accepted inputs through the rules and takes memories from
  the record.
- **Where a controller runs is separate from where its unit is.** Every
  controller process runs on the server's machine, and each one still
  receives only the observations available on board its own entity.
- **Controllers share nothing directly.** There is no shared logical
  controller memory and there are no direct calls between controllers.
  Each deployment has its own memory. Messages between entities go
  through the radio rules, and deploying software to an entity is
  limited by what the home base can reach, so both respect simulated
  connectivity.
- **One thread owns the world.** SQLite and controller processes are
  used only from the coordinator's thread. HTTP handlers queue commands
  and read a status value.
- **Controllers are trusted code.** They run as ordinary processes with
  the server user's permissions. The time and size limits protect the
  server from a slow or noisy controller and are not a sandbox; see
  [Trust and safety](CONCEPTS.md#trust-and-safety).
- **A stored world is tied to the code that made it.** The store records
  a fingerprint of the source files, and a world refuses to open under
  different code. Moving a world across a code change takes an explicit
  offline upgrade.
  [Persistence internals](PERSISTENCE.md#canonical-encoding-and-compatibility)
  explains the fingerprint and the one upgrade path that exists, and
  [Upgrade from an older world](UPGRADING.md) is the operator's
  procedure.

Adding a game mechanic touches several of these packages at once.
[Add a game mechanic](DEVELOPMENT.md#add-a-game-mechanic) is the
checklist.

## Planned direction

Everything above this heading exists. Everything below it is intended
and not built. [What exists today](STATUS.md) is the short list of what
is and is not there, and the [roadmap](ROADMAP.md) gives the order of
work. The decisions behind this direction are recorded in the
[decision log](DECISIONS.md), mostly as D019 and D022 to D034. The
architectural decisions were accepted on December 5, 2026. Specific
wire formats, schemas, conflict rules and dependency versions were left
as implementation choices.

These accepted constraints apply to any new work:

- Prefer a small registry and explicit contracts over an elaborate
  generic entity-component-system (ECS) framework. Do not build a
  generic engine before building gameplay, and keep game-specific
  classes such as Scout or Tank out of the kernel.
- Version rules, scenarios, controller builds and state schemas.
  Benchmarking controllers may also need seeded controller randomness
  and controlled external inputs.
- Keep transport and language choices separable from the controller
  protocol.
- Keep any user interface thin, and avoid distributed architecture
  until something needs it.

The diagram shows where the planned parts would attach. Boxes marked
"planned" and dashed arrows do not exist. Notice that both planned
parts sit outside the server's tick path: neither needs a change to how
a tick is computed.

```mermaid
flowchart TD
  P[Player] --> CL[Client: CLI and SDK]
  CL --> S[Server: HTTP API and scheduler]
  S --> T[Tick path: runtime, rules, kernel]
  T --> D[(World database)]
  S --> O[Home base observation]
  O --> CL
  O -.-> H["History of past observations (planned)"]
  H -.-> UI["Browser view (planned)"]
  UI -.-> P
  P -.-> L["Laboratory runner (planned)"]
  L -.-> M["Isolated simulations (planned)"]
  M -.-> R["Experiment reports (planned)"]
  R -.-> P
```

### Laboratory

The laboratory is the planned tool for running one controller across
many simulated scenarios and comparing the results. The intent:

- It reuses the same kernel, rules and tick staging as the live world,
  which is why those packages do not depend on storage or the server.
- A laboratory run never changes the live world's state, resources or
  random numbers, and never reveals anything about the live world that
  the player has not observed. A laboratory scenario may use a
  different ruleset that stands for what the player believes the rules
  to be.
- Runs start from comparable states with matched sets of seeds, share no
  mutable state, and can be run in parallel.
- Reports give sample counts, distributions and failure cases as well as
  averages, keep tuning seeds apart from held-out evaluation seeds, are
  machine-readable, and allow an interesting failure to be replayed.

Until it exists, the example programs and the records under
`docs/records/experiments/` play this role by hand.

### History and a browser view

Players can read the present and not the past. The plan is to keep what
the home base observed on earlier ticks and to show it, first through
the API and later in a browser.

Any such view follows the same rule as the current API: it is filtered
on the server by what the player's civilization could know. A browser
view is not a privileged channel into hidden state, and tools for
Axium's developers stay separate from the player's interface.

The design also describes an in-game archive called the Obelisk, which
would carry a civilization's knowledge across a reset
([Game design](DESIGN.md)). It is a game mechanic. It is not a
replacement for an operator's backups, and it would not read the
database's checkpoints.

### Running code the operator does not trust

Before a server accepts controllers from people the operator does not
trust, controller execution needs real isolation: a process or container
boundary, resource limits, restricted file and network access, and
secrets kept out of reach. Filtering at the API is not enough.

Host limits such as the one-second deadline protect the real machine and
are meant to be generous and predictable. Limits that belong to the
game, such as simulated energy, storage, bandwidth or computing power,
are separate design decisions and should exist only where they give the
player an interesting trade-off. Avoid arbitrary caps on source code.

The controller protocol is language-neutral, although publishing through
the server accepts Python files only today.

### Mechanics written by players

Rule code is trusted and fixed for a run. Letting players install their
own mechanics would need versioning, resource accounting, isolation,
validation, permissions and a migration policy. None of that is to be
built until play shows a need for it.

### Scale

The target is one self-hosted server with one player, built on Python,
SQLite, FastAPI and Docker Compose with no external services. Several
players, trust between them, availability, splitting a world across
machines and computer-run civilizations are later concerns. Python
comes first; another language such as Rust would be introduced only for
a measured need.

Some tools have been proposed for later work and not adopted:
Hypothesis for property-based tests, Typer for command-line parsing,
WebSockets for live updates, and TypeScript, React and Canvas for a
browser view. Choose versions and check compatibility when the feature
that needs one is built.
