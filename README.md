# Axium

Axium is a persistent, programmable world in which players build autonomous civilizations, send expeditions into dangerous environments, and improve their systems through experimentation, discovery and invention.

The player writes software (directly or with coding agents), rather than micromanaging units. The world continues independently of the player. Failure produces information, and both the player's software and civilization progress over time.

**Status:** Milestone Zero, increment 0.3. The rules layer now adds seeded square terrain and simultaneous four-direction movement to entities, typed components and registered actions. A terminal demonstration exercises obstacles and movement conflicts; the playable expedition loop, controller runtime, persistence service and player interface remain future work.

## Run locally

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.12.17 (the version used by CI). From the repository root:

```bash
bash scripts/setup.sh
uv run --no-sync python examples/clock.py
uv run --no-sync python examples/entities.py
uv run --no-sync python examples/grid.py
bash scripts/check.sh
```

Setup installs the locked development environment and repository hooks. The clock example advances an empty world through three logical ticks. The entities example composes an entity from a label and counter, executes registered actions, then reports a rejection after the required component is removed. The grid example renders a seeded world and demonstrates successful steps, obstacles, boundaries and simultaneous movement conflicts. These are trusted developer demonstrations, with complete authoritative state rather than player observations. The check script runs formatting, lint, strict type checking, product and workflow tests, and builds for both packages.

See [Development](docs/DEVELOPMENT.md) for the workspace layout, [Kernel](docs/KERNEL.md) for the transition contract and [Rules](docs/RULES.md) for entities, components and actions, and [Spatial rules](docs/SPATIAL.md) for terrain and movement policy.

## Start here

- [Vision](docs/VISION.md): the experience we want to create.
- [Design](docs/DESIGN.md): agreed mechanics and proposed refinements.
- [Architecture](docs/ARCHITECTURE.md): ratified engineering direction.
- [Decisions](docs/DECISIONS.md): decision log and rationale.
- [Roadmap](docs/ROADMAP.md): First Contact, our first playable milestone.
- [Open questions](docs/OPEN_QUESTIONS.md): unresolved choices and future possibilities.
- [Agent instructions](AGENTS.md): how coding agents should work on Axium.

The name Axium refers to the persistent world; its use as the game's public title is provisional. Other working terminology includes Obelisk, Gates, Expeditions, Laboratory and First Contact.
