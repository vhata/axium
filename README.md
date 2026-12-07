# Axium

Axium is a persistent, programmable world in which players build autonomous civilizations, send expeditions into dangerous environments, and improve their systems through experimentation, discovery and invention.

The player writes software (directly or with coding agents), rather than micromanaging units. The world continues independently of the player. Failure produces information, and both the player's software and civilization progress over time.

**Status:** Milestone Zero, increment 0.8. Component damage changes operational capabilities and observations. Autonomous controllers can retreat, disable an opponent, continue with damaged hardware, recover finite wreckage material and obtain base-side repair. Attacks resolve from shared tick-start admission, with damage after admitted operations; explicit protection safeguards the central base. Protocol version 5 preserves private observations and transactional memories, including deployment retirement after structural failure. Durable persistence, server and player interface remain future work. Subprocess execution is not a security sandbox.

## Run locally

Use Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.12.17 (the version used by CI). From the repository root:

```bash
bash scripts/setup.sh
uv run --no-sync python examples/clock.py
uv run --no-sync python examples/entities.py
uv run --no-sync python examples/grid.py
uv run --no-sync python -m examples.controller_grid
uv run --no-sync python -m examples.exploration_grid
uv run --no-sync python -m examples.resource_grid
uv run --no-sync python -m examples.communication_grid
uv run --no-sync python -m examples.combat_grid
bash scripts/check.sh
```

Setup installs the locked development environment and repository hooks. The clock and entities examples demonstrate logical ticks and component-based actions. The grid example renders a seeded world with scripted movement conflicts. The controller example runs two independent instances of a standalone wandering program on macOS/Linux, continues after an intentional controller crash, then replays recorded accepted inputs without executing controllers; only the developer's terminal sees the full map. The exploration example compares matched blind and camera-equipped runs, separating developer, visible and remembered maps; see [Sensors](docs/SENSORS.md) for mechanics and reproducible results. The resource example compares prudent gathering with an expedition that ignores return energy, then demonstrates manufacturing and subsequent local deployment; see [Resources](docs/RESOURCES.md). The communication example compares a resilient return policy with waiting for contact in the same expedition, separating developer network diagnostics from the base's last-known telemetry; see [Communications](docs/COMMUNICATIONS.md). The combat example compares avoidance, incapacitation and destruction at a guarded deposit, with material recovery, repair and a separate lethal encounter; see [Combat](docs/COMBAT.md). The check script runs formatting, lint, strict type checking, product and workflow tests, and builds all four packages.

See [Development](docs/DEVELOPMENT.md) for the workspace layout, [Kernel](docs/KERNEL.md) for the transition contract, [Rules](docs/RULES.md) for entities and actions, [Spatial rules](docs/SPATIAL.md) for movement policy and [Controllers](docs/CONTROLLERS.md) for protocol, execution and memory semantics, and [Communications](docs/COMMUNICATIONS.md) for radio and disconnected autonomy.

## Start here

- [Vision](docs/VISION.md): the experience we want to create.
- [Design](docs/DESIGN.md): agreed mechanics and proposed refinements.
- [Gameplay scenarios](docs/GAMEPLAY_SCENARIOS.md): illustrative player experiences and design tests.
- [Architecture](docs/ARCHITECTURE.md): ratified engineering direction.
- [Decisions](docs/DECISIONS.md): decision log and rationale.
- [Roadmap](docs/ROADMAP.md): First Contact, our first playable milestone.
- [Development history](docs/DEVELOPMENT_HISTORY.md): milestone acceptance context.
- [Open questions](docs/OPEN_QUESTIONS.md): unresolved choices and future possibilities.
- [Agent instructions](AGENTS.md): how coding agents should work on Axium.

The name Axium refers to the persistent world; its use as the game's public title is provisional. Other working terminology includes Obelisk, Gates, Expeditions, Laboratory and First Contact.
