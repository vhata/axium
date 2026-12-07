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

Milestone Zero, increment 0.9a adds SQLite durable sessions and transactional
restart recovery in `axium-persistence`. Shared session staging reuses the
existing kernel and rules transitions. Versioned explicit codecs preserve
world/RNG, allocator, integrity, wreckage, messages, active deployments,
private memories and previous outcomes; compact accepted-input history
replays without controllers. Durable software uses verified standalone
Python artifacts, with missing/changed software stopping continuation.
Read docs/PERSISTENCE.md for schema, hashes, transaction and recovery limits.
Combat-v1 still completes tick-start admitted operations before aggregate
damage, preserves structural remains and retires destroyed deployments.
Protocol 5 retains filtered observations. Read docs/DEVELOPMENT.md,
docs/KERNEL.md, docs/RULES.md, docs/SPATIAL.md, docs/SENSORS.md,
docs/RESOURCES.md, docs/COMMUNICATIONS.md, docs/COMBAT.md and
docs/CONTROLLERS.md for implemented contracts; run `bash scripts/check.sh`.
The Python 3.12 uv workspace uses Ruff, mypy and pytest. The generic kernel
remains unchanged. Controller execution is trusted local POSIX subprocesses,
not a sandbox. Movement, resource contention and manufacturing retain their
starting-state guarantees. Production coordination/scheduling (0.9b), player
management (0.9c), historical projections (0.9d) and isolated laboratory
execution (0.9e) remain proposed subsequent increments. FastAPI and Docker
Compose are selected for later implementation. Computational hardware,
transferable inventories, routing, remote deployment and multiplayer remain
future work. Keep authoritative storage and registries inside trusted code.
Continue with the smallest useful increment, not the full roadmap.
