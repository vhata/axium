# Instructions for coding agents working on Axium

Read README.md and docs/VISION.md before substantive work; consult DESIGN.md, ARCHITECTURE.md, DECISIONS.md and ROADMAP.md for the relevant task. These documents are the source of current project intent, not proof that any feature has been implemented. Read [Gameplay scenarios](docs/GAMEPLAY_SCENARIOS.md) when working on gameplay or player-facing boundaries; they are illustrative design tests, not mandatory features. Consult [Development history](docs/DEVELOPMENT_HISTORY.md) for prior milestone acceptance context. Keep consequential decisions, unresolved questions and deferred review findings in their existing authoritative documents rather than relying on chat history.

<!-- docket:begin -->

## Docket

This project is run with docket. Read [docket/CONTRACT.md](docket/CONTRACT.md) before any work; it is the authoritative workflow, and this section records only this project's settings. The installer keeps this section current: the text above the list is rewritten on every run, the list keeps the values this project has set, and the section may sit anywhere in this file.

- Queue areas: `[ENGINE]`, `[RULES]`, `[TOOLING]`, `[DOCS]`.
- Concurrency cap: at most two heavy builds or simulation batches at once; independent lightweight checks may run in parallel.
- Merging and releases: the user merges, releases and deploys unless explicitly delegated in the current session; retain incremental, coherent commits during development and use linear history.
- Optional pieces in force: review ledger and staged TODO queue; the first full codebase review is a separate requested task. The roadmap is direction, not a claimable queue. Stacked PR workflows and scheduled extended validation are deferred until needed.
- Environment: use uv-managed Python 3.12 environments per worktree, with the shared lockfile. The current product is headless and uses trusted local rules; no server or external services are needed. Confirm billable resources before provisioning them.

<!-- docket:end -->

## Development priorities

- Build playable vertical slices; do not implement future ambitions merely because they appear in documentation.
- Treat accepted decisions as constraints. Proposed designs are candidates; record material changes and their rationale. Ask or explicitly surface trade-offs when a decision would alter the game's identity.
- Keep the engine headless and deterministic where practical. Test seed reproducibility and action-trace replay.
- Separate authoritative state from player-visible observations. Never bypass fog of war or simulated disconnection for convenience in player APIs.
- Keep controllers independent of engine internals and components discoverable. Do not hard-code unit classes.
- Do not impose source-size caps or contrived programming restrictions. Operational constraints should create interesting decisions, not tedious work.
- Keep example controllers readable; use them as actual playable software and regression cases.
- Do not mistake a trusted local prototype for an untrusted-code sandbox. Document limitations. Never run arbitrary external code with engine privileges or expose secrets.
- Avoid gratuitous abstractions, frameworks, dependencies and distributed infrastructure. Prefer small testable changes.

## Workflow

For a nontrivial task: state the intended change and relevant assumptions, implement the smallest useful increment, run appropriate tests, report results and limitations, and update documentation when behaviour or decisions change. Preserve unresolved issues in OPEN_QUESTIONS.md or a backlog rather than silently inventing product policy.

Use [Quality](docs/QUALITY.md) for the current checks, hooks and review inputs. An explicit user instruction to keep a change local takes precedence over the normal PR workflow: retain its description, independent review and state in `.docket/`, and do not publish or land it without authorization.

For gameplay experiments: record controller versions, scenario/ruleset versions, seed sets, sample size, metrics and known limitations. Compare candidates under equivalent conditions; do not cherry-pick seeds or equate a simulation win with live-world certainty.

## Important separation

There are two kinds of code: the game implementation and the player's controller software. The latter must use only legitimate gameplay interfaces. A strategy that succeeds by reading authoritative state, changing engine internals or bypassing game constraints is not a valid demonstration of player success.

## Current status

Milestone Zero, increment 0.6 adds nonblocking base/deposit fixtures, finite matter, batteries, gathering, charging and manufacturing with explicit tick-start admission. Protocol v3 exposes own resources and hardware-gated local contacts; navigation and return policies remain standalone player software. The generic kernel is unchanged. Read docs/DEVELOPMENT.md, docs/KERNEL.md, docs/RULES.md, docs/SPATIAL.md, docs/SENSORS.md, docs/RESOURCES.md and docs/CONTROLLERS.md for implemented contracts; run `bash scripts/check.sh` for local checks. The Python 3.12 uv workspace uses Ruff, mypy and pytest. Controller execution is trusted local POSIX subprocesses, not a sandbox; the example coordinator binds actors and commits world, memory and outcomes together. Movement and spawning reject all destination contenders and entry into tick-start blocking occupants; nonblocking fixtures permit co-location. Resource actions reserve starting balances and capacity, and each actor gets at most one otherwise-valid action per tick. The broader First Contact loop, combat and mutable-world policies, radio, multiplayer ownership and durable storage remain future work. SQLite, FastAPI and Docker Compose are selected for later implementation. Keep authoritative state and registries inside trusted code. Continue with the smallest useful increment of Slice A, not the full roadmap.
