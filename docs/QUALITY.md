# Quality and validation

## What quality means here

- Identical initial state, accepted inputs, rules and seed reproduce state
  and events within the documented runtime boundary.
- Expected action rejection preserves state/RNG; unexpected trusted-rule
  failures preserve the previous committed tick.
- Rules stay outside the kernel, and authoritative internals never become
  player observations or a claimed sandbox for untrusted code.
- Grid movement admission uses tick-start state; input order grants no
  initiative, and at most one blocking entity occupies a cell; stationary nonblocking
  fixtures can share it. Resource admission reserves starting balances
  and capacity, and rejected actions consume no material or energy.
- Controller observations expose own state and component-granted visible
  cells/entities, permitted own resources and hardware-gated local contacts;
  the host binds actors,
  bounds subprocess I/O and commits memory only with a successful world tick.
- Radio exposes recipient-only delayed messages. Send acceptance reveals no
  remote eligibility; messages, physical actions, outcomes and memories
  publish together. Player software detects loss and decides fallback.
- Combat admits from shared tick-start state, completes operations, then
  applies aggregate damage. Mutual attacks have no input-order initiative.
  Failed hardware loses its operational capabilities and views; structural
  failure retires active deployment memory and retains finite wreckage.
- Recovery conserves matter, repair spends matter, and structural loss
  explicitly dissipates battery energy. Protected bases have an explicit
  component; service hardware grants no implicit immunity. Final sends
  survive sender loss, while delivery requires surviving receiver hardware.
- Persistence stages complete ticks before SQLite commit and publishes only
  afterward. Recovery verifies ordered history, hashes and controller
  continuation without software invocation; unavailable or changed artifacts
  stop continuation. Crashes around commit preserve exactly one durable head,
  with no downtime catch-up or player access to authoritative storage.
- Workflow checks inspect the content they claim to check, preserve partial
  staging and leave unrelated files and Git repositories untouched.

The [architecture](ARCHITECTURE.md), [kernel](KERNEL.md), [rules](RULES.md),
[spatial rules](SPATIAL.md), [resources](RESOURCES.md),
[communications](COMMUNICATIONS.md), [combat](COMBAT.md) and
[controllers](CONTROLLERS.md) define these
contracts. [Persistence](PERSISTENCE.md) adds explicit durable formats,
transaction boundaries and fresh-process recovery guarantees. Gameplay
enjoyment, multiplayer permissions and cross-version replay are not
established by the current tests.

## Review mode

Axium has a PR-capable GitHub remote. The normal workflow is a task branch and
worktree, independent review, green checks, then user-controlled landing as
specified in the [Docket contract](../docket/CONTRACT.md#review-mode).

When the user explicitly requests no PR, retain the work locally with
`.docket/title-<slug>.txt`, `change-<slug>.md`, `review-<slug>.md` and
`state-<slug>.md`. Record the instruction, exact base/head, actual checks and
approval state. This does not change the repository's remote capabilities or
authorize a merge. Validate the saved description with
`bash docket/scripts/check-pr-markers.sh --body <file> --base main --strict`.

## Setup and gates

Install Python 3.12 and uv 0.12.17, then run `bash scripts/setup.sh` from the
worktree. Setup synchronizes the locked workspace and installs the tracked
`.githooks` locally for this repository. It refuses to silently replace a
different hook configuration. There are no global hooks or new dependencies.
See [Development](DEVELOPMENT.md) for environment selection.

| Command | Purpose | Invocation |
| --- | --- | --- |
| `bash scripts/fmt-check.sh` | Ruff format check | Full check and CI |
| `bash scripts/lint.sh` | Ruff lint | Full check and CI |
| `bash scripts/typecheck.sh` | Strict mypy, including workflow Python | Pre-push, full check and CI |
| `bash scripts/test.sh` | Product tests and workflow regression tests | Pre-push, full check and CI |
| `bash scripts/test-workflow.sh` | Isolated workflow regressions | Included by the test gate; also runnable alone |
| `bash scripts/build.sh` | Wheels and source distributions for all packages | Full check and CI |
| `bash scripts/docs-check.sh` | Canonical site, pinned assets and documentation regressions | Local documentation review and Documentation CI |
| `bash scripts/check.sh` | Locked sync, formatting, lint, typing, tests and builds | Before review and CI |
| `bash scripts/check-staged.sh` | Staged Python formatting/lint and staged queue/link validation | Pre-commit |
| `bash docket/scripts/ci.sh` | Queue/link validation; PR descriptions on PR events | CI hygiene job |
| `bash docket/scripts/review-due.sh --paths "packages examples scripts"` | Report codebase review drift | On request; advisory |

Hooks check rather than rewrite. Pre-commit exports the Git index and checks
that staged snapshot, including its configuration and Markdown targets;
unstaged edits are preserved. Scratch Git commands clear inherited repository
environment variables. Pre-push typechecks and tests the working tree; hosted
CI is the authority for the pushed commit. Run the full check before review.
Hook timing and scratch-commit evidence belong in the change's review record.

Toolchain inputs are `.python-version`, `pyproject.toml`, `uv.lock` and the
pinned build backends. CI pins uv to the supported version and reads the
project's Python selection. The five core packages and independent client have no third-party runtime dependencies. The server
adds FastAPI/Uvicorn at the outer boundary; HTTP tests use httpx2. Workspace
dependencies follow the documented boundaries.

## Test policy

Behavior changes receive focused regression tests at the owning layer. Use
explicit seeds, ordered traces and reproducible failure scenarios. Workflow
tests use disposable repositories to exercise partial staging, hook failures
and Git-environment isolation. Documentation-only changes need queue/link
validation and factual inspection, not invented product tests.

An empty product test suite fails. There is no numeric coverage threshold.
Do not rerun failures until green or weaken gates; investigate and record a
reproducible failure in [TODO.md](../TODO.md). Separate local/synthetic,
installed-artifact and hosted evidence in reports.

## Review inputs

- Focus on the contracts above and in [Architecture](ARCHITECTURE.md),
  [Kernel](KERNEL.md), [Rules](RULES.md) and [Decisions](DECISIONS.md).
- Baseline: `bash scripts/check.sh`, `bash docket/scripts/check-queues.sh --strict`
  and `bash docket/scripts/check-links.sh`. Run the examples with
  `uv run --no-sync python examples/clock.py`,
  `uv run --no-sync python examples/entities.py`,
  `uv run --no-sync python examples/grid.py` and
  `uv run --no-sync python -m examples.controller_grid` and
  `uv run --no-sync python -m examples.exploration_grid` and
  `uv run --no-sync python -m examples.resource_grid` and
  `uv run --no-sync python -m examples.communication_grid` and
  `uv run --no-sync python -m examples.combat_grid` and
  `uv run --no-sync python -m examples.persistence_grid`; record outcomes
  and limits, including stale base knowledge and matched fallback decisions.
- For packaging changes, install all built wheels in a disposable Python 3.12
  environment outside the checkout and verify imports and an action there.
  Check protocol/runtime alone without engine/rules installed as well.
- Review drift: compare documented behavior with code, roadmap claims with
  implemented features, and this document with hooks, workflows and effective
  GitHub settings. Keep codebase review snapshots immutable.
- Source paths: `packages examples scripts`. Expected tracked content includes
  Python and package metadata, shell scripts/hooks, Markdown, workflow YAML,
  `uv.lock`, `.python-version`, `.gitignore` and `LICENSE`. Vendored `docket/`
  files must match their recorded upstream version.

## CI and review cadence

The `Checks` workflow runs on pushes to `main` and pull requests, including
description edits. Its `check` job runs the full check; `Queue and PR hygiene`
runs the vendored hygiene entry point with read-only permissions. PR checks
may cancel superseded runs; main runs are never cancelled for that reason.
Jobs have explicit timeouts.

The `Documentation` workflow separately validates every PR and main push.
A successful main build supplies the exact artifact to a Pages deployment
job with narrowly scoped write/OIDC permissions. The `github-pages`
environment permits only the main branch. See
[publication and operation](records/DOCS_HOSTING.md#publication-and-operation)
for domain settings, retry and live-site checks.

There is no scheduled extended-validation workflow yet. Introduce one when
larger simulation batches or recovery experiments justify a separate cadence.
The review ledger is enabled but empty; the first full codebase review is a
separate task. `review-due.sh` may therefore report that a full review is due.
A failing main run is investigated and fixed/reverted or recorded as P1 the
same day (P0 if release-blocking); a green local run is not hosted recovery.

## Server validation

The server gate includes deterministic clock/barrier tests for cadence,
skipped opportunities, serialized commands and shutdown, plus real Store
failures, artifact availability, ownership and restart continuity. Operational and player
HTTP tests enforce response allowlists, authentication, request validation,
liveness/readiness and asynchronous waiting. Management tests cover immutable
publication, physical eligibility, home-only radio/observation projections,
non-ticking revisions, retry receipts and concurrent scheduling. The independent
civilization example must also run from an external client-only installation. Run `uv run --no-sync python -m examples.server_lifecycle`
for actual subprocess serving and restart evidence. For container changes,
validate the Docker build and Compose initialization/restart where Docker is
available; a local process demonstration does not establish container runtime
behavior. Record unavailable tooling explicitly.

## GitHub settings

At setup inspection, `main` has no branch protection or rulesets. All three
merge methods are enabled, automatic head-branch deletion is off, and squash
defaults are `COMMIT_OR_PR_TITLE` / `COMMIT_MESSAGES`. Repository rules still
require agents to leave landing to the user. Local setup does not change
these hosting settings; a separate reviewed proposal records exact API
payloads for user approval. Recheck and update this section after they change.

## Change evidence

Descriptions explain the final change and its validation for future `git log`
readers. Keep review history and transient status in a separate PR review
comment or `.docket/` review/state record. Readiness requires implementation,
applicable checks and independent review, and never authorizes landing.
