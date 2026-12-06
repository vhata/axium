# Axium

Axium is a persistent, programmable world in which players build autonomous civilizations, send expeditions into dangerous environments, and improve their systems through experimentation, discovery and invention.

The player writes software (directly or with coding agents), rather than micromanaging units. The world continues independently of the player. Failure produces information, and both the player's software and civilization progress over time.

**Status:** Milestone Zero, increment 0.1 has a headless logical clock and deterministic simulation kernel. Gameplay, persistence and player interfaces remain future work.

## Development setup

Use Python 3.12 and uv 0.12.17. From the repository root:

```bash
uv sync --locked --all-packages
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy
uv run --no-sync pytest
uv build --all-packages
```

The root uv workspace shares its virtualenv, development tools and lockfile across packages. Tests exercise the installed engine package. See [Kernel](docs/KERNEL.md) for transition semantics, deterministic replay and the trusted immutable-data contract.

## Start here

- [Vision](docs/VISION.md): the experience we want to create.
- [Design](docs/DESIGN.md): agreed mechanics and proposed refinements.
- [Architecture](docs/ARCHITECTURE.md): ratified engineering direction.
- [Decisions](docs/DECISIONS.md): decision log and rationale.
- [Roadmap](docs/ROADMAP.md): First Contact, our first playable milestone.
- [Open questions](docs/OPEN_QUESTIONS.md): unresolved choices and future possibilities.
- [Agent instructions](AGENTS.md): how coding agents should work on Axium.

The name Axium refers to the persistent world; its use as the game's public title is provisional. Other working terminology includes Obelisk, Gates, Expeditions, Laboratory and First Contact.
