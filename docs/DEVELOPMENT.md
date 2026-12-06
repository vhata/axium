# Development

## Setup and checks

The workspace uses Python 3.12 and uv 0.12.17, matching CI. Install these prerequisites before running the commands in [README](../README.md). `uv sync --locked --all-packages` creates the root `.venv`, installs the engine and rules packages in editable mode and installs the development tools. No shell activation is needed when using `uv run`.

To select an existing Python 3.12 installation explicitly, add `--python /path/to/python3.12` to the sync command. Project commands then run inside `.venv` through uv.

The root is a non-distributed workspace project. Each implemented package has its own `pyproject.toml` and `src` layout. All members share the root `.venv`, development tools and committed `uv.lock`. Include `--all-packages` when syncing: the root is not an application that depends on every member. This follows uv's [workspace model](https://docs.astral.sh/uv/concepts/projects/workspaces/).

```bash
# The same gate used by GitHub Actions on pull requests and main pushes:
bash scripts/check.sh

# Focused checks after setup:
uv run --no-sync pytest
uv run --no-sync mypy
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .

# Apply formatting:
uv run --no-sync ruff format .

# Build each implemented package as a wheel and source distribution:
uv build --all-packages
```

Tests import the installed packages, without a `PYTHONPATH` workaround. Pytest rejects unknown configuration/markers, treats warnings as errors and fails if no tests are collected. Ruff handles formatting and lint; mypy checks both packages, their tests and the examples in strict mode. The engine has no runtime dependencies; rules depends only on the engine. Hypothesis is deferred until generated cases add value beyond the present explicit seed/trace tests.

Dependency changes use `uv add --dev <tool>` or `uv add --package axium-engine <dependency>` and include the resulting `uv.lock` change. Run the full check script after changing dependencies. The build backend is separately pinned in the member's `pyproject.toml`; the workspace lock does not lock isolated build dependencies.

## Package responsibilities

`packages/engine` contains the kernel; `packages/rules` adds typed component state, deterministic entity allocation and registered action validation/resolution. The remaining boundaries below implement D032's direction as packages gain actual code; they are not empty placeholder packages or separate services.

| Package / import | Responsibility and dependency boundary | Status |
|---|---|---|
| `axium-engine` / `axium_engine` | Authoritative transitions, logical clock, RNG and internal events. Standard library only; never imports player, transport or infrastructure packages. | Implemented |
| `axium-rules` / `axium_rules` | Game state, components and trusted mechanics using engine contracts. Depends on `axium-engine`; see [Rules](RULES.md). | Entity/component state and registered actions implemented |
| `axium-protocol` / `axium_protocol` | Language-neutral player-facing message schemas; no authoritative engine internals. | Deferred |
| `axium-runtime` / `axium_runtime` | Controller execution using bounded protocol inputs/outputs. Does not grant controllers engine access. | Deferred |
| `axium-server` / `axium_server` | Scheduling, authority, observation filtering, persistence and management transport; composes engine, rules and runtime. | Deferred |
| `axium-sdk` / `axium_sdk` | Player-facing client/controller helpers using the protocol, not engine state. | Deferred |
| `axium-laboratory` / `axium_laboratory` | Isolated simulations, scenario batches and reports using engine/rules. | Deferred |
| `axium-cli` / `axium_cli` | Command-line entry points for management and experiments. | Deferred |

The kernel's generic state/input parameters keep entity and action knowledge in the rules package. Rules supplies immutable state and prepared internal inputs through the existing transition seam. `examples/clock.py` and `examples/entities.py` are trusted developer code, not player controllers. To add a rule, explicitly define its immutable component/argument types and register its capabilities, validator and effect; see [Rules](RULES.md). No engine edit or code discovery is needed.

## Current validation scope

Kernel tests use synthetic integer/tuple state. Rules tests exercise canonical entity/component state, capability changes, malformed and unavailable actions, ordered outcomes, accepted-input replay and snapshot continuation of both entity allocation and randomness. Additional trusted definitions in tests demonstrate extension without kernel changes. Fresh-process tests vary Python hash seeds and registry/component insertion order; failure tests cover both expected per-action rejection and whole-tick rollback after earlier actions allocate entities and consume RNG.

These are local synthetic contracts, not evidence of a playable economy, durable recovery, player filtering, controller determinism or cross-version replay. The illustrative label/counter rules intentionally establish no movement, combat or resource policy.
