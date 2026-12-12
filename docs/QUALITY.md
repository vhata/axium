# Quality and review

This page is for contributors. It lists every automated check, the
command for each and where it runs, then states what tests a change
needs and how a change is reviewed before it is merged. To get a
checkout in which these commands work, read
[Development setup](DEVELOPMENT.md) first.

## The checks

Run every command from the root of the checkout. Each one prints its
tool's output and exits non-zero on failure.

| Check | Command | Pre-commit hook | Pre-push hook | CI | By hand |
| --- | --- | --- | --- | --- | --- |
| Formatting (Ruff, changes nothing) | `bash scripts/fmt-check.sh` | Staged Python only | | Yes | |
| Lint (Ruff) | `bash scripts/lint.sh` | Staged Python only | | Yes | |
| Types (mypy, strict) | `bash scripts/typecheck.sh` | | Yes | Yes | |
| Tests (pytest, then `scripts/tests/`) | `bash scripts/test.sh` | | Yes | Yes | |
| Tooling tests alone (`scripts/tests/`) | `bash scripts/test-workflow.sh` | | Yes, inside the tests | Yes, inside the tests | |
| Package builds (wheel and source distribution for each package) | `bash scripts/build.sh` | | | Yes | |
| All of the above, after syncing dependencies | `bash scripts/check.sh` | | | Yes | Before asking for review |
| Queue structure (`TODO.md` and `review/BACKLOG.md` are well formed) | `bash docket/scripts/check-queues.sh --strict` | Yes, on the staged copy | | Yes | |
| Markdown links and anchors | `bash docket/scripts/check-links.sh` | Yes, on the staged copy | | Yes | |
| Change description markers | Part of `bash docket/scripts/ci.sh` | | | Pull requests only | |
| Documentation site builds, with its own tests | `bash scripts/docs-check.sh` | | | Yes, in a separate workflow | When you change documentation |
| Whether a whole-codebase review is due | `bash docket/scripts/review-due.sh --paths "packages examples scripts"` | | | | On request. It only reports. |

[Development setup](DEVELOPMENT.md#run-the-checks) says what each step of
`scripts/check.sh` runs, how long it takes and how to run one test.

The `scripts/tests/` suite checks the package boundaries in
[Architecture](ARCHITECTURE.md) by reading import statements. It also
tests workspace discovery, setup and hooks in throwaway repositories,
and covers the documentation preparation and world export scripts.

### Hooks

`bash scripts/setup.sh` points Git at the tracked hooks in `.githooks/`.

- **Pre-commit** checks a copy of what is staged, so a mistake you have
  staged is caught even if your working file is already fixed, and
  unstaged edits are ignored. It needs `.venv/` to exist.
- **Pre-push** runs the type check and the tests on your working tree.
  It does not check the commit being pushed; CI does that.

Hooks never rewrite files or change what is staged.

### CI

Two GitHub Actions workflows run on every pull request and on every
push to `main`.

**Checks** (`.github/workflows/checks.yml`) has two jobs:

- `check` installs uv 0.12.17 and runs `bash scripts/check.sh`. It has a
  ten-minute limit.
- `Queue and PR hygiene` runs `bash docket/scripts/ci.sh`: the queue
  check and the link check, and on a pull request a check of the
  markers in its description (the `Type:` line and any lines that claim
  or resolve a queue entry). It has a five-minute limit and read-only
  access.

The workflow also runs when a pull request's description is edited, so
that a corrected description is checked again. A newer push to a pull
request cancels its older run; runs on `main` are not cancelled. When a
job fails, its log is kept as a downloadable artifact for seven days.

**Documentation** (`.github/workflows/documentation.yml`) runs
`bash scripts/docs-check.sh`, and on `main` publishes the site it built.
[Writing documentation](DOCUMENTATION.md#build-and-preview-the-site) and
the [documentation hosting record](records/DOCS_HOSTING.md) describe it.

Nothing runs on a schedule. CI does not build the container image, and
it runs on Linux only.

A green local run says nothing about `main`. If a run on `main` fails,
find the cause the same day, then fix it, revert the change, or record
it in [TODO.md](../TODO.md) as priority P1 (P0 if it blocks a release).

## Test policy

- **A change in behaviour comes with a test** at the layer that owns the
  behaviour: a rule in `packages/rules/tests/`, a message shape in
  `packages/protocol/tests/`, and so on. For a bug fix, write the test
  so that it fails before the fix.
- **Make tests reproducible.** Use fixed seeds and explicit ordered
  inputs. The project does not use a property-based testing library;
  tests list their cases.
- **Tooling changes** (hooks, `scripts/`) are tested in throwaway Git
  repositories, as `scripts/tests/test_workflow.py` does.
- **Documentation-only changes** need the link check, the documentation
  check and a read against the code. Do not invent a product test for
  them.
- **Container changes** (`Dockerfile`, `compose.yaml`) need a real image
  build and a Compose start, stop and restart, because CI does not do
  this. If Docker is not available, say so in the change.
- **Packaging changes** need the built wheels installed in a fresh
  Python 3.12 environment outside the checkout, with an import and one
  action checked there. Also check that the protocol and runtime
  packages install and import without the engine and rules packages.
- **There is no coverage percentage to meet.** A run that collects no
  tests fails.
- **Do not rerun a failing test until it passes, and do not weaken a
  check to get past it.** Find the cause. If it cannot be fixed in the
  change, record how to reproduce it in [TODO.md](../TODO.md).
- **Say what kind of evidence you have.** A result from a local run, a
  result from an installed package and a result from CI are different
  things; report them separately.

What the existing tests cover, area by area, is in the
[test inventory](records/TEST_INVENTORY.md).

## How a change is reviewed

Axium is developed mostly by coding agents, under a workflow called
Docket. Docket is a set of written rules and checking scripts, copied
into `docket/` from [its own project](https://github.com/vhata/docket),
for repositories where agents do most of the work. Its
[contract](../docket/CONTRACT.md) is the authoritative description of
the workflow. This section is a summary for people; where the two
differ, the contract is right. Project-specific settings are in the
Docket section of [AGENTS.md](../AGENTS.md).

In plain words:

1. **Work happens on a branch**, never directly on `main`. The only
   exceptions are notes about work still to be done, such as queue
   entries and plans.
2. **The change gets a description** that follows
   `.github/pull_request_template.md`: why, what changed, a `Type:`
   line, and how it was validated. Changes are squash-merged, so the
   pull request's title and description become the commit message.
   Write them for someone reading `git log` later, and keep review
   discussion and status out of them.
3. **Run `bash scripts/check.sh`** before asking for review, and
   `bash scripts/docs-check.sh` if you changed documentation.
4. **Someone who did not write the change reviews it.** The reviewer
   reads the whole diff, reruns the checks that matter and tries to
   reproduce the claims. Findings go in a pull request comment. The
   author fixes them and the reviewer confirms each fix.
5. **The repository owner merges.** A passing review and green CI make
   a change ready; they do not merge it.

Work that is noticed but out of scope goes into [TODO.md](../TODO.md)
as a queue entry, in the format the
[queue guide](../docket/TODO_GUIDE.md) describes, and the change
continues without it.

## Review inputs

Separately from the review of each change, the whole codebase can be
reviewed on request. The procedure is the
[code review guide](../docket/CODE_REVIEW_GUIDE.md), and the results are
indexed in [review/README.md](../review/README.md). `review-due.sh`
reports when the next one is due. This section gives that procedure its
project-specific inputs.

**Source paths.** `packages examples scripts`.

**What to look at first.** The guarantees each layer makes:

- the kernel's reproducibility and failure behaviour
  ([Simulation kernel](KERNEL.md));
- rules staying outside the kernel, and a rejected action changing
  nothing ([Trusted rules](RULES.md),
  [Ruleset internals](RULESETS.md));
- controllers receiving only what their unit may know
  ([Runtime internals](RUNTIME.md));
- a tick being saved completely or not at all, and recovery without
  running controllers ([Persistence internals](PERSISTENCE.md));
- package boundaries ([Architecture](ARCHITECTURE.md)) and accepted
  decisions ([Decision log](DECISIONS.md)).

The [test inventory](records/TEST_INVENTORY.md#contracts-the-tests-defend)
lists these guarantees in full.

**Baseline commands.** Record the result of each at the reviewed commit:

- `bash scripts/check.sh`
- `bash docket/scripts/check-queues.sh --strict`
- `bash docket/scripts/check-links.sh`
- every command in the
  [example programs table](DEVELOPMENT.md#example-programs)

**Drift to check for.**

- Documented behaviour against the code.
- [What exists today](STATUS.md) and the [Roadmap](ROADMAP.md) against
  what is implemented.
- This page against `.githooks/`, `.github/workflows/` and the
  repository's settings on GitHub. The last recorded look at those
  settings is the [GitHub settings record](records/GITHUB_SETTINGS.md).
- The files under `docket/` against the upstream version named in
  `docket/VERSION`.
- Tracked files that are not one of: Python and package metadata
  (including the `py.typed` markers), shell scripts and
  hooks, Markdown, workflow YAML, `uv.lock`, `.python-version`,
  `.gitignore`, `LICENSE`, `docket/VERSION`, the container files
  (`Dockerfile`, `compose.yaml` and `.dockerignore`), the documentation
  site's theme, assets and configuration (`docs/theme/`,
  `docs/assets/`, `zensical.toml` and `scripts/docs-assets.json`), and
  the one compressed upgrade fixture under
  `packages/server/tests/fixtures/`.

A review snapshot is not edited after it is written.
