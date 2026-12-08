# Your first controller

Start a small persistent world, publish a controller from your own source
directory, and see it manufacture a unit. You will run both the operator's
server and the player's client on one macOS or Linux machine. Two terminals
keep those roles separate; the client talks to the server over HTTP.

This tutorial uses the implemented `starter-v1` world and protocol 5. Its
factory and gatherer are existing example software. Historical replay,
laboratory runs, remote software installation and a browser game interface
are future work.

## Before you start

Have these installed and available in your terminal:

- Git, for obtaining the Axium checkout.
- Python 3.12, the supported interpreter version.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.12.17,
  the dependency and environment tool used by this checkout.

Check with `git --version`, `uv --version` and `uv python find 3.12`.
See [Development setup](DEVELOPMENT.md#setup-and-checks) for the repository's
environment requirements. Dependency installation needs network access;
the running world needs no external service. Docker is optional: the
[Compose deployment](SERVER.md#docker-compose) is an alternative operator
setup, not an additional step in this tutorial.

Use a fresh `$HOME/axium-first-world` directory for this walkthrough. It will
contain three separate things:

| Directory | Purpose |
| --- | --- |
| `server/` | Axium checkout, server environment and built client wheel. |
| `world/` | Persistent database, credential and copied controller artifacts. |
| `civilization/` | Your editable controller source and independent client environment. |

Keep `world/` and the server environment at their original paths when
restarting. If this tutorial directory already contains a world, use the
restart instructions below or choose a new directory name in **both**
terminals. Initialization refuses to overwrite an existing civilization.

Only publish code you trust. Controllers execute with the server user's
real host permissions; this is not a sandbox. Keep the management credential
private and the listener on loopback. See the
[trust and access contract](PLAYER.md#access-and-knowledge).

## Terminal A: install and start the server

Run these commands in your first terminal. `AXIUM_TUTORIAL` is a shell
variable naming the tutorial directory; each later path is derived from it.

```bash
export AXIUM_TUTORIAL="$HOME/axium-first-world"
mkdir -p "$AXIUM_TUTORIAL"
git clone https://github.com/vhata/axium.git "$AXIUM_TUTORIAL/server"
cd "$AXIUM_TUTORIAL/server"
uv sync --locked --all-packages --python 3.12
uv build --package axium-client --wheel
```

The sync creates the checkout's `.venv` and installs its locked packages.
The build creates `dist/axium_client-0.1.0-py3-none-any.whl`, which you will
install separately for the player. No environment activation is needed.

Explicitly initialize a **new, paused** world:

```bash
uv run --no-sync python -m axium_server init \
  --data-dir "$AXIUM_TUTORIAL/world" \
  --scenario starter-v1 --seed 11 --interval 5
```

The starter has a home base, a deployed gatherer and a finite deposit.
The base begins with no stored matter. Its camera reveals nearby terrain
and units; the gatherer's own observations remain private. Initialization
also creates `world/management.token`, a credential file with owner-only
permissions. You will reference that file without printing its contents.

Start the server and leave this terminal running:

```bash
uv run --no-sync python -m axium_server serve \
  --data-dir "$AXIUM_TUTORIAL/world" --host 127.0.0.1 --port 8000
```

Wait for `Application startup complete.` The world stays paused until you
step or resume it. If port 8000 is already occupied, select another unused
port here and use that same port in Terminal B's `AXIUM_URL`.

## Terminal B: create your player workspace

Open a second terminal. Shell variables do not automatically carry over
from Terminal A, so set the directory again:

```bash
export AXIUM_TUTORIAL="$HOME/axium-first-world"
cp -R "$AXIUM_TUTORIAL/server/civilization-starter" \
  "$AXIUM_TUTORIAL/civilization"
cd "$AXIUM_TUTORIAL/civilization"
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python \
  "$AXIUM_TUTORIAL/server/dist/axium_client-0.1.0-py3-none-any.whl"
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_TUTORIAL/world/management.token"
.venv/bin/axium ops status
```

This `.venv` contains the independent client, without the engine, rules or
server packages. `AXIUM_URL` selects the local server; `AXIUM_TOKEN_FILE`
tells the client where to read its credential. The source folder can become
your own Git repository. Keep credentials and virtual environments out of
that repository.

Expect status fields `"state": "paused"`, `"committed_tick": 0` and
`"ready": true`. If the server is still initializing, wait and request
status again. A `failed` state needs investigation in Terminal A's logs;
do not try to repair it by initializing over the data.

All remaining player commands run in **Terminal B**, from
`$AXIUM_TUTORIAL/civilization`. The explicit `.venv/bin/` paths avoid
confusing the client environment with the server environment.

## Observe before changing anything

```bash
.venv/bin/axium observe
.venv/bin/axium targets
```

`observe` returns current home knowledge, including `home_entity_id`, its
own storage and camera observations. `targets` lists currently eligible
owned units within physical servicing reach of home. For this fresh starter,
the home is entity **1** and the gatherer is entity **2**; both start at
home. Check those values in your output before using `1` below.

These are gameplay views, not a global entity browser. As the gatherer
travels, it will leave the target list. That does not mean it has been
destroyed. See [player knowledge](PLAYER.md#access-and-knowledge) and
[local servicing](PLAYER.md#local-servicing-and-memory).

## Publish and activate your factory

Open the copied `factory.py` to read it. It receives a JSON request on stdin
and writes a protocol-5 JSON response to stdout. It uses only its own
storage, visible nearby floor and private memory. `BUILD_LIMIT = 0` makes
this first version wait; the existing gatherer will keep collecting matter.

Publish these exact source bytes, then replace the local home controller:

```bash
.venv/bin/axium software publish factory.py \
  --identity tutorial-factory --version 1 --memory-schema tutorial-factory-v1
.venv/bin/axium deployments replace 1 \
  --identity tutorial-factory --version 1 --memory-mode reset \
  --operation-id tutorial-factory-1
.venv/bin/axium deployments list
```

Publication stores an immutable software version. Replacement activates it
on the chosen unit. The receipt has `committed_tick: 0`: publishing and
deploying do not advance simulation time. Reset explicitly starts this
controller's memory at null; the factory initializes its own counter on
its first invocation. Other units' controllers and memories are unaffected.

The fixed operation ID lets you retry the **same** replacement intent if
its response is lost, without resetting memory again. Save the receipt.
Changing the intent requires a new ID. See
[retry semantics](PLAYER.md#retries-and-failures); in particular, a failed
`ops step` must not be blindly retried, because it might already have
committed a tick.

## Let the gatherer bring material home

While paused, each `ops step` commits exactly one tick. The following short
client script advances until the home's own observation reports at least
six matter, the existing manufacture recipe's cost. It uses only the player
SDK and stops after at most 80 steps if the expected condition is absent.

```bash
.venv/bin/python - <<'PY'
from axium_client import Client, load_config

client = Client.from_config(load_config())
for _ in range(80):
    home = client.observation()
    matter = home["observation"]["storage"]["amount"]
    if matter >= 6:
        print(f"Tick {home['tick']}: home has {matter} matter; factory is waiting.")
        break
    client.step()
else:
    raise SystemExit("Expected returned material; inspect status and home observations.")
PY
```

The gatherer travels and returns autonomously; you have not sent it
movement commands or read its private state. The factory still waits even
with enough material because its deployed build limit is zero.

## Change the source, then deploy a new version

Change the copied factory's limit from zero to one. This command makes that
single edit without requiring a particular editor:

```bash
.venv/bin/python - <<'PY'
from pathlib import Path

path = Path("factory.py")
source = path.read_text()
assert "BUILD_LIMIT = 0" in source, "Start with the copied, unedited factory."
path.write_text(source.replace("BUILD_LIMIT = 0", "BUILD_LIMIT = 1", 1))
PY
.venv/bin/axium ops step
.venv/bin/axium observe
.venv/bin/axium software list
```

The home still has no successful manufacture outcome. Editing your working
file did not change published version 1 or its SHA-256 hash. Publish the
changed bytes with a new version and activate them:

```bash
.venv/bin/axium software publish factory.py \
  --identity tutorial-factory --version 2 --memory-schema tutorial-factory-v1
.venv/bin/axium deployments replace 1 \
  --identity tutorial-factory --version 2 --memory-mode retain \
  --operation-id tutorial-factory-2
.venv/bin/axium ops step
.venv/bin/axium observe
.venv/bin/axium targets
```

Now the home's `observation.previous_outcomes` includes an applied
`manufacture` action. The local target list includes a newborn unit, entity
**4** in this unchanged starter sequence, with `software: null`. The base
has paid the material cost. These observations are the first-success check:
your source change caused a visible, committed gameplay result.

Retain carries forward the factory's private counter without disclosing it.
Both versions declare the same memory-schema label because this edit did
not change their memory format. That label is your compatibility assertion,
not an automatic migration. Version 2 counts its successful manufacture
on the next tick and stops at one unit. The new unit has no controller yet.
To explore patrol installation, run the
[extended civilization workflow](../civilization-starter/README.md) with
its own fresh paused world and a fresh, unedited source copy. That
demonstration requires tick zero.

## Run continuously, pause and restart

Let the server schedule ticks independently:

```bash
.venv/bin/axium ops resume
```

Wait at least five seconds, then:

```bash
.venv/bin/axium ops status
.venv/bin/axium ops pause
.venv/bin/axium ops status
```

The committed tick has advanced. Pause waits for an active tick's boundary;
after it returns, repeated status requests keep the same tick. Closing the
client terminal would not pause a running world.

Record the paused tick. In **Terminal A**, press Ctrl-C and wait for the
server to finish shutting down. Restart it with the same command, without
running `init` again:

```bash
uv run --no-sync python -m axium_server serve \
  --data-dir "$AXIUM_TUTORIAL/world" --host 127.0.0.1 --port 8000
```

In **Terminal B**, request `ops status`, `software list` and
`deployments list` again. The same paused tick, catalog and receipts remain;
downtime added no ticks. The durable session also retains controller
memories, which the player API does not reveal. Resume when you want the
world to run again. If you open a new client terminal, repeat its directory,
`AXIUM_URL` and `AXIUM_TOKEN_FILE` setup before using `.venv/bin/axium`.

Stopping the process preserves the civilization. Deleting `world/` deletes
its database, memories, credential and artifacts. Preserve the original
server implementation and environment as well: changing versions is not
an automatic world upgrade. Read [retaining a world](SERVER.md#retaining-a-world)
and [persistence](PERSISTENCE.md) before moving data, changing the server
or planning backups. [Player workflow](PLAYER.md), the
[client reference](../packages/client/README.md) and
[controller contract](CONTROLLERS.md) cover the next steps in detail.
