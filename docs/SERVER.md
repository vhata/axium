# Install and run a world

This page takes you from nothing to a running Axium server. It is for the
person who runs the server. Once the world is up,
[Look after a world](OPERATING.md) covers backups, logs, problems and
everything else about keeping it.

An Axium server is one program running one
[world](CONCEPTS.md#the-world-and-its-clock) on one machine. It keeps the
world on disk and advances it one
[tick](CONCEPTS.md#the-world-and-its-clock) at a time, whether or not
anyone is connected. Players talk to it with the `axium` command.

If you only want to try the game, follow
[Your first controller](GETTING_STARTED.md) instead. It installs a server
as its first step and explains less about running one.

## Before you start

Two things are worth knowing before you create a world.

- **The server is not a sandbox.** Players upload programs called
  [controllers](CONCEPTS.md#controllers), and the server runs them with
  your user's permissions. Run a server only for people you trust, and
  leave it listening on your own machine only, which is the default.
  [Trust and safety](CONCEPTS.md#trust-and-safety) has the full
  explanation.
- **A world only opens with the copy of Axium that created it.** If you
  update or edit the code you install below, the world stops opening
  until you put the code back. For a world you care about, do not run
  `git pull` in the server's directory.
  [Retaining a world](OPERATING.md#retaining-a-world) has the detail.

## Choose how to run it

There are two ways to run the server. Follow one of them from start to
finish; you do not need the other.

| Way | You need | Choose it if |
| --- | --- | --- |
| [Run it directly](#run-it-directly) | Git, uv and Python 3.12, on macOS or Linux | You do not use Docker, or you want the simplest way to play from the same machine |
| [Run it in Docker](#run-it-in-docker) | Git, and Docker with the Compose plugin | You would rather not install Python tools for the server, or you want it kept apart from the rest of the machine |

Both put everything under one directory, `$HOME/axium`, which the
commands call `AXIUM_HOME`. You can choose another location, as long as
you do not move it afterwards.

## Run it directly

### Step 1: Check your tools

| Tool | Check | You should see |
| --- | --- | --- |
| Git | `git --version` | Any recent version |
| [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python packages | `uv --version` | `uv 0.12.17` or later |
| Python 3.12 | `uv python find 3.12` | The path of a Python 3.12 interpreter |

If the last check prints an error, run `uv python install 3.12`. Axium
needs Python 3.12 exactly; 3.13 will not work.

### Step 2: Download and install

Open a terminal. It will end up running the server, so this page calls it
the **server terminal**.

```bash
export AXIUM_HOME="$HOME/axium"
mkdir -p "$AXIUM_HOME"
git clone https://github.com/vhata/axium.git "$AXIUM_HOME/server"
cd "$AXIUM_HOME/server"
uv sync --locked --all-packages --python 3.12
```

The last command creates `.venv/` inside `server/` and installs the server
and the `axium` client into it. It takes a minute or two the first time
and uses a little over 100 MB. Without `--all-packages` uv installs
neither the server nor the client.

Record which version you installed, somewhere outside `$AXIUM_HOME`. A
world only opens with the version that created it, and this is how you
find that version again:

```bash
git rev-parse HEAD
```

### Step 3: Create a world

Still in `$AXIUM_HOME/server`:

```bash
uv run --no-sync axium-server init --data-dir "$AXIUM_HOME/world"
```

`uv run --no-sync` runs a program from `.venv/` without changing what is
installed there. `init` creates the directory `$AXIUM_HOME/world`, puts
the world in it, prints where the database is and stops:

```json
{"database": "/Users/you/axium/world/world.sqlite3", "state": "paused"}
```

The directory you give to `--data-dir` is the world's **data directory**.
Give it as a full path, as the command above does. The world records that
path and expects to stay there.

The world is created paused, with five seconds between ticks.
[`init` in the server reference](SERVER_REFERENCE.md#init) lists the
options that change this. `init` never overwrites an existing world.

### Step 4: Start the server

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_HOME/world"
```

```text
INFO:     Started server process [18523]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

The server keeps this terminal busy until you stop it. Anything it has to
tell you later, including the reason for a failure, is printed here.

These lines mean the web server is up. They do not tell you that the
world opened, so check it in the next step.

`serve` listens on `127.0.0.1` port `8000`, which only programs on the
same machine can reach. `--port NUMBER` chooses another port. Leave
`--host` alone unless you mean to open the server to other machines,
which [A player on another machine](#a-player-on-another-machine)
covers.

### Step 5: Check it and start the clock

Leave the server running and open a second terminal:

```bash
export AXIUM_HOME="$HOME/axium"
cd "$AXIUM_HOME/server"
export AXIUM_TOKEN_FILE="$AXIUM_HOME/world/management.token"
.venv/bin/axium ops status
```

Creating the world wrote a secret, the **management token**, into the
file `management.token`. Every command that reads or changes the world
needs it, for operator and player alike; there are no separate user
accounts. `AXIUM_TOKEN_FILE` tells the client where the token is. If you
chose another port, also run `export AXIUM_URL=http://127.0.0.1:PORT`.

`ops status` asks the server how the world is:

```json
{"committed_tick": 0, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

`"ready": true` means the world is open. If you see `"state": "failed"`,
go to [Troubleshooting](OPERATING.md#troubleshooting).
[Status and the clock](#status-and-the-clock) explains the other fields.

Start the world ticking:

```bash
.venv/bin/axium ops resume
```

### Step 6: Stop and start again

To stop the server, press Ctrl-C in the server terminal. It finishes the
tick it is on, saves and exits. To start it again, run the `serve`
command from step 4.

The world is now running. Go on to [Connect a player](#connect-a-player).

## Run it in Docker

You do not need Python or uv for the server. A player on this machine
still needs them for the `axium` client; see
[Connect a player](#connect-a-player).

### Step 1: Check Docker

| Tool | Check | You should see |
| --- | --- | --- |
| Git | `git --version` | Any recent version |
| Docker with the Compose plugin | `docker compose version` | A version number |

### Step 2: Download Axium

```bash
export AXIUM_HOME="$HOME/axium"
mkdir -p "$AXIUM_HOME"
git clone https://github.com/vhata/axium.git "$AXIUM_HOME/server"
cd "$AXIUM_HOME/server"
```

Run every `docker compose` command on this page and the next from
`$AXIUM_HOME/server`. Compose finds its settings in the `compose.yaml`
file there.

Compose names the image and the world's storage after the directory,
`server`. If you keep more than one checkout called `server`, give each
its own name before going further, for example
`export COMPOSE_PROJECT_NAME=axium_trial`, and set the same name in every
terminal you use for that world. A different name selects different
storage.

Record which version you installed, somewhere outside `$AXIUM_HOME`. A
world only opens with the version that created it, and this is how you
find that version again:

```bash
git rev-parse HEAD
```

### Step 3: Choose where the world is kept

Decide this now, before the world exists. If you already created a world
in the Docker volume and want a directory instead, the short way is to
start over: `docker compose down --volumes` deletes that world, and you
can then continue from here.

| Choice | The world's files are | Choose it if |
| --- | --- | --- |
| A Docker volume (the default) | In storage that Docker manages, named `server_civilization`. You reach the files through Docker commands | You are happy to leave the files to Docker. This is the better-tested choice |
| A directory you can see | In `$AXIUM_HOME/world`, as ordinary files | You want to see the files on your own disk |

For the Docker volume there is nothing to do. Go to step 4.

For a directory, create it and tell Compose to use it. Still in
`$AXIUM_HOME/server`, with `AXIUM_HOME` set as in step 2, run these. The
second command writes a file called `compose.override.yaml` next to
`compose.yaml`:

```bash
mkdir -p "$AXIUM_HOME/world"
cat > compose.override.yaml <<EOF
services:
  axium:
    volumes:
      - $AXIUM_HOME/world:/data
EOF
```

The server in the container runs as user ID 10001 and not as you. On
Linux the directory must be writable by that user:

```bash
sudo chown 10001:10001 "$AXIUM_HOME/world"
```

The world's files then belong to that user and are private to it, so on
Linux reading or copying them yourself takes `sudo`. On macOS, Docker's
file sharing takes care of ownership, and you can skip the command. Use a directory on a local disk, not a network share. This
arrangement has been run on macOS with Colima only.

### Step 4: Build, create the world and start the server

```bash
docker compose build
docker compose run --rm axium init --data-dir /data
docker compose up -d
```

The build takes a few minutes the first time, and the image is about
300 MB. The second command creates the world and prints
`{"database": "/data/world.sqlite3", "state": "paused"}`. Inside the
container the world is always at `/data`, whichever choice you made in
step 3, so keep `--data-dir /data`. The third command starts the server
in the background.

If you chose a directory, check that the world went there:
`ls "$AXIUM_HOME/world"` lists `world.sqlite3` and `management.token`.
If it is empty, the override file was not picked up. Check that it is in
`$AXIUM_HOME/server` and holds the full path of your directory.

The world is created paused, with five seconds between ticks.
[`init` in the server reference](SERVER_REFERENCE.md#init) lists the
options that change this.

### Step 5: Check the container and start the clock

```bash
docker compose ps
```

The `STATUS` column reads `(health: starting)` at first, and within half
a minute `Up ... (healthy)`. Healthy means the world is open and able to
tick; a paused world is healthy. If it still reads `(health: starting)`
after a minute, or reads `(unhealthy)`, run `docker compose logs axium` and go to
[Troubleshooting](OPERATING.md#troubleshooting).

The image contains the `axium` client, so you can control the world from
inside the container:

```bash
docker compose exec axium axium --token-file /data/management.token ops status
```

In that command the first `axium` is the name of the container's service
and the second is the client. Creating the world wrote a secret, the
**management token**, into the file `management.token`. Every command
that reads or changes the world needs it, for operator and player alike;
there are no separate user accounts.

```json
{"committed_tick": 0, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

[Status and the clock](#status-and-the-clock) explains the fields. Start
the world ticking:

```bash
docker compose exec axium axium --token-file /data/management.token ops resume
```

The server is published on `127.0.0.1:8000` of your machine only. The log
line `Uvicorn running on http://0.0.0.0:8000` refers to the inside of the
container.

### Step 6: Stop and start the container

| Command | What it does | The world |
| --- | --- | --- |
| `docker compose stop` | Stops the server after the tick it is on | Kept |
| `docker compose start` | Starts it again | The same world |
| `docker compose restart` | Stops and starts it | Kept |
| `docker compose down` | Removes the container. `docker compose up -d` brings it back | Kept |
| `docker compose down --volumes` | Removes the container and the Docker volume | **Deleted** if it is in the Docker volume, with no confirmation and no undo. A world in a directory is kept |

The world is now running. Go on to [Connect a player](#connect-a-player).

## Status and the clock

These apply to both ways of running the server. With a direct install,
run the commands as `.venv/bin/axium ops ...` from `$AXIUM_HOME/server`.
With Docker, run them as
`docker compose exec axium axium --token-file /data/management.token ops ...`.

| `ops` command | What it does |
| --- | --- |
| `ops status` | Print the status and change nothing |
| `ops resume` | Start ticking. The first tick happens one interval later |
| `ops pause` | Stop ticking, after any tick already under way has finished |
| `ops step` | Advance exactly one tick. Only works while paused |
| `ops interval 2` | Change the time between ticks to 2 seconds. The setting is saved with the world |

Each prints the status afterwards:

| Field | Meaning |
| --- | --- |
| `state` | `paused` or `running` for a healthy world. `failed` means the world could not be opened or hit an error |
| `committed_tick` | How many ticks the world has completed and saved |
| `tick_interval` | Seconds between ticks while running |
| `ready` | `true` when the world is open and able to tick. A paused world is ready |
| `error_code` | `null` when all is well. Otherwise a short name for what went wrong |
| `recovery_required` | `true` when the server needs you to fix something and restart it |

The server remembers across restarts whether the world was paused or
running. Time the server spends stopped does not count: it does not run
extra ticks afterwards to catch up.

## Connect a player

A player's commands need three things: the server's address, the
management token, and the `axium` client. These steps are for a player on
the server machine, under the same user account. The token grants full
control of the world, so give it only to people you would let run
programs on this machine.

**Direct install.** You already have all three. The client is
`$AXIUM_HOME/server/.venv/bin/axium` and the token is
`$AXIUM_HOME/world/management.token`, as in
[step 5](#step-5-check-it-and-start-the-clock). The rest of this section
is for a player who wants the client in a directory of their own.

**Docker.** The client inside the container is enough for the `ops`
commands. To write and deploy controllers, a player needs the client on
the machine itself, which takes the two steps below.

### Get the token file (Docker only)

Copy the token out of the container into a fresh private directory. From
`$AXIUM_HOME/server`:

```bash
(
  set -eu
  umask 077
  dir=$(mktemp -d "$PWD/../axium-token.XXXXXXXX")
  docker compose exec -T axium cat /data/management.token > "$dir/management.token"
  test -s "$dir/management.token"
  echo "$dir/management.token"
)
```

It prints the path of the copy. Use only a path printed on success. This
works for a world in the Docker volume and for one in a directory.

### Install the client in a player directory

This needs uv and Python 3.12 (see
[the checks for a direct install](#step-1-check-your-tools)). From
`$AXIUM_HOME/server`, build the client as a wheel, which is an installable
Python package:

```bash
uv build --package axium-client --wheel
```

The last line names a file under `dist/`. Install it in a new directory
for the player. If `dist/` holds more than one client wheel, use the
filename the build printed in place of the `*` pattern.

```bash
export AXIUM_HOME="$HOME/axium"
mkdir "$AXIUM_HOME/player" && cd "$AXIUM_HOME/player" &&
  uv venv --python 3.12 .venv &&
  uv pip install --python .venv/bin/python "$AXIUM_HOME"/server/dist/axium_client-*.whl
```

Then, from `$AXIUM_HOME/player`, point the client at the server and the
token. For Docker, set `AXIUM_TOKEN_FILE` to the path that
[Get the token file](#get-the-token-file-docker-only) printed, in place
of the path shown here.

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_HOME/world/management.token"
.venv/bin/axium ops status
```

Look for `"ready": true`. Continue with
[Player commands and API](PLAYER.md#connecting).

### A player on another machine

The server has no HTTPS and one token with full control, so by default
it accepts connections from its own machine only. A player elsewhere
needs three things: the client, a copy of the token file, and one of the
two routes below.

For the client, their machine needs uv and Python 3.12. Copy them the
wheel that [the build above](#install-the-client-in-a-player-directory)
left in `$AXIUM_HOME/server/dist/`. They install it with the same
`uv venv` and `uv pip install` commands, in a directory of their own,
giving the path of their copy of the wheel. Send the token file over a
channel you trust, such as `scp`.

**Through SSH (safer).** If the player has an SSH login on the server
machine, they forward a local port to the server and leave that command
running:

```bash
ssh -N -L 8000:127.0.0.1:8000 USER@SERVER
```

`USER@SERVER` is their login on the server machine. The command prints
nothing while it works. Their client then uses the default address, `http://127.0.0.1:8000`, as if the server were
local. The traffic is encrypted and the server stays closed to every
other machine. Nothing on the server changes.

**Over the network, unencrypted.** Do this only on a network where you
trust every machine and person, such as your own home network, and never
across the internet. The token crosses the network in the clear on every
request. Anyone who reads it can publish controllers, which run as
programs with your permissions on the server machine.

First open the server to the network.

**Direct install.** Stop the server with Ctrl-C. From
`$AXIUM_HOME/server`, start it again with `--host 0.0.0.0`, which makes
it listen on every network address of the machine:

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_HOME/world" --host 0.0.0.0
```

The last line it prints then reads
`Uvicorn running on http://0.0.0.0:8000`.

**Docker.** Publish the port on every address by editing
`compose.override.yaml` in `$AXIUM_HOME/server`. If you did not create
that file in step 3, create it with this content:

```yaml
services:
  axium:
    ports: !override
      - "8000:8000"
```

If you did create it in step 3, it holds the line that keeps your world
in a directory. Do not replace the file. Add the two `ports` lines under
the same `axium:` entry, so that it keeps its `volumes` lines:

```yaml
services:
  axium:
    volumes:
      - /full/path/to/world:/data
    ports: !override
      - "8000:8000"
```

Then run `docker compose up -d`, which recreates the container with the
new setting. If your Docker Compose rejects the `!override` tag, leave
the override file as it was and change the `ports` line in
`compose.yaml` to `- "8000:8000"`.

On Linux, ports that Docker publishes usually bypass firewalls such as
ufw and firewalld. Do not count on a host firewall to limit who can
reach the port.

Then the player tells their client to accept plain HTTP, using the
server machine's address in place of `SERVER`:

```bash
export AXIUM_URL=http://SERVER:8000
export AXIUM_ALLOW_INSECURE_HTTP=1
export AXIUM_TOKEN_FILE=/path/to/their/copy/of/management.token
.venv/bin/axium ops status
```

They run this from the directory where they installed the client, and
should see the status with `"ready": true`. Without
`AXIUM_ALLOW_INSECURE_HTTP=1` the client refuses the address before
sending anything. If the client reports `connection_failed`, a
firewall on the server machine may be blocking port 8000.

## Where to go next

- [Look after a world](OPERATING.md): where the files are, logs, backup
  and restore, what must not change, removing Axium and troubleshooting.
- [Server reference](SERVER_REFERENCE.md): every server command and
  option, the HTTP interface, and the rules for scheduling and shutdown.
- [Your first controller](GETTING_STARTED.md): play in the world you
  created.
