# Development

## Setup and checks

The workspace uses Python 3.12 and uv 0.12.17, matching CI. Install these prerequisites before running the commands in [README](../README.md). `uv sync --locked --all-packages` creates the root `.venv`, installs the engine in editable mode and installs the development tools. No shell activation is needed when using `uv run`.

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

Tests import the installed package, without a `PYTHONPATH` workaround. Pytest rejects unknown configuration/markers, treats warnings as errors and fails if no tests are collected. Ruff handles formatting and lint; mypy checks the engine, tests and example in strict mode. There are no engine runtime dependencies. Hypothesis is deferred until generated cases add value beyond the present explicit seed/trace tests.

Dependency changes use `uv add --dev <tool>` or `uv add --package axium-engine <dependency>` and include the resulting `uv.lock` change. Run the full check script after changing dependencies. The build backend is separately pinned in the member's `pyproject.toml`; the workspace lock does not lock isolated build dependencies.

## Package responsibilities

`packages/engine` contains the kernel; `packages/rules` adds typed component state and deterministic entity allocation on top of it. The remaining boundaries below implement D032's direction as packages gain actual code; they are not empty placeholder packages or separate services.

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

The generic state/input type parameters in the kernel avoid inventing entity or action schemas before gameplay. They are not an extension registry. Rules must supply immutable data and an explicit transition; `examples/clock.py` is trusted developer code, not a player controller.

## Current validation scope

The tests use synthetic integer/tuple state, ordered input traces and diagnostic events. They exercise seed reproducibility, RNG isolation, manual/batched execution equivalence, same-runtime snapshot continuation, failure recovery and replay across fresh processes with different Python hash seeds. These establish the kernel contract for deterministic trusted rules; they do not prove future mechanics, storage, player filtering, controller determinism or cross-version replay.
