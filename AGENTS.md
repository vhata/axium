# Instructions for coding agents working on Axium

Read README.md and docs/VISION.md before substantive work; consult docs/DESIGN.md, docs/ARCHITECTURE.md, docs/DECISIONS.md and docs/ROADMAP.md for the relevant task. These documents are the source of current project intent, not proof that any feature has been implemented. Read [Gameplay scenarios](docs/GAMEPLAY_SCENARIOS.md) when working on gameplay or player-facing boundaries; they are illustrative design tests, not mandatory features. Consult [Development history](docs/DEVELOPMENT_HISTORY.md) for prior milestone acceptance context. Keep consequential decisions, unresolved questions and deferred review findings in their existing authoritative documents rather than relying on chat history.

<!-- docket:begin -->

## Docket

This project is run with docket. Read [docket/CONTRACT.md](docket/CONTRACT.md) before any work; it is the authoritative workflow, and this section records only this project's settings. The installer keeps this section current: the text above the list is rewritten on every run, the list keeps the values this project has set, and the section may sit anywhere in this file.

- Queue areas: `[ENGINE]`, `[RULES]`, `[TOOLING]`, `[DOCS]`.
- Concurrency cap: at most two heavy builds or simulation batches at once; independent lightweight checks may run in parallel.
- Merging and releases: the user merges, releases and deploys unless explicitly delegated in the current session; retain incremental, coherent commits during development and use linear history.
- Optional pieces in force: review ledger and staged TODO queue; the first full codebase review is a separate requested task. The roadmap is direction, not a claimable queue. Stacked PR workflows and scheduled extended validation are deferred until needed.
- Environment: use uv-managed Python 3.12 environments per worktree, with the shared lockfile. The current product is headless and uses trusted local rules; the optional server runs one local world with no external services. Confirm billable resources before provisioning them.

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

For documentation, follow [Writing documentation](docs/DOCUMENTATION.md).
Reader pages (newcomer, player, operator, contributor) explain what the
reader can do; design reasoning, acceptance evidence and experiment
records go in the project records (docs/DECISIONS.md,
docs/DEVELOPMENT_HISTORY.md, docs/records/), not in reader pages and not
only in review chats. Update affected pages, examples and diagrams
together.

## Important separation

There are two kinds of code: the game implementation and the player's controller software. The latter must use only legitimate gameplay interfaces. A strategy that succeeds by reading authoritative state, changing engine internals or bypassing game constraints is not a valid demonstration of player success.

## Current status

Milestone Zero, increment 0.9c adds authenticated home-base player management,
immutable standalone software publication, durable non-ticking deployment
activation, explicit memory handling and a persistent player backlog.
The independent `axium-client` package provides a JSON CLI and Python SDK;
`civilization-starter/` is copyable into an independent source repository.
Read docs/PLAYER.md for access, knowledge, local servicing and retry contracts.
The existing single owner still serializes all SQLite/controller work and
monotonic ticking. Schema 3 keeps schema 2's separation of durable revisions
from logical ticks and adds the upgrade epoch origin; strict implementation/artifact identity and controller-free recovery remain
in force. The explicit schema2-to-epoch1 upgrade retains source history and
complete civilization continuity in a separate paused destination. Read
docs/PERSISTENCE.md, docs/UPGRADING.md and docs/SERVER.md before changing them.
Run `bash scripts/check.sh`; the Python 3.12 uv workspace uses Ruff, mypy
and pytest across seven packages. Documentation changes also run
`bash scripts/docs-check.sh` and follow the reader rules in
docs/DOCUMENTATION.md. The generic kernel and protocol 5 remain
unchanged. Controller execution is trusted POSIX subprocesses, not a sandbox.
Historical projections (0.9d) and isolated laboratory execution (0.9e) remain
subsequent increments. Computational hardware, transferable inventories,
routing, remote software deployment and multiplayer remain future work. Keep authoritative storage and
registries inside trusted code. Continue with the smallest useful increment,
not the full roadmap.
