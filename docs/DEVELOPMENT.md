# Development

## Setup and checks

The workspace uses Python 3.12 and uv 0.12.17, matching CI. Install these prerequisites before running the commands in [README](../README.md). `bash scripts/setup.sh` synchronizes the locked workspace: it creates `.venv`, installs all seven packages in editable mode, and installs the development tools and tracked repository hooks. No shell activation is needed when using `uv run`. Controller execution currently supports macOS/Linux.

To select an existing Python 3.12 installation explicitly, run `bash scripts/setup.sh --python /path/to/python3.12`. Project commands then run inside `.venv` through uv.

The root is a non-distributed workspace project. Each implemented package has its own `pyproject.toml` and `src` layout. All members in a worktree share its root `.venv`, development tools and committed `uv.lock`; each worktree has its own environment. Include `--all-packages` when syncing: the root is not an application that depends on every member. This follows uv's [workspace model](https://docs.astral.sh/uv/concepts/projects/workspaces/).

```bash
# The same gate used by GitHub Actions on pull requests and main pushes:
bash scripts/check.sh

# Focused checks after setup:
bash scripts/test.sh
bash scripts/typecheck.sh
bash scripts/lint.sh
bash scripts/fmt-check.sh

# Apply formatting:
uv run --no-sync ruff format .

# Build each implemented package as a wheel and source distribution:
bash scripts/build.sh
```

Tests import the installed packages, without a `PYTHONPATH` workaround. Pytest rejects unknown configuration/markers, treats warnings as errors and fails if no tests are collected. Ruff handles formatting and lint; mypy checks all packages, their tests, examples and workflow Python in strict mode. The test gate also runs the standard-library workflow regression suite in disposable Git repositories; use `bash scripts/test-workflow.sh` to run it alone. Engine and protocol have no runtime dependencies. Rules depends on engine and protocol; runtime depends only on protocol. Persistence composes all four and owns SQLite, durable codecs and the shared session staging seam. Hypothesis is deferred until generated cases add value beyond the present explicit seed/trace tests.

Dependency changes use `uv add --dev <tool>` or `uv add --package axium-engine <dependency>` and include the resulting `uv.lock` change. Run the full check script after changing dependencies. The build backend is separately pinned in the member's `pyproject.toml`; the workspace lock does not lock isolated build dependencies.

## Documentation preview

The optional static site uses the pinned `docs` dependency group. See
[Documentation](DOCUMENTATION.md#build-and-preview-the-site) for
local build, preview, source mapping and validation commands. These commands
do not alter the product gates or publish a site.

## Hooks and workflow checks

Setup sets repository-local `core.hooksPath` to `.githooks`. This relative path lets each linked worktree use its own tracked hooks, although the Git setting is shared by the repository. Setup refuses to replace a different effective hook path or shadow active default hooks. Resolve any reported conflict explicitly before rerunning it. For dependency synchronization alone, use `uv sync --locked --all-packages`.

Pre-commit checks staged Python with Ruff and validates queues and Markdown links in a complete index snapshot, including staged configuration. It does not format files or alter partial staging. Pre-push runs type checking and the product/workflow tests against the working tree; CI checks the pushed revision. Run `bash scripts/check.sh` before review, plus `bash docket/scripts/ci.sh` for queue and link checks. The hygiene CI job also validates PR descriptions on PR events.

See [Quality](QUALITY.md) for the gate table, review inputs, evidence limits and current hosting settings. Hook installation does not change GitHub settings or run a full codebase review.

## Package responsibilities

The seven implemented packages cover the kernel, trusted rules and their observation/action adapter, independent protocol messages, local subprocess execution, durable session recovery, management serving and an independent player client. The remaining boundaries below implement D032's direction as packages gain actual code; they are not empty placeholder packages or separate services.

| Package / import | Responsibility and dependency boundary | Status |
|---|---|---|
| `axium-engine` / `axium_engine` | Authoritative transitions, logical clock, RNG and internal events. Standard library only; never imports player, transport or infrastructure packages. | Implemented |
| `axium-rules` / `axium_rules` | Game state, components and trusted mechanics using engine contracts, plus explicit own-state, camera, local-contact and recipient-only radio protocol projection. Depends on engine and protocol; see [Rules](RULES.md). | Entities, movement, cameras, resources, manufacturing, radio, damage, combat, recovery, repair and trusted adapter implemented |
| `axium-protocol` / `axium_protocol` | Language-neutral messages and strict JSON validation; standard library only, no authoritative engine internals. | Version 5 implemented |
| `axium-runtime` / `axium_runtime` | Trusted local POSIX execution using bounded protocol I/O. Depends only on protocol; receives no authoritative state. | Subprocess execution implemented; not a sandbox |
| `axium-persistence` / `axium_persistence` | Complete durable sessions, explicit codecs, ordered journal, checkpoint verification and transactional publication; composes engine, rules, protocol and runtime. Contains shared single-tick staging; see [Persistence](PERSISTENCE.md). | Implemented for supported built-in rules and pinned standalone Python software |
| `axium-server` / `axium_server` | Single owner thread, monotonic scheduling, authenticated operational/player FastAPI transport, immutable artifacts, home-base access, explicit starter initialization and local process lifecycle; composes existing authority, runtime and persistence. See [Server](SERVER.md). | Implemented for one trusted local world/process |
| `axium-client` / `axium_client` | Player HTTP SDK and JSON CLI (`axium`); standard library only, no authoritative or controller-runtime dependencies. See [Player workflow](PLAYER.md). | Implemented |
| `axium-laboratory` / `axium_laboratory` | Isolated simulations, scenario batches and reports using engine/rules. | Deferred |

The kernel's generic state/input parameters keep entity and action knowledge in the rules package. Rules supplies immutable state and prepared internal inputs through the existing transition seam. `examples/clock.py`, `examples/entities.py` and `examples/grid.py` are trusted developer code, not player controllers. Run `uv run --no-sync python examples/grid.py` for the seeded terminal scenario; [Ruleset internals](RULESETS.md#grid-and-movement) documents its movement policy and seed boundary. To add a rule, explicitly define its immutable component/argument types and register its capabilities, validator and effect; see [Rules](RULES.md). No engine edit or code discovery is needed.

Run `uv run --no-sync python -m examples.controller_grid` for autonomous movement and `uv run --no-sync python -m examples.exploration_grid` for the matched camera comparison documented in the [exploration record](records/experiments/EXPLORATION.md). Run
`uv run --no-sync python -m examples.resource_grid` for the gathering,
return-energy and manufacturing demonstration in the [resource expedition record](records/experiments/RESOURCE_EXPEDITION.md). `examples/controller_grid.py` delegates trusted staging to `axium_persistence.session`; `examples/controllers/wander.py` is the separate player program, requiring only Python's standard library. Protocol schema, software/deployment identity, filtered observations, execution limits and atomic memory publication are documented in [Controllers](CONTROLLERS.md). Adding a controller-callable action requires an explicit trusted conversion; registry membership alone grants no protocol access. The server owns production orchestration around this same durable transition path.

## Current validation scope

Kernel tests use synthetic integer/tuple state. Rules tests exercise canonical entity/component state, capability changes, malformed and unavailable actions, ordered outcomes, accepted-input replay and snapshot continuation of both entity allocation and randomness. Additional trusted definitions in tests demonstrate extension without kernel changes. Fresh-process tests vary Python hash seeds and registry/component insertion order; failure tests cover both expected per-action rejection and whole-tick rollback after earlier actions allocate entities and consume RNG.

Spatial tests also cover strict terrain/coordinate construction, reproducible generation, obstacles and occupancy, capabilities, destination competition, swaps/rotations, duplicate movement and delayed entry into vacated cells. Input permutations preserve final states and actor outcomes; accepted spatial traces and snapshots retain terrain. Failure probes verify whole-tick rollback after movement and RNG/entity allocation.

Controller tests exercise strict message validation, real subprocess transport, output/deadline limits, crash and cleanup behavior, independent memories, actor binding and own-only observation filtering. Integration tests verify shared tick-start observations, movement conflicts, accepted-input replay, Session continuation and rollback of world/RNG/memory/outcomes after trusted failures. The standalone controller is tested in fresh Python processes without site packages.

Resource tests cover conservation, charging, depleted batteries, cargo/storage
capacity, simultaneous extraction/transfers, shared move/spawn competition,
manufacturing allocation and nonblocking fixtures. Protocol and controller
tests check hardware-gated contact quantities, remote-state noninterference,
return reserves and the new-unit deployment boundary.

Radio tests cover range and hardware, separate action allowances, silent
recipient failures, delayed delivery/expiry, starting-state movement,
pending and received snapshot continuation, accepted-input replay and
Session rollback. Independent player tests cover heartbeat age, stale
telemetry, remembered navigation, resource-aware fallback and reconnection.

These gameplay tests establish local synthetic contracts, not a balanced economy, arbitrary controller determinism, security isolation or cross-version replay. Durable recovery has separate process-boundary evidence below. Camera tests cover range, occlusion, boundaries, deterministic projection and hidden-state noninterference. Standalone exploration and integration tests cover remembered maps, absent hardware, shared sensory ticks and transactional rollback. Multiplayer permissions remain future mechanics. The separate illustrative label/counter rules remain sequential; the grid ruleset defines the documented movement policy, and resource-v1
adds explicit tick-start admission for resource actions and spawning.
Combat-v1 retains those guarantees while adding aggregate component damage,
optional structural loss, explicit protection, finite recovery, repair and
receiver survival. Integration tests cover deployment retirement and continued
autonomy after radio loss. Run `uv run --no-sync python -m examples.combat_grid`
for the matched encounter and lethal lifecycle example; see the [combat encounter record](records/experiments/COMBAT_ENCOUNTER.md).
Mutable terrain, transferable hardware and computation loss remain future work.


## Durable restart demonstration

```bash
uv run --no-sync python -m examples.persistence_grid
```

The demonstration owns temporary SQLite stores and uses the existing combat
encounter. Separate Python processes commit, recover and continue the same
controller deployments. It compares complete sessions with uninterrupted
execution, verifies controller-free accepted-input replay and injects process
termination before commit and after commit before publication. See
[Persistence](PERSISTENCE.md) for storage, compatibility and failure semantics.
This is developer validation, not a player CLI or historical query interface.

Focused persistence tests cover strict codecs and hashes, journal ordering,
corruption, transactions, unavailable software and recorded continuation;
example integration tests exercise actual process restarts with pending radio,
damage, retirement, material transfers and manufacturing allocation. The full
gate includes this package's tests, strict typing and wheel/source builds.

## Live service and lifecycle demonstration

[Server](SERVER.md) documents explicit world initialization, local serving,
Compose volumes, operational HTTP commands, pause and interval persistence,
and failure recovery. Run `uv run --no-sync python -m examples.server_lifecycle`
for a real local process demonstration and developer continuity checks.

Server tests use controllable monotonic clocks and synchronization barriers
for scheduling and races; HTTP tests check explicit operational/player schemas, authentication, responsive
liveness, command completion and disconnect handling. The package adds
FastAPI/Uvicorn runtime dependencies only at the outer server layer; core
packages remain independent. `httpx2` is a development dependency for API tests.

## Player development and validation

[Player workflow](PLAYER.md) documents the API, independent client package,
physical servicing, artifact identity and persistent engineering notes.
Copy `civilization-starter/` outside the checkout and use a client-only
Python 3.12 environment for its run/verify demonstration. The copied sources
use the language-neutral protocol and client; they never import authority.

Management tests cover mixed tick/revision recovery, durable retry receipts,
ambiguous commits, immutability, compatible memory retention, local eligibility,
manufactured units, home-only views, credentials and backlog persistence.
Scheduler tests use controlled clocks/barriers to ensure management traffic
cannot indefinitely starve ticks. Build all seven wheels/source distributions;
verify the client wheel alone outside the checkout. Keep developer continuity
hashes and private-memory comparisons separate from player-visible results.
