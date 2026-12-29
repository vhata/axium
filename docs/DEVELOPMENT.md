# Development setup

This page is for someone who wants to change Axium itself: the engine,
the rules, the server, the client or the tooling. It covers getting a
working checkout, running the checks, finding your way around the
repository, and the steps for adding a game mechanic. To play the game,
start with [Your first controller](GETTING_STARTED.md). To run a server
for a world you want to keep, read
[Install and run a world](SERVER.md), and do not develop in that
checkout: editing the code stops its world from opening (see
[Add a game mechanic](#add-a-game-mechanic)).

## Setup and checks

Every command on this page is run from the root of your checkout.

### Prerequisites

| Tool | Check | You should see |
| --- | --- | --- |
| Git | `git --version` | Any recent version |
| [uv](https://docs.astral.sh/uv/getting-started/installation/), which manages Python and the project's packages | `uv --version` | `uv 0.12.17` or later |
| Python 3.12 | `uv python find 3.12` | The path of a Python 3.12 interpreter |

The uv minimum comes from `required-version` in the root `pyproject.toml`
(`>=0.12.17`). An older uv refuses to run project commands. There is no
upper limit; the checks on GitHub run 0.12.17, the oldest version
allowed.
The Python range is `>=3.12,<3.13`, so 3.13 will not work.

If uv is missing or too old, follow the installation page linked in the
table. If `uv python find 3.12` prints an error, run
`uv python install 3.12`.

Controllers run as POSIX subprocesses, so the tests and examples need
macOS or Linux.

### Clone and set up

```bash
git clone https://github.com/vhata/axium.git
cd axium
bash scripts/setup.sh
```

`scripts/setup.sh` does two things, in this order:

1. It runs `uv sync --locked --all-packages`. This creates `.venv/` in
   the checkout and installs all seven packages in editable mode,
   together with the development tools (pytest, Ruff, mypy), at the
   versions recorded in `uv.lock`.
2. It sets this repository's `core.hooksPath` to `.githooks`, so Git
   runs the two tracked hooks described below. Git stores the setting
   once for the clone, so every worktree of it shares the setting.
   The path is relative, so each worktree runs its own copy of the
   hooks.

It ends with:

```text
setup: dependencies synced; repository hooks use .githooks
```

Running it again is safe. Any arguments are passed to `uv sync`, so
`bash scripts/setup.sh --python /path/to/python3.12` selects a specific
interpreter.

Setup stops with a message, before installing anything, in three cases:

- `core.hooksPath` is already set to something other than `.githooks`
  (for example by your global Git configuration). Setup will not replace
  it.
- No hooks path is set, and the repository's default hooks directory
  already holds an executable hook that is not a `.sample` file.
  Pointing Git at `.githooks` would stop that hook running.
- `.githooks/pre-commit` or `.githooks/pre-push` is missing or not
  executable.

In the first two cases, decide what you want to do with your existing
hooks, then run setup again. To install dependencies without touching
hooks, run `uv sync --locked --all-packages` on its own.

You do not need to activate the environment. Run tools through
`uv run --no-sync`, as the commands on this page do. A second worktree
of the same repository needs its own `bash scripts/setup.sh`, because
each worktree has its own `.venv/`.

### What the hooks run

| Hook | When | What it runs |
| --- | --- | --- |
| `.githooks/pre-commit` | `git commit` | `scripts/check-staged.sh`. It copies the staged files to a temporary directory and checks that copy: the Ruff format check and Ruff lint on the staged Python files you changed, then the structure of the deferred-work queues (`TODO.md` and `review/BACKLOG.md`, described under [Repository layout](#repository-layout)) and every relative Markdown link and anchor. |
| `.githooks/pre-push` | `git push` | `scripts/typecheck.sh`, then `scripts/test.sh`, on your working tree. On the run measured for this page the tests took a little under two minutes. |

The hooks only check. They never reformat a file or change what is
staged, and the pre-commit hook ignores unstaged edits. If the format
check fails, run `uv run --no-sync ruff format .`, stage the result and
commit again.

The pre-commit hook fails with `run bash scripts/setup.sh to create the
project environment` if `.venv/` does not exist.

### Run the checks

One command runs everything that CI runs for code:

```bash
bash scripts/check.sh
```

It runs these steps in order and stops at the first failure:

| Step | Command it runs | What it does |
| --- | --- | --- |
| Sync | `uv sync --locked --all-packages` | Makes `.venv/` match `uv.lock`. The [documentation environment](DOCUMENTATION.md#build-and-preview-the-site) stays separate. |
| Format | `bash scripts/fmt-check.sh` | `ruff format --check .` Changes nothing. |
| Lint | `bash scripts/lint.sh` | `ruff check .` |
| Types | `bash scripts/typecheck.sh` | mypy in strict mode over every package's source and tests, `examples/`, `scripts/` and `civilization-starter/`. |
| Tests | `bash scripts/test.sh` | pytest over the seven packages' tests and `examples/`, then the `unittest` suite in `scripts/tests/`. |
| Build | `bash scripts/build.sh` | `uv build --all-packages`: a wheel and a source distribution for each package, written to `dist/` (ignored by Git). |

A passing run ends with `Successfully built dist/...` lines for the
fourteen files.
Run step by step on an Apple-silicon laptop in December 2026, the whole
sequence took about two minutes, nearly all of it in the test step.

Each step's script can be run on its own, and passes extra arguments to
its tool. Pytest is configured to treat warnings as errors, to reject
unknown markers and configuration, and to fail if it collects no tests.

The documentation site has a separate check, `bash scripts/docs-check.sh`.
See [Writing documentation](DOCUMENTATION.md#build-and-preview-the-site).
[Quality and review](QUALITY.md) lists every check with where it runs.

### Run part of the checks

`bash scripts/test.sh` always runs the `scripts/tests/` suite after
pytest, whatever arguments you give it. For a faster loop, call the
tools directly:

```bash
# One package's tests:
uv run --no-sync pytest packages/rules/tests

# One file, filtered by test name:
uv run --no-sync pytest packages/rules/tests/test_spatial.py -k swap

# One test by its full name:
uv run --no-sync pytest "packages/engine/tests/test_kernel.py::test_clock_starts_at_zero_and_advances_only_when_consumed"

# The tooling tests in scripts/tests/ (all, then one by name):
bash scripts/test-workflow.sh
uv run --no-sync python -m unittest scripts.tests.test_workflow -k idempotent

# Lint, format check and types for one package:
uv run --no-sync ruff check packages/rules
uv run --no-sync ruff format --check packages/rules
uv run --no-sync mypy packages/rules/src

# Rewrite files to the project format (this changes files):
uv run --no-sync ruff format .
```

Pytest prints a line such as `489 passed in 0.80s`. Ruff prints
`All checks passed!` or the number of files already formatted, and mypy
prints `Success: no issues found in 12 source files`.

`scripts/tests/` holds four `unittest` files, and
`scripts/test-workflow.sh` runs all of them:

| File | What it tests |
| --- | --- |
| `test_workflow.py` | `scripts/setup.sh` and the two hooks, each in a throwaway Git repository: staged content is what gets checked, unstaged edits are left alone, and setup refuses in the cases listed above. A separate fixture checks that pytest, mypy and Ruff pick up a new package. |
| `test_imports.py` | Package dependencies and clock imports in the kernel and rules. It reads Python import statements in every package's `src/` tree. |
| `test_docs_prepare.py` | `scripts/docs_prepare.py`, which prepares the Markdown for the documentation site. |
| `test_export_world.py` | `scripts/export_world.py`, which exports an older world for the [upgrade procedure](UPGRADING.md). |

## Repository layout

| Path | What is there |
| --- | --- |
| `packages/` | The seven Python packages, described in the next table. Each has its own `pyproject.toml`, a `src/` directory and a `tests/` directory. |
| `examples/` | Runnable demonstration programs and their tests. They are trusted developer code that drives the engine directly; see [Example programs](#example-programs). |
| `examples/controllers/` | The controllers those demonstrations run (`wander.py`, `explore.py`, `gather.py`, `manufacture.py`, `base.py`, `expedition.py`, `combat_controller.py`) and their tests. These are player programs: they use only the Python standard library and the [controller protocol](CONTROLLERS.md). |
| `civilization-starter/` | A small player project meant to be copied out of the checkout: two controllers and a script that publishes and deploys them through the client. Its [README](../civilization-starter/README.md) explains it. |
| `scripts/` | The check scripts above, the documentation build scripts, `export_world.py` for the upgrade procedure and `create_upgrade_fixture.py` for testing it, and `scripts/tests/`. |
| `.githooks/` | The tracked `pre-commit` and `pre-push` hooks. |
| `.github/workflows/` | `checks.yml` (the code checks and the queue and link checks) and `documentation.yml` (builds the site and publishes it from `main`). `.github/pull_request_template.md` is the shape of a change description. |
| `docs/` | This documentation. `docs/records/` holds evidence and experiment records, `docs/specs/` holds dated design specs, `docs/theme/` and `docs/assets/` belong to the site. |
| `zensical.toml` | The documentation site's configuration, including its navigation. |
| `docket/` | Docket, the workflow this project's coding agents follow: its contract, guides and checking scripts. It is a verbatim copy of an external project and is never edited here. See [Quality and review](QUALITY.md#how-a-change-is-reviewed). |
| `TODO.md` | The queue of deferred work, in stages from "needs triage" to "ready". |
| `review/` | The index of whole-codebase reviews, their snapshots, and `BACKLOG.md`, the findings promoted from them. |
| `plans/` | Dated implementation plans for larger pieces of work. |
| `AGENTS.md` | Instructions for coding agents working in this repository. |
| `Dockerfile`, `compose.yaml` | The container image and Compose file described in [Install and run a world](SERVER.md#run-it-in-docker). |
| `pyproject.toml`, `uv.lock`, `.python-version` | The workspace definition, tool configuration, locked dependency versions and Python version. |

Git ignores `.venv/`, `dist/`, `.cache/` (documentation build output),
`.local/`, `.worktrees/` and `.docket/` (local review notes for a change
in progress).

### The packages

The root `pyproject.toml` defines a uv workspace whose members are the
directories under `packages/`. The root itself is not an installable
package, which is why syncing needs `--all-packages`. Keep each package's
Python source under `src/` and its tests under `tests/`. Pytest looks for
`packages/*/tests`, mypy checks both trees, and Ruff uses the source
directories to recognize first-party imports.

| Package and import name | What it holds | Depends on |
| --- | --- | --- |
| `axium-engine`, `axium_engine` | The simulation kernel: the logical clock, the seeded random number generator, state transitions, events and snapshots. It knows nothing about entities or actions. | Standard library only |
| `axium-protocol`, `axium_protocol` | The JSON messages exchanged with a controller, and their strict validation. | Standard library only |
| `axium-rules`, `axium_rules` | Entities, components and the game's rules (movement, cameras, resources, radio, combat), plus the adapter that turns world state into a controller's observation and a controller's reply into actions. | engine, protocol |
| `axium-runtime`, `axium_runtime` | Runs a controller as a local subprocess with limits on time and output. It never sees world state. | protocol |
| `axium-persistence`, `axium_persistence` | The SQLite store, the encoding of worlds and inputs, recovery after a restart, and the code that stages one tick across rules and runtime. | engine, rules, protocol, runtime |
| `axium-server`, `axium_server` | The server process: one thread that owns the world, the tick schedule, the HTTP API, the starter world and the `axium-server` command. | persistence, engine, rules, runtime, protocol, FastAPI, Uvicorn |
| `axium-client`, `axium_client` | The player's `axium` command and Python SDK. It talks to the server over HTTP and imports none of the other packages. | Standard library only |

What is built and what is only planned is on
[What exists today](STATUS.md). The planned laboratory package is named
`axium-laboratory` (`axium_laboratory`) and does not exist yet.

## Where to start reading

Read in this order. Each page names the modules it describes.

1. [Architecture](ARCHITECTURE.md) for how the packages fit together.
2. [Simulation kernel](KERNEL.md), then
   `packages/engine/src/axium_engine/kernel.py`. It is one file. Run
   `uv run --no-sync python examples/clock.py` to see it tick.
3. [Trusted rules](RULES.md), then `state.py` and `actions.py` in
   `packages/rules/src/axium_rules/`. `actions.py` holds `Registry` and
   `ActionDefinition`, which every ruleset is built from.
4. [Ruleset internals](RULESETS.md), alongside `spatial.py`,
   `resources.py`, `radio.py` and `combat.py` in the same directory.
5. [Runtime internals](RUNTIME.md), alongside
   `packages/rules/src/axium_rules/controller.py` (the adapter),
   `packages/runtime/src/axium_runtime/runtime.py` (the subprocess) and
   `packages/persistence/src/axium_persistence/session.py` (one tick,
   end to end).
6. [Persistence internals](PERSISTENCE.md), alongside `codec.py`,
   `store.py` and `identity.py` in
   `packages/persistence/src/axium_persistence/`.

For the server, start at
`packages/server/src/axium_server/coordinator.py`, the thread that owns
the world, then `app.py` for the HTTP routes and `starter.py` for how a
new world is built. The [Server reference](SERVER_REFERENCE.md)
describes the behaviour they implement.

## Add a game mechanic

A mechanic is a new component (something an entity has), a new action
(something a controller can ask for), or both. Defining it in the rules
package is the first of several steps. Until the later ones are done,
controllers cannot call the action and a world using the component
cannot be saved.

**Changing rules code makes existing worlds refuse to open.** A world
records a fingerprint of every `.py` file in the engine, protocol,
rules, runtime and persistence packages, and a second one for the
server package. The first fingerprint also covers Python's full version
string and implementation name, so a Python patch upgrade stops a world
opening in the same way. Both must match exactly when the world is
opened, and there is no override. After any edit to those files, a
world created with the old code fails with `implementation identity
changed` followed by the changed packages or Python. A server edit
gives `incompatible player initialization (axium_server changed)`.
Restoring the original code and Python lets you open the world again.
Develop against throwaway worlds, and read
[Retaining a world](OPERATING.md#retaining-a-world) and
[Canonical encoding and compatibility](PERSISTENCE.md#canonical-encoding-and-compatibility)
before changing code that a kept world depends on.

The checklist, with the files involved:

1. **Define it in the rules package.** Follow
    [Extending the rules](RULES.md#extending-the-rules) for the payload
    and argument types, the `ComponentType` constants, the validator,
    the effect, the registration and the rule tests. `combat.py` in
    `packages/rules/src/axium_rules/` is the most recent example.

2. **Make it callable by controllers.** Registering an action does not
    do this. Update `packages/rules/src/axium_rules/controller.py`.

    - Add the new action set to the list `check_controller_registry`
      accepts, or the adapter rejects the whole registry.
    - Add a branch to `bind_actions` that converts the controller's JSON
      arguments into your argument type.
    - If controllers need to see something new, project it in `observe`.
    - If a component grants a capability controllers should be told
      about, add it to `controller_capabilities`.

    [Adding a controller-callable action](RUNTIME.md#adding-a-controller-callable-action)
    has the detail.

3. **Extend the protocol if the observation changed.** New observation
    fields need a `TypedDict` entry and validation in
    `packages/protocol/src/axium_protocol/__init__.py`, because
    `validate_request` rejects fields it does not know. A new action name
    needs no protocol change. `validate_response` checks only the shape
    of each action. Read
    [Protocol versions and encoding](RUNTIME.md#protocol-versions-and-encoding)
    before changing what version 5 means.

4. **Teach persistence to store it.** In
    `packages/persistence/src/axium_persistence/codec.py`, add each new
    component to the `PAYLOADS` table and each new argument type to the
    `ARGUMENTS` table, with its fields. These tables are closed. A world
    holding a component that is not listed cannot be encoded. If you
    added a new registry factory instead of extending an existing one,
    add it to `check_registry` in `identity.py`, which accepts only the
    built-in registries.

5. **Put it in the starter world, if players should meet it.** New
    worlds are built by `packages/server/src/axium_server/starter.py`
    with `combat.make_registry()`. `starter-v1` is the only scenario
    `axium-server init` accepts.

6. **Test each layer you touched outside the rules.** Adapter
    projection and binding in the `test_*_controller.py` files in
    `packages/rules/tests/`, message validation in
    `packages/protocol/tests/`, and a round trip in
    `packages/persistence/tests/test_codec.py`. Use fixed seeds.
    [Quality and review](QUALITY.md#test-policy) has the test policy.

7. **Document it.** Write or update the player's rule page
    ([movement](SPATIAL.md), [cameras](SENSORS.md),
    [resources](RESOURCES.md), [radio](COMMUNICATIONS.md),
    [damage](COMBAT.md), or a new one) from the controller's side, add
    the implementation detail to [Ruleset internals](RULESETS.md), update
    the [Controller protocol](CONTROLLERS.md) if messages changed, and
    update [What exists today](STATUS.md).
    [Writing documentation](DOCUMENTATION.md) has the rules.

8. **Run `bash scripts/check.sh`.**

## Example programs

The first three examples run the kernel or rules and print a short
trace. The next five run controllers in subprocesses with the world in
memory. The last two exercise storage and the server. Both use temporary
directories. The examples that run controllers need macOS or Linux.

| Command | What it shows | Described in |
| --- | --- | --- |
| `uv run --no-sync python examples/clock.py` | The kernel advancing three ticks and emitting an event for each. | [Simulation kernel](KERNEL.md) |
| `uv run --no-sync python examples/entities.py` | One entity given four intents that use the three illustrative actions. The last is rejected for a missing capability. | [Trusted rules](RULES.md) |
| `uv run --no-sync python examples/grid.py` | Units moving on a small generated map, drawn tick by tick. | [Ruleset internals](RULESETS.md#grid-and-movement) |
| `uv run --no-sync python -m examples.controller_grid` | Two copies of the `wander.py` controller run through the real runtime. | [Runtime internals](RUNTIME.md#run-the-demonstration) |
| `uv run --no-sync python -m examples.exploration_grid` | Exploring with and without a camera on matched maps. Takes about a quarter of a minute. | [Exploration experiment record](records/experiments/EXPLORATION.md) |
| `uv run --no-sync python -m examples.resource_grid` | Gathering, returning to recharge and manufacturing a unit, under two energy policies. | [Resource expedition experiment record](records/experiments/RESOURCE_EXPEDITION.md) |
| `uv run --no-sync python -m examples.communication_grid` | A base and an expedition that lose radio contact, with and without a fallback. | [Radio expedition experiment record](records/experiments/RADIO_EXPEDITION.md) |
| `uv run --no-sync python -m examples.combat_grid` | A guarded deposit approached under three policies. | [Combat encounter experiment record](records/experiments/COMBAT_ENCOUNTER.md) |
| `uv run --no-sync python -m examples.persistence_grid` | A world saved, killed around a commit and recovered across separate processes. | [Persistence internals](PERSISTENCE.md#restart-demonstration) |
| `uv run --no-sync python -m examples.server_lifecycle` | Real server processes started, paused, stepped, restarted and made to fail. Runs for over a minute and prints one JSON object. | [Server validation record](records/SERVER_VALIDATION.md#local-lifecycle-demonstration) |

The examples run with `-m` each have a test beside them
(`examples/test_*.py`), so `bash scripts/check.sh` runs those tests.
`clock.py`, `entities.py` and `grid.py` have no test in `examples/`.

For a shorter radio example, [retry a departure report](COMMUNICATIONS.md#retry-a-report-without-counting-it-twice).
The two controllers handle a lost acknowledgement using their own
memory. The [experiment record](records/experiments/RADIO_EXPEDITION.md#departure-reports)
includes the command to run its tests.

To try the player's side from a checkout, follow
[Your first controller](GETTING_STARTED.md). It copies
`civilization-starter/` out of the repository and installs only the
client, which is how a player would use it.

## Change dependencies

Dependencies are declared per package, and `uv.lock` records the exact
versions for the whole workspace. To add one:

```bash
# A development tool for the whole workspace:
uv add --dev TOOL

# A runtime dependency of one package, here the server:
uv add --package axium-server DEPENDENCY
```

Both commands edit a `pyproject.toml` and `uv.lock`. Commit the two
together and run `bash scripts/check.sh`.

The engine, protocol and client packages have no third-party
dependencies, and rules, runtime and persistence depend only on other
Axium packages. Keep it that way unless the change has been agreed; the
server is the only package that pulls in outside libraries. The API
tests use `httpx2`, which is a development dependency of the workspace
and not of any package. Each
package pins its build tool (`uv_build==0.12.17`) in its own
`pyproject.toml`; `uv.lock` does not cover it.

## Where to go next

- [Quality and review](QUALITY.md): every check and where it runs, the
  test policy, and how a change gets reviewed and merged.
- [Writing documentation](DOCUMENTATION.md): the rules for these pages
  and how to preview the site.
- [Architecture](ARCHITECTURE.md): the first page of the reading order
  above.
