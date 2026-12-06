# Development

## Setup and checks

The workspace uses Python 3.12 and uv 0.12.17, matching CI. Install these prerequisites before running the commands in [README](../README.md). `bash scripts/setup.sh` synchronizes the locked workspace: it creates `.venv`, installs the engine and rules packages in editable mode, and installs the development tools and tracked repository hooks. No shell activation is needed when using `uv run`.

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

Tests import the installed packages, without a `PYTHONPATH` workaround. Pytest rejects unknown configuration/markers, treats warnings as errors and fails if no tests are collected. Ruff handles formatting and lint; mypy checks both packages, their tests, examples and workflow Python in strict mode. The test gate also runs the standard-library workflow regression suite in disposable Git repositories; use `bash scripts/test-workflow.sh` to run it alone. The engine has no runtime dependencies; rules depends only on the engine. Hypothesis is deferred until generated cases add value beyond the present explicit seed/trace tests.

Dependency changes use `uv add --dev <tool>` or `uv add --package axium-engine <dependency>` and include the resulting `uv.lock` change. Run the full check script after changing dependencies. The build backend is separately pinned in the member's `pyproject.toml`; the workspace lock does not lock isolated build dependencies.

## Hooks and workflow checks

Setup sets repository-local `core.hooksPath` to `.githooks`. This relative path lets each linked worktree use its own tracked hooks, although the Git setting is shared by the repository. Setup refuses to replace a different effective hook path or shadow active default hooks. Resolve any reported conflict explicitly before rerunning it. For dependency synchronization alone, use `uv sync --locked --all-packages`.

Pre-commit checks staged Python with Ruff and validates queues and Markdown links in a complete index snapshot, including staged configuration. It does not format files or alter partial staging. Pre-push runs type checking and the product/workflow tests against the working tree; CI checks the pushed revision. Run `bash scripts/check.sh` before review, plus `bash docket/scripts/ci.sh` for queue and link checks. The hygiene CI job also validates PR descriptions on PR events.

See [Quality](QUALITY.md) for the gate table, review inputs, evidence limits and current hosting settings. Hook installation does not change GitHub settings or run a full codebase review.

## Package responsibilities

`packages/engine` contains the kernel; `packages/rules` adds typed component state, deterministic entity allocation, registered actions and the first grid terrain/movement ruleset. The remaining boundaries below implement D032's direction as packages gain actual code; they are not empty placeholder packages or separate services.

| Package / import | Responsibility and dependency boundary | Status |
|---|---|---|
| `axium-engine` / `axium_engine` | Authoritative transitions, logical clock, RNG and internal events. Standard library only; never imports player, transport or infrastructure packages. | Implemented |
| `axium-rules` / `axium_rules` | Game state, components and trusted mechanics using engine contracts. Depends on `axium-engine`; see [Rules](RULES.md). | Entity/component state, registered actions and grid movement implemented |
| `axium-protocol` / `axium_protocol` | Language-neutral player-facing message schemas; no authoritative engine internals. | Deferred |
| `axium-runtime` / `axium_runtime` | Controller execution using bounded protocol inputs/outputs. Does not grant controllers engine access. | Deferred |
| `axium-server` / `axium_server` | Scheduling, authority, observation filtering, persistence and management transport; composes engine, rules and runtime. | Deferred |
| `axium-sdk` / `axium_sdk` | Player-facing client/controller helpers using the protocol, not engine state. | Deferred |
| `axium-laboratory` / `axium_laboratory` | Isolated simulations, scenario batches and reports using engine/rules. | Deferred |
| `axium-cli` / `axium_cli` | Command-line entry points for management and experiments. | Deferred |

The kernel's generic state/input parameters keep entity and action knowledge in the rules package. Rules supplies immutable state and prepared internal inputs through the existing transition seam. `examples/clock.py`, `examples/entities.py` and `examples/grid.py` are trusted developer code, not player controllers. Run `uv run --no-sync python examples/grid.py` for the seeded terminal scenario; [Spatial rules](SPATIAL.md) documents its movement policy and seed boundary. To add a rule, explicitly define its immutable component/argument types and register its capabilities, validator and effect; see [Rules](RULES.md). No engine edit or code discovery is needed.

## Current validation scope

Kernel tests use synthetic integer/tuple state. Rules tests exercise canonical entity/component state, capability changes, malformed and unavailable actions, ordered outcomes, accepted-input replay and snapshot continuation of both entity allocation and randomness. Additional trusted definitions in tests demonstrate extension without kernel changes. Fresh-process tests vary Python hash seeds and registry/component insertion order; failure tests cover both expected per-action rejection and whole-tick rollback after earlier actions allocate entities and consume RNG.

Spatial tests also cover strict terrain/coordinate construction, reproducible generation, obstacles and occupancy, capabilities, destination competition, swaps/rotations, duplicate movement and delayed entry into vacated cells. Input permutations preserve final states and actor outcomes; accepted spatial traces and snapshots retain terrain. Failure probes verify whole-tick rollback after movement and RNG/entity allocation.

These are local synthetic contracts, not evidence of a playable economy, durable recovery, player filtering, controller determinism or cross-version replay. The separate illustrative label/counter rules remain sequential; the grid ruleset defines only the documented initial movement policy. Combat, mixed spatial mutations and resource mechanics remain future work.
