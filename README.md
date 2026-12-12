# Axium

Axium is a game you play by writing programs. A server runs a small
persistent world, and each unit in it is driven by a Python program you
write. Your units keep working while you are away; you come back, look at
what happened and improve the software. You can write that software
yourself or with a coding agent.

It is an early prototype: one small world, played from the command line
on your own machine. [What exists today](docs/STATUS.md) lists what is
built and what is planned.

## Try it

The documentation is published at **<https://axium.vhata.net/>**.

1. [How Axium works](docs/CONCEPTS.md) explains the ideas in a few
   minutes.
2. [Your first controller](docs/GETTING_STARTED.md) walks through starting
   a world, looking at it and deploying a program that builds a new unit.

To host a world for longer than the tutorial, see
[Install and run a world](docs/SERVER.md).

Axium runs player programs with your user's permissions and has no
sandbox. Run it locally with code you trust; see
[Trust and safety](docs/CONCEPTS.md#trust-and-safety).

## Work on Axium

You need Python 3.12 and
[uv](https://docs.astral.sh/uv/getting-started/installation/) 0.12.17 or a
later 0.12 release, on macOS or Linux. From the repository root:

```bash
bash scripts/setup.sh   # install the locked environment and this repo's git hooks
bash scripts/check.sh   # check formatting, lint, type-check, test and build all packages
```

`setup.sh` sets this repository's `core.hooksPath` to `.githooks`. If you
only want the dependencies, run `uv sync --locked --all-packages`
instead.

The `examples/` directory has small programs that show one mechanic each.
Run them from the repository root after setup:

| Command | Shows |
| --- | --- |
| `uv run --no-sync python examples/clock.py` | Ticks and the simulation kernel |
| `uv run --no-sync python examples/entities.py` | Entities, components and actions |
| `uv run --no-sync python examples/grid.py` | A grid world with movement conflicts |
| `uv run --no-sync python -m examples.controller_grid` | Controllers running as separate programs |
| `uv run --no-sync python -m examples.exploration_grid` | Exploring with and without a camera |
| `uv run --no-sync python -m examples.resource_grid` | Gathering, energy and manufacturing |
| `uv run --no-sync python -m examples.communication_grid` | Radio and losing contact |
| `uv run --no-sync python -m examples.reliable_radio` | Retrying a radio report and counting it once |
| `uv run --no-sync python -m examples.combat_grid` | Damage, recovery and repair |
| `uv run --no-sync python -m examples.persistence_grid` | Saving a world and restarting it |

If a command fails with `No module named ...` or `Failed to spawn`, the
environment is out of date: run `uv sync --locked --all-packages` again.

Where to read next:

- [Development setup](docs/DEVELOPMENT.md) and [Architecture](docs/ARCHITECTURE.md)
  for the code layout.
- [Vision](docs/VISION.md), [Game design](docs/DESIGN.md) and
  [Roadmap](docs/ROADMAP.md) for where the game is going.
- [Decisions](docs/DECISIONS.md) and
  [Development history](docs/DEVELOPMENT_HISTORY.md) for why things are
  the way they are.
- [AGENTS.md](AGENTS.md) for coding agents working in this repository.

Axium is released under the [MIT licence](LICENSE).
