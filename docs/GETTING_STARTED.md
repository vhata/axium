# Your first controller

In this tutorial you start a world on your own machine, look at it through
your home base, and change what the base and a unit do by deploying
controllers to them. By the end you will have:

- a server running a world that survives a restart,
- a directory of your own holding controller source,
- a base that built a new unit because you told it to, and
- that unit running a controller you installed.

Read [How Axium works](CONCEPTS.md) first if you have not. This page uses
its terms (tick, entity, controller, publish, deploy, memory) without
explaining them again.

## Before you start

You need macOS or Linux, a network connection for the installation steps,
and these tools:

| Tool | Check | You should see |
| --- | --- | --- |
| Git | `git --version` | Any recent version |
| [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python packages | `uv --version` | `uv 0.12.17` or a later 0.12 release |
| Python 3.12 | `uv python find 3.12` | The path of a Python 3.12 interpreter |

If the last check prints an error, run `uv python install 3.12`. Axium
needs Python 3.12 exactly; 3.13 will not work.

The server runs controllers with your user's permissions and does not
sandbox them. Run it on your own machine and publish only code you trust.
See [Trust and safety](CONCEPTS.md#trust-and-safety).

Everything in this tutorial lives in one directory,
`$HOME/axium-first-world`, in three parts:

| Directory | What it holds | Who uses it |
| --- | --- | --- |
| `server/` | A copy of Axium and its Python environment | The server |
| `world/` | The world: its database, the access token and the published controllers | The server |
| `civilization/` | Your controller source files and the `axium` client | You |

You will use two terminals. **Terminal A** runs the server and stays busy
with it. **Terminal B** is where you play.

If `$HOME/axium-first-world` already exists from an earlier attempt, go to
[Start over](#start-over) first.

## Terminal A: install Axium and start a world

Download Axium and install it. This takes a minute or two the first time.

```bash
export AXIUM_TUTORIAL="$HOME/axium-first-world"
mkdir -p "$AXIUM_TUTORIAL"
git clone https://github.com/vhata/axium.git "$AXIUM_TUTORIAL/server"
cd "$AXIUM_TUTORIAL/server"
uv sync --locked --all-packages --python 3.12
uv build --package axium-client --wheel
```

`uv sync` creates `server/.venv` and installs Axium into it. `uv build`
packages the `axium` client as a file under `server/dist/`, which you will
install into your own directory later. The last line of output should be
`Successfully built dist/axium_client-0.1.0-py3-none-any.whl`.

Stay in `$AXIUM_TUTORIAL/server` for the rest of Terminal A's commands.
Create the world:

```bash
uv run --no-sync axium-server init --data-dir "$AXIUM_TUTORIAL/world"
```

```json
{"database": "/Users/you/axium-first-world/world/world.sqlite3", "state": "paused"}
```

This creates `world/` and puts a new starter world in it: a base, one
unit and a deposit of matter. [Your starter world](STARTER_WORLD.md)
describes it in full. The world starts paused, at tick 0, and when it runs
it will tick every five seconds.

`init` also writes `world/management.token`. That file is the secret the
client uses to prove it may control this world. You never need to open it.

`init` refuses to touch a directory that already holds a world, so running
it twice cannot destroy anything. The second time it prints
`axium-server: initialization requires a new world and artifact directory`.

Now start the server:

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_TUTORIAL/world"
```

```text
INFO:     Started server process [84767]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

Leave this terminal alone now. The server listens on port 8000 of your own
machine only. If something else is using that port, the server exits with
`address already in use`; add `--port 8001` to the command and use the
same number in `AXIUM_URL` below.

## Terminal B: set up your workspace

Open a second terminal. Copy the example controllers into a directory of
your own and install the client there:

```bash
export AXIUM_TUTORIAL="$HOME/axium-first-world"
cp -R "$AXIUM_TUTORIAL/server/civilization-starter" "$AXIUM_TUTORIAL/civilization"
cd "$AXIUM_TUTORIAL/civilization"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python "$AXIUM_TUTORIAL"/server/dist/axium_client-*.whl
```

`civilization/` now holds two example controllers, `factory.py` and
`patrol.py`, a script called `workflow.py` that you can ignore for now,
and a `.venv` containing only the client. This directory is
yours. It does not depend on `server/`, and you can put it under version
control; its `.gitignore` already leaves out `.venv/`.

Tell the client where the server is and where the token is, then ask the
server for its status:

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_TUTORIAL/world/management.token"
.venv/bin/axium ops status
```

```json
{"committed_tick": 0, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

`state` is `paused`, `committed_tick` is the number of ticks the world has
completed, and `tick_interval` is the seconds between ticks once it runs.
If `state` is `initializing`, the server is still loading; ask again in a
second.

Every remaining command runs in Terminal B from
`$AXIUM_TUTORIAL/civilization`, unless a step says Terminal A. The two
`export` lines last only as long as the terminal, so repeat them if you
open a new one.

All `axium` commands print JSON on one line. To make any of them easier to
read, add `| .venv/bin/python -m json.tool` to the end.

## Look at the world

Ask what your home base can see:

```bash
.venv/bin/axium observe | .venv/bin/python -m json.tool
```

The output is long. Cut down, it looks like this:

```json
{
    "capabilities": ["grid.camera", "resource.manufacture"],
    "home_entity_id": 1,
    "observation": {
        "camera": {
            "cells": [
                {"position": {"x": 1, "y": 6}, "traversable": true},
                {"position": {"x": 0, "y": 7}, "traversable": false}
            ],
            "entities": [
                {"entity_id": 2, "position": {"x": 1, "y": 7}}
            ],
            "range": 2
        },
        "position": {"x": 1, "y": 7},
        "previous_outcomes": [],
        "storage": {"amount": 0, "capacity": 40}
    },
    "tick": 0
}
```

Your base is entity 1 at position (1, 7). Its `storage` holds 0 matter out
of a possible 40. Its camera reaches 2 cells: `cells` lists the terrain it
can see, 14 cells in the real output, and `entities` lists what is standing
there. Entity 2 is your unit, on the same cell as the base. The deposit is
eleven cells to the east, far outside the camera's range, so nothing here
mentions it.

This is everything you can see of the world. It is exactly the
`observation` the base's own controller receives each tick.

Next, ask which entities you can deploy controllers to:

```bash
.venv/bin/axium targets
```

```json
{"home_entity_id": 1, "service_range": 1, "targets": [{"entity_id": 1, "position": {"x": 1, "y": 7}, "software": {"identity": "starter-manufacture", "version": "3"}}, {"entity_id": 2, "position": {"x": 1, "y": 7}, "software": {"identity": "starter-gather", "version": "3"}}], "tick": 0}
```

A **target** is your base, or one of your units standing on the base's
cell or one of the four cells beside it (`service_range` 1). Diagonal
cells do not count. Each target shows the controller it is running. The
world came with two example controllers already deployed:
`starter-manufacture` on the base, which builds one unit when it has
enough matter, and `starter-gather` on the unit, which fetches matter from
the deposit.

A unit that walks away drops off this list until it comes back. That is
the rule from [How Axium works](CONCEPTS.md#publishing-and-deploying): you
can only change a unit's controller while it is at home.

## Publish and deploy a controller

You are going to replace the base's controller with your own copy,
`factory.py`. Open it in an editor and look at it. Like every controller,
it reads one JSON request from standard input and prints one JSON response.
It manufactures a unit when three things are true: the base holds at least
6 matter (the cost of one unit), there is a free floor cell next to the
base, and it has built fewer units than `BUILD_LIMIT`. Near the top you
will find:

```python
BUILD_LIMIT = 0  # Change this source to 1 and publish a new immutable version.
```

With a limit of zero this version never builds anything. That is
deliberate: you will deploy it, watch nothing happen, and then fix it.

First **publish** the file. Publishing uploads the source to the server and
stores it under a name and a version that you choose:

```bash
.venv/bin/axium software publish factory.py \
  --identity tutorial-factory --version 1 --memory-schema tutorial-factory-v1
```

```json
{"identity": "tutorial-factory", "memory_schema": "tutorial-factory-v1", "protocol_version": 5, "sha256": "5cd83c5a1a65e7bad3fc0bffcd7285e2766c5d51b095cd186db7a5628ddf2094", "version": "1"}
```

- `--identity` is the controller's name on the server.
- `--version` is any label; counting up from 1 is the simplest scheme.
- `--memory-schema` is a label for the shape of the memory this controller
  keeps. You will use it two steps from now. Until then, treat it as a
  name you made up.
- `sha256` in the reply is a fingerprint of the file's contents.

A published version can never be changed. Publishing the same file under
the same name and version again is harmless and returns the same reply.

Then **deploy** it to the base, entity 1, in place of the controller that
is there:

```bash
.venv/bin/axium deployments replace 1 \
  --identity tutorial-factory --version 1 --memory-mode reset
```

```json
{"action": "replace", "committed_tick": 0, "entity_id": 1, "memory_mode": "reset", "operation_id": "e2c05dccd79e4695a0c31e0b73a2cc67", "revision": 1, "software": {"identity": "tutorial-factory", "version": "1"}}
```

`--memory-mode reset` starts the new controller with no memory (it
receives `null`), which
is what you want for a controller the entity has never run before. The
reply is a receipt for the change. `committed_tick` is still 0: publishing
and deploying do not move the clock. Your `operation_id` will differ from
the one shown.

Run `.venv/bin/axium targets` again and entity 1 now shows
`tutorial-factory` version 1.

## Advance the clock

While the world is paused you move time forward yourself. This commits
exactly one tick:

```bash
.venv/bin/axium ops step
```

```json
{"committed_tick": 1, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

On that tick the unit's controller ran and moved it one cell east. Run
`.venv/bin/axium targets` and entity 2 is at (2, 7). Three more steps and
it is outside the base's camera range, where you cannot see it at all.

The unit is on its way to the deposit. A trip brings back 2 matter,
because the unit's battery only stretches to two extractions on top of the
walk. The base needs 6 matter, so that is three trips. The first delivery
arrives on tick 23 and the others 25 ticks apart, the third on tick 73.

Stepping 72 more times by hand would be tedious. The client is also a
Python library, so let a short script do it. This one steps until the base
reports 6 matter and gives up after 80 steps in case something is wrong:

```bash
.venv/bin/python - <<'PY'
from axium_client import Client, load_config

client = Client.from_config(load_config())
for _ in range(80):
    home = client.observation()
    matter = home["observation"]["storage"]["amount"]
    if matter >= 6:
        print(f"Tick {home['tick']}: the base holds {matter} matter.")
        break
    client.step()
else:
    raise SystemExit("No matter arrived. Check 'axium ops status' and 'axium observe'.")
PY
```

```text
Tick 73: the base holds 6 matter.
```

It finishes in a few seconds. You did not steer the unit. Its controller
made all three trips without you.

The base now has enough matter to build a unit, and it does not, because
the version you deployed has a limit of zero.

## Change the controller and deploy it again

Edit `factory.py` and change the limit to one:

```python
BUILD_LIMIT = 1  # Change this source to 1 and publish a new immutable version.
```

Editing the file changes nothing in the world. The server is still running
the version 1 you published. To use the change, publish it as version 2
and deploy that:

```bash
.venv/bin/axium software publish factory.py \
  --identity tutorial-factory --version 2 --memory-schema tutorial-factory-v1
.venv/bin/axium deployments replace 1 \
  --identity tutorial-factory --version 2 --memory-mode retain
```

```json
{"identity": "tutorial-factory", "memory_schema": "tutorial-factory-v1", "protocol_version": 5, "sha256": "61b4a746e3c3773526d0a3eae5124a4d2b3efa0a9256fa2e6f80c4d967b5b6e0", "version": "2"}
{"action": "replace", "committed_tick": 73, "entity_id": 1, "memory_mode": "retain", "operation_id": "91eac5de998b4dbd946374ba1a34d27b", "revision": 75, "software": {"identity": "tutorial-factory", "version": "2"}}
```

This time the memory mode is `retain`: version 2 starts with the memory
version 1 left behind, which holds its count of units built. The server
allows that because both versions were published with the same
`--memory-schema` label. The label is your statement that the two versions
store memory in the same shape. If you change what a controller keeps in
memory, publish it with a new label and deploy it with `reset`.

If the publish fails with `software_version_conflict`, version 2 already
exists with different contents. Pick the next version number and use it in
both commands.

Step once and look:

```bash
.venv/bin/axium ops step
.venv/bin/axium observe | .venv/bin/python -m json.tool
.venv/bin/axium targets
```

In the `observe` output, `storage.amount` is back to 0 and
`previous_outcomes` reports what happened to the action the base's
controller asked for on that tick:

```json
"previous_outcomes": [
    {"action": "manufacture", "index": 0, "reason": null, "status": "applied"}
]
```

`targets` lists a new unit, which is also in the base's camera view:

```json
{"entity_id": 4, "position": {"x": 1, "y": 8}, "software": null}
```

It is entity 4 because the deposit, which you have not seen, is entity 3.
Its position depends on which cells next to the base were free, so yours
may differ.

## Give the new unit a controller

`"software": null` means entity 4 has no controller, so it does nothing.
It also has an empty battery, because units are built that way.

`patrol.py` in your directory is a controller for this situation. It asks
the base to charge its unit until the battery is full, then walks the unit
around the cells next to the base. It needs to be told where the base is,
and you tell it by supplying its starting memory in a file:

```bash
echo '{"home": {"x": 1, "y": 7}}' > patrol-memory.json
.venv/bin/axium software publish patrol.py \
  --identity tutorial-patrol --version 1 --memory-schema tutorial-patrol-v1
.venv/bin/axium deployments install 4 \
  --identity tutorial-patrol --version 1 \
  --memory-mode reset --memory-file patrol-memory.json
```

`install` is for an entity with no controller; `replace` is for one that
has a controller already. `--memory-file` sets the memory the controller
starts with, and the position in it is your base's, from `observe`.

Now step a few times, running `targets` after each step to follow
entity 4:

```bash
.venv/bin/axium ops step
.venv/bin/axium targets
```

For the first few ticks the unit stays where it is while it charges. Then
its position starts to change from tick to tick. You will also see
entity 2 come and go as it keeps gathering.

## Let the world run

So far the clock has only moved when you stepped it. Resume the world and
the server ticks it every five seconds without you:

```bash
.venv/bin/axium ops resume
```

Wait about fifteen seconds, then:

```bash
.venv/bin/axium ops status
.venv/bin/axium ops pause
```

`committed_tick` in the first reply has gone up by two or three. The
second reply shows `"state": "paused"`, and the tick count now stays put
until you step or resume. `ops step` only works while the world is paused.

A running world does not need the client, or Terminal B, at all. It does
need the server: when the server is stopped, the world stops with it and
picks up where it left off when the server starts again.

## Stop and restart the server

Pause the world as above, then in **Terminal A** press Ctrl-C and wait for
`Finished server process`. Start the server again with the same command as
before. Do not run `init` again:

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_TUTORIAL/world"
```

In **Terminal B**:

```bash
.venv/bin/axium ops status
.venv/bin/axium targets
```

The world is paused at the tick where you left it, and your controllers
are still deployed. If `state` is `initializing`, ask again in a second.
Everything about the world is kept in `world/`. No ticks happen while the
server is down.

Two things will stop a world from starting again, so avoid both for a
world you care about:

- Changing the code in `server/`, for example with `git pull`. A world
  only runs on the exact copy of Axium that created it.
- Moving or renaming `server/` or `world/`.

[Retaining a world](SERVER.md#retaining-a-world) explains why, and
[Install and run a world](SERVER.md) covers running a server for longer
than a tutorial.

## If something goes wrong

| You see | Cause | Fix |
| --- | --- | --- |
| `error: Failed to spawn` in Terminal A | You are not in `server/`, or `uv sync` did not finish | `cd "$AXIUM_TUTORIAL/server"` and run the `uv sync` command again |
| `"error": "connection_failed"` | The server is not running, or `AXIUM_URL` has the wrong port | Check Terminal A; check `echo $AXIUM_URL` |
| `"error": "unauthorized"` | `AXIUM_TOKEN_FILE` is not set in this terminal, or names another world's token | Run the two `export` lines again |
| `"error": "invalid_configuration"` | `AXIUM_TOKEN_FILE` names a file that does not exist or cannot be read | Check the path in the `export` line |
| `"error": "world_unavailable"` | The server is still starting | Wait a second and repeat the command |
| `"error": "invalid_artifact"` when publishing | The file is not valid Python | Run `.venv/bin/python -m py_compile yourfile.py` to see the syntax error |
| `axium: error: unrecognized arguments: --url` | `--url` and `--token-file` go before the command name | `axium --url ... observe` |

The server does not tell you why a deployed controller is misbehaving.
[Debugging](WRITING_CONTROLLERS.md#debugging) explains what you can do
about that.

## Start over

Keep the installed server and move the old world and controller files
aside. If the install itself was interrupted, use [Clean up](#clean-up)
instead, then start from Terminal A.

1.  Stop the server with Ctrl-C. Close any editors using the workspace.
2.  In Terminal A, even in a fresh shell, run the block below. Check the
    two printed paths before typing `move`. It uses the tutorial location
    under your home directory and refuses symbolic links.

    ```bash
    export AXIUM_TUTORIAL="$HOME/axium-first-world"
    (
      set -eu
      cd -P "$AXIUM_TUTORIAL"
      test "$PWD" = "$AXIUM_TUTORIAL"
      test -x server/.venv/bin/axium-server
      test -f world/world.sqlite3
      test ! -L world
      test ! -L civilization
      printf '%s\n' "$PWD/world" "$PWD/civilization"
      printf 'Type move to set these aside: '
      read -r answer
      test "$answer" = move
      saved=$(mktemp -d "$PWD/previous.XXXXXXXX")
      echo "Keep this directory: $saved"
      mv world "$saved/"
      if [ -d civilization ]; then mv civilization "$saved/"; fi
      echo "Ready to start over"
    )
    ```

3.  Only after `Ready to start over`, run `cd "$AXIUM_TUTORIAL/server"`
    in Terminal A. Repeat the [world creation and server commands](#terminal-a-install-axium-and-start-a-world)
    starting with `init`.
4.  In a fresh Terminal B, repeat [workspace setup](#terminal-b-set-up-your-workspace)
    starting with `export AXIUM_TUTORIAL`.

The private `previous` directory holds your old files, including your
token. A saved world needs its original path to run again.

## Clean up

Stop the server. In your file manager open your home directory and
inspect `axium-first-world`. Check for controller edits and earlier
worlds in `previous` directories before moving the tutorial directory
to the trash. Emptying the trash permanently deletes those files.
Keep anything you need elsewhere first. Python and uv stay installed.

## Where to go next

- [Write your own controller](WRITING_CONTROLLERS.md) starts from an empty
  file, and shows how to test a controller before you deploy it.
- [Your starter world](STARTER_WORLD.md) has the map and the numbers you
  need to plan with.
- [Player commands and API](PLAYER.md) is the reference for everything the
  `axium` client can do.
