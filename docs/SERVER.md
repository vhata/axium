# Install and run a world

This page is for the person who runs an Axium server. It takes you from
nothing to a running world, then covers what you need to keep that world
alive: where its files are, how to stop and start it, how to back it up
and restore it, and what to do when it will not start.

An Axium server is one program running one
[world](CONCEPTS.md#the-world-and-its-clock) on one machine. It keeps the
world in a directory on disk and advances it one
[tick](CONCEPTS.md#the-world-and-its-clock) at a time, whether or not
anyone is connected. Players talk to it with the `axium` command.

If you only want to try the game, follow
[Your first controller](GETTING_STARTED.md) instead. It installs a server
as its first step and explains less about running one.

There are two ways to run the server. Both are covered here, and you only
need one.

| Way | You need | Choose it if |
| --- | --- | --- |
| [Directly on your machine](#install) | Git, uv and Python 3.12 on macOS or Linux | You also want to play from the same machine, or you do not use Docker |
| [In Docker](#docker-compose) | Docker with the Compose plugin | You would rather not install Python tools, or you want the server kept apart from the rest of the machine |

## Three things to know first

**The server is not a sandbox.** [Controllers](CONCEPTS.md#controllers),
the programs that players upload to drive their units, run as ordinary
programs with your user's permissions. Anyone who has the world's
management token can run code on your machine. Run a server only for people
you trust, and leave it listening on your own machine only, which is the
default. [Trust and safety](CONCEPTS.md#trust-and-safety) has the full
explanation.

**A world is tied to the exact copy of Axium that created it.** When the
server opens a world it checks that its own code and its Python
interpreter are byte for byte the ones the world was created with. If you
update Axium, edit its files or switch to another branch, the world will
not start. Worlds created by this version have no upgrade path yet. So,
for a world you care about, do not run `git pull` in the server's
directory. [Retaining a world](#retaining-a-world) lists exactly what has
to stay the same and how to get back if you change it by accident.

**There is one management token.** Creating a world writes a secret into a
file called `management.token`. Every command that reads or changes the
world needs it, for operator and player alike. There are no separate user
accounts.

## Where things live

A direct install has two directories. This page puts both under
`$HOME/axium`, and the commands use the variable `AXIUM_HOME` for that
path. You can choose another location, as long as you then leave it alone.

| Path | What it is | Can you delete it |
| --- | --- | --- |
| `$AXIUM_HOME/server/` | The program: a copy of the Axium code and, in `.venv/`, the Python packages it needs | Only if you put the same version back at the same path. See [Retaining a world](#retaining-a-world) |
| `$AXIUM_HOME/world/` | The world. This is the **data directory** | No. Deleting it deletes the world |

Keep the data directory outside the `server/` directory, so that cleaning
up or replacing the code can never touch the world.

Creating a world puts these files in the data directory:

| File | What it holds |
| --- | --- |
| `world.sqlite3` | The whole world and its history, the server's settings, the list of published controllers and the players' notes. It is an SQLite database |
| `management.token` | The management token. Readable only by you |
| `artifacts/` | The controller programs the world runs. It starts with the two example controllers, `gather.py` and `manufacture.py`, and gains one read-only file each time a player publishes a controller |
| `initialization.json` | A record of how the world was created: the scenario, the seed and the two starting controllers. Nothing reads it after creation; it is there for you |
| `.owner.lock` | An empty file the server locks while it runs, so that two servers cannot open the same world. Leave it where it is |

While the server is writing you may also see `world.sqlite3-journal` for a
moment. The server writes no log files and no process ID file.

With Docker the same files live inside a Docker volume, not in a directory
you can see. [Docker Compose](#docker-compose) explains how to reach them.

## Install

Skip to [Docker Compose](#docker-compose) if you are using Docker.

Check that you have the tools:

| Tool | Check | You should see |
| --- | --- | --- |
| Git | `git --version` | Any recent version |
| [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python packages | `uv --version` | `uv 0.12.17` or a later 0.12 release |
| Python 3.12 | `uv python find 3.12` | The path of a Python 3.12 interpreter |

If the last check prints an error, run `uv python install 3.12`. Axium
needs Python 3.12 exactly; 3.13 will not work.

Open a terminal. This one will end up running the server, so this page
calls it the **server terminal**.

```bash
export AXIUM_HOME="$HOME/axium"
mkdir -p "$AXIUM_HOME"
git clone https://github.com/vhata/axium.git "$AXIUM_HOME/server"
cd "$AXIUM_HOME/server"
uv sync --locked --all-packages --python 3.12
```

The last command creates `.venv/` inside `server/` and installs the server
and the `axium` client into it. It takes a minute or two the first time
and uses a little over 100 MB. The `--all-packages` option matters:
without it uv installs neither the server nor the client.

Write down which version you installed. You will need it if the code is
ever changed by accident:

```bash
git rev-parse HEAD
```

## Create a world

In the server terminal, still in `$AXIUM_HOME/server`:

```bash
uv run --no-sync axium-server init --data-dir "$AXIUM_HOME/world"
```

`uv run --no-sync` runs a program from `.venv/` without changing what is
installed there. `init` creates the data directory and everything in it,
then prints where the database is and stops:

```json
{"database": "/Users/you/axium/world/world.sqlite3", "state": "paused"}
```

Always give `--data-dir` as a full path, as the command above does. The
world records that path and expects to stay there.

`init` takes a few options:

| Option | Default | What it does |
| --- | --- | --- |
| `--data-dir PATH` | None. Required | Where to create the world |
| `--interval SECONDS` | `5` | How long the server waits between ticks while the world is running. From `0.01` to `86400`. You can change it later |
| `--running` | Off | Start ticking as soon as the server starts. Without it the world is created **paused** and waits for a `resume` command |
| `--seed NUMBER` | `11` | The number that seeds the world's random choices. A seed repeats the random sequence. Controller input, timeouts and external state can still change play |
| `--scenario NAME` | `starter-v1` | Which world to create. `starter-v1` is the only one. [Your starter world](STARTER_WORLD.md) describes it |

`init` never overwrites anything. Run against a directory that already
holds a world, it prints `axium-server: initialization requires a new
world and artifact directory` and changes nothing. To make a second world,
give it a different directory.

## Start the server

In the server terminal:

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

These Uvicorn lines mean the web server is up. They do not tell you that the
world opened. `serve` keeps running even when it cannot open the world, so
check its status from a second terminal, as the next section shows.

`serve` listens on `127.0.0.1` port `8000`, which only programs on the
same machine can reach. `--port NUMBER` chooses another port. `--host
ADDRESS` changes the bind address. Leave it on loopback. The server
speaks plain HTTP and the [client requires HTTPS](../packages/client/README.md#configuration)
for other hosts. Changing the bind address alone cannot provide remote
play.

## Control it from a second terminal

Leave the server running and open another terminal. The `axium` client
was installed alongside the server, so run it from the same directory:

```bash
export AXIUM_HOME="$HOME/axium"
cd "$AXIUM_HOME/server"
export AXIUM_TOKEN_FILE="$AXIUM_HOME/world/management.token"
.venv/bin/axium ops status
```

`AXIUM_TOKEN_FILE` tells the client where the management token is. `ops
status` asks the server how the world is:

```json
{"committed_tick": 0, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

The fields that matter day to day:

| Field | Meaning |
| --- | --- |
| `state` | `paused` or `running` for a healthy world. `failed` means the world could not be opened or hit an error; see [Troubleshooting](#troubleshooting) |
| `committed_tick` | How many ticks the world has completed and saved |
| `tick_interval` | Seconds between ticks while running |
| `ready` | `true` when the world is open and able to tick. A paused world is ready |
| `error_code` | `null` when all is well. Otherwise a short name for what went wrong |
| `recovery_required` | `true` when the server needs you to fix something and restart it |

These commands control the clock. Each prints the status afterwards.

| Command | What it does |
| --- | --- |
| `.venv/bin/axium ops resume` | Start ticking. The first tick happens one interval later |
| `.venv/bin/axium ops pause` | Stop ticking, after any tick already under way has finished |
| `.venv/bin/axium ops step` | Advance exactly one tick. Only works while paused |
| `.venv/bin/axium ops interval 2` | Change the time between ticks to 2 seconds. The setting is saved with the world |

The server remembers across restarts whether the world was paused or
running. Time the server spends stopped does not count: it does not run
extra ticks afterwards to catch up.

If you used a different port, tell the client with
`export AXIUM_URL=http://127.0.0.1:PORT`.

To stop the server, press Ctrl-C in the server terminal. It finishes the
tick it is on, saves and exits. To start it again, run the same `serve`
command.

### Connect a player

These steps assume you play on the server machine under the same user
account. The token grants full control. Give the player the loopback URL,
the private token file path and the client wheel (an installable Python
package). From `$AXIUM_HOME/server`, build the wheel with:

```bash
uv build --package axium-client --wheel
```

The last line names a file under `dist/`. In a new terminal with uv and
Python 3.12, install that wheel in a fresh player directory. If you see
more than one client wheel, use just the filename the build printed.

```bash
export AXIUM_HOME="$HOME/axium"
mkdir "$AXIUM_HOME/player" && cd "$AXIUM_HOME/player" &&
  uv venv --python 3.12 .venv &&
  uv pip install --python .venv/bin/python "$AXIUM_HOME"/server/dist/axium_client-*.whl
```

After the install succeeds, run these commands from `$AXIUM_HOME/player`.
Use the server's actual port and token file path.

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_HOME/world/management.token"
.venv/bin/axium ops status
```

Look for `"ready": true` and the same tick as the operator on a paused
world. Continue with [Player commands and API](PLAYER.md#connecting).

## Docker Compose

This section is the Docker route from start to finish. You need Docker
with the Compose plugin (`docker compose version` prints a version), and
Git to download Axium. You do not need Python or uv.

Compose names the image and volume after the project. By default the
project name is the checkout directory name (`server` below). If you
keep multiple checkouts called `server`, set a different
`COMPOSE_PROJECT_NAME` for each before building, for example
`export COMPOSE_PROJECT_NAME=axium_trial`. Use the same name in every
terminal for that world. Changing it selects different storage.

Download Axium and build the image. The build takes a few minutes the
first time and the image is about 300 MB.

```bash
export AXIUM_HOME="$HOME/axium"
mkdir -p "$AXIUM_HOME"
git clone https://github.com/vhata/axium.git "$AXIUM_HOME/server"
cd "$AXIUM_HOME/server"
docker compose build
```

Run every `docker compose` command on this page from
`$AXIUM_HOME/server`. Compose finds its settings in the `compose.yaml`
file there.

Create the world, then start the server in the background:

```bash
docker compose run --rm axium init --data-dir /data
docker compose up -d
```

The first command prints
`{"database": "/data/world.sqlite3", "state": "paused"}`. `init` takes the
same [options](#create-a-world) as in a direct install. Keep `--data-dir
/data`; that is where the container expects the world.

Check that it is up, and look at its output:

```bash
docker compose ps
docker compose logs --tail 20 axium
```

Within half a minute the `STATUS` column of `docker compose ps` reads
`Up ... (healthy)`. Healthy means the world is open and able to tick. A
paused world is healthy.

### Where the world is

Inside the container the data directory is `/data`. Docker keeps it in a
**named volume**, which is storage that Docker manages and that outlives
the container. Compose names the volume after the project, so with the default name
here it is `server_civilization`. Confirm the name with:

```bash
docker volume ls --filter name=civilization
```

Stopping, restarting or removing the container leaves the volume, and so
the world, untouched. Only removing the volume deletes the world.

| Command | Effect on the world |
| --- | --- |
| `docker compose stop` | Stops the server. The world is kept |
| `docker compose start` | Starts it again with the same world |
| `docker compose restart` | Stops and starts it |
| `docker compose down` | Removes the container. The world is kept, and `docker compose up -d` brings it back |
| `docker compose down --volumes` | **Deletes the world.** There is no confirmation and no undo |

The server is published on `127.0.0.1:8000` of your machine only. The log
line `Uvicorn running on http://0.0.0.0:8000` refers to the inside of the
container.

### Control it

The image contains the `axium` client, so you can run commands inside the
container without installing anything else:

```bash
docker compose exec axium axium --token-file /data/management.token ops status
docker compose exec axium axium --token-file /data/management.token ops resume
```

The `ops` commands are the ones described under
[Control it from a second terminal](#control-it-from-a-second-terminal).
The first `axium` is the name of the container's service and the second is
the client.

For a client on the Docker host, copy the token to a fresh private
directory. From `$AXIUM_HOME/server` run:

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

Use only the path printed on success. Follow [Connect a player](#connect-a-player)
on this machine with that path for `AXIUM_TOKEN_FILE`. Building and
installing the client on the host requires uv and Python 3.12.

### Back up and restore the volume

With the named volume and the service **running**, run this block from
`$AXIUM_HOME/server`. It pauses the world, prints the status, then stops
the service for you. Note the `committed_tick` it prints. The backup
contains the exact image of the stopped container and a private archive
of its data, including the management token. Keep the container until
backup finishes.

```bash
(
  set -eu
  umask 077
  docker compose exec -T axium axium --token-file /data/management.token ops pause
  docker compose stop
  container=$(docker compose ps -aq axium)
  image=$(docker inspect --format '{{.Image}}' "$container")
  backup=$(mktemp -d "$PWD/../backup.XXXXXXXX")
  echo "$image" > "$backup/image.id"
  docker image save "$image" > "$backup/image.tar"
  docker run --rm --network none --volumes-from "$container:ro" \
    --entrypoint tar "$image" -C /data -cf - . > "$backup/world.tar"
  tar -tf "$backup/world.tar" > /dev/null
  echo "Backup complete: $backup"
)
```

Keep all three files together. If you do not see `Backup complete`, keep
your previous backup and investigate the error. To continue with the
original world run `docker compose start` and resume when ready.

**Restore into a fresh volume.** Stop the original service first. Set
`backup` to the directory printed above. Use only your own trusted
archives. Docker generates a new volume name on each run. Save that
name and the image ID it prints.

```bash
backup=/full/path/to/backup.XXXXXXXX
(
  set -eu
  docker compose stop
  docker image load < "$backup/image.tar"
  image=$(cat "$backup/image.id")
  docker image inspect "$image" > /dev/null
  volume=$(docker volume create)
  echo "Volume $volume, image $image"
  docker run --rm -i --network none -v "$volume:/data" \
    --entrypoint tar "$image" -C /data -xpf - < "$backup/world.tar"
  docker run --rm --network none -v "$volume:/data" "$image" validate --data-dir /data
)
```

Stop on any error. Check the [validation result](#check-a-world-without-starting-it)
and compare `committed_tick` with the tick you recorded. If they agree,
substitute the printed values below to start the restored copy on the
usual port. Choose an unused container name.

```bash
docker run -d --init --stop-timeout 45 --name axium-restored \
  -p 127.0.0.1:8000:8000 -v VOLUME:/data IMAGE_ID
docker logs axium-restored
```

Once ready, check status and player data using the saved token. Keep the
original volume and backups. Use `docker stop axium-restored` and
`docker start axium-restored` for the restored world. Compose still
controls the original. To fall back, stop the restored container before
starting the original with `docker compose start`.

### Keep the world in a directory you can see

If you would rather have the world's files in an ordinary directory, add a
file called `compose.override.yaml` next to `compose.yaml` before you
create the world:

```yaml
services:
  axium:
    volumes:
      - /full/path/to/world:/data
```

Create the directory first. The server in the container runs as user ID
10001 and not as you. On Linux the directory must be writable by that
user, for example with `sudo chown 10001:10001 /full/path/to/world`. On
macOS, Docker's file sharing takes care of ownership. Use a directory on a
local disk, not a network share.

This arrangement has been run on macOS with Colima only. The named volume
is the better-tested choice.

### Check a stopped world

`docker compose stop`, then:

```bash
docker compose run --rm axium validate --data-dir /data
```

[Check a world without starting it](#check-a-world-without-starting-it)
explains the output.

## Looking after a world

The commands in this section are for a direct install. For Docker, the
sections above give the equivalents.

### Logs

The server prints to the terminal it was started in and nowhere else. It
writes no log file, so if you need to keep the output, redirect it
yourself:

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_HOME/world" 2>&1 | tee -a "$AXIUM_HOME/server.log"
```

With Docker, `docker compose logs axium` shows the same output.

Axium writes time-stamped messages to standard error alongside Uvicorn.
Look for `Opening world`, then `World ready` with the clock state and
committed tick. Pausing, resuming and stopping also produce a line.
On failure look for `error_code` and the last line of the traceback.
Keep logs private because they can include local paths and error details.
Individual ticks, HTTP requests and controller output are not logged.

### Is it healthy

Two addresses answer without a token, for use by monitoring tools:

```bash
curl http://127.0.0.1:8000/livez
curl http://127.0.0.1:8000/readyz
```

`/livez` returns `{"live":true}` whenever the server process can answer,
even if the world has failed. `/readyz` returns the same status as `ops
status`, with HTTP 200 when the world is open and HTTP 503 when it is not.
`/readyz` is the one to watch.

### Back up

Pause the world, note the committed tick and stop the server with
Ctrl-C. From `$AXIUM_HOME/server`, make a fresh private backup:

```bash
(
  set -eu
  umask 077
  test ! -L ../world
  test -f ../world/world.sqlite3
  mkdir -p "../backups"
  backup=$(mktemp -d "$PWD/../backups/world.XXXXXXXX")
  cp -a ../world "$backup/world"
  git rev-parse HEAD > "$backup/version"
  echo "Backup complete: $backup"
)
```

Use only a directory printed after success. Each run chooses a new name.
If `world` is a symbolic link, stop and back up the actual directory
at its original path. Copying just the link leaves you without a backup.

Copy the directory as a whole. The database alone is not enough, because
the world also needs the controller files in `artifacts/`. Three things to
watch:

- Copy only while the server is stopped.
- Keep file permissions, as `cp -a` does. The server refuses a token file
  that other users can read.
- Do not use a backup tool that saves space with hard links, such as
  `rsync --link-dest` or `cp -l`, to produce the copy you restore from.
  The server refuses a database or token file that has a second name.

The backup contains the management token. A backup only opens with the same
version of Axium, so note the version next to it (`git rev-parse HEAD` in
`$AXIUM_HOME/server`).

### Restore

Stop the server. From `$AXIUM_HOME/server`, set `backup` to the saved
directory. Check `cat "$backup/version"` against `git rev-parse HEAD`.
With the original code and interpreter in place, stage a complete copy
before moving any existing world aside. This changes which world starts.

```bash
backup=/full/path/to/backups/world.XXXXXXXX
(
  set -eu
  test ! -L "$backup/world"
  test -f "$backup/world/world.sqlite3"
  saved=$(mktemp -d "$PWD/../restore.XXXXXXXX")
  echo "Restore directory: $saved"
  cp -a "$backup/world" "$saved/copy"
  test ! -L ../world
  if [ -e ../world ]; then
    mv ../world "$saved/previous"
  fi
  mv "$saved/copy" ../world
  .venv/bin/axium-server validate --data-dir "$PWD/../world"
)
```

Stop on any error. Keep the restore directory and backup. The old world,
if moved, is in `previous`. Check the saved tick against the
[validation output](#check-a-world-without-starting-it) before starting
the server. Check `ops status`, publications and notes after restart.
Changes made after the backup remain only in the previous copy.

Restore to the original path. Each deployed controller records its
script's full path. Both `serve` and `validate` refuse a copy whose
controllers point outside its own `artifacts/` directory, even if the
original files still exist.

### Disk space and start-up time

The database keeps the full history of the world and never shrinks. In
runs of the starter world it grew by about 17 KB per tick. At the default
interval of 5 seconds that would be roughly 290 MB a day if the growth
stays the same, which it may not as a world gets busier. There is no
command to trim the history. Pause a world you are not using, or choose a
longer interval.

Each time the server starts it re-reads that history to check it, so
start-up gets slower as the world ages. A new world is ready in under a
second; worlds a few hundred ticks old took a few seconds on a laptop.
Until the check finishes, `ops status` reports `initializing` and commands
return `world_unavailable`. The measurements are in the
[server validation record](records/SERVER_VALIDATION.md#growth-and-start-up-measurements).

### Check a world without starting it

Two commands examine a stopped world. Both refuse to run while a server
has the world open.

```bash
uv run --no-sync axium-server validate --data-dir "$AXIUM_HOME/world"
```

```json
{"committed_tick": 644, "developer_diagnostics": true, "epoch": 0, "implementation_fingerprint": "9da7daa95324", "paused": true, "provenance": null, "revision": 644, "schema_version": 3, "session_hash": "69c16912e506bcbdc17eaa04b2ad4171842be28a54c8e73d28371402bfc5440a", "snapshot_hash": "9e6c890ddb30d5eca4dd74aba71845bc040b8e726e0b6cc5d9a3699436e53c2d"}
```

`validate` checks history, controller files, settings and the token
offline. On failure it prints `axium-server:` and the reason, then exits
with status 1. After a restore compare `committed_tick` with the tick
you backed up. `paused` is the stored preference. Recovery from an
[interrupted tick](#if-the-server-was-killed) can override it. Check
`ops status` after startup.

`session_hash` fingerprints the simulation snapshot, deployments and
previous events. Copies can match while their notes, software catalog,
operation receipts or settings differ. Check these separately.
`schema_version` identifies the storage format. `epoch` is 0 and
`provenance` is `null` unless the world came through an
[upgrade](UPGRADING.md). `implementation_fingerprint` identifies the
Python build and core game code. Validation also checks the server
package separately.

`axium-server inspect --data-dir ...` is a quicker, shallower version that
prints the tick and the fingerprints without checking the controller
files.

### Change the management token

Do this if the token may have leaked. Stop the server, then:

```bash
(
  set -eu
  cd "$AXIUM_HOME/world"
  test -f world.sqlite3
  umask 077
  dir=$(mktemp -d .token.XXXXXXXX)
  "$AXIUM_HOME/server/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(32))' > "$dir/new"
  test -s "$dir/new"
  chmod 600 "$dir/new"
  test ! -d management.token
  mv -f "$dir/new" management.token
  rmdir "$dir"
  echo "Token replaced"
)
```

Only after `Token replaced` appears, start the server again. It reads the token only at start-up. Commands
using the old token now get `unauthorized`, so give players the new file.
Changing the token does not change the world.

You can write the token by hand if you prefer. It must be 32 to 512
characters, made of letters, digits, `-` and `_`, in a file that only you
can read.

### If the server was killed

A server that is stopped with Ctrl-C, `kill` or `docker compose stop`
finishes its current tick first. One that is killed outright, or loses
power, may be interrupted in the middle of a tick. The world is not
damaged: the unfinished tick is discarded or completed as a whole. When
that happens the next start prints `Recovered an interrupted tick; world
is paused for operator resume` and comes up paused whatever it was doing
before. Look at `ops status`, then `ops resume` when you are satisfied. A
server killed between ticks starts again as it was.

## Retaining a world

A world opens only if all four of these are the same as when it was
created.

| What | In a direct install | In Docker |
| --- | --- | --- |
| The Axium code | The Python files under `$AXIUM_HOME/server/packages/`, apart from the client's. Any change to them counts, including one made by `git pull`, `git checkout` or an editor | Inside the image |
| The Python interpreter | The Python 3.12 that uv found or installed. Replacing it with another build changes it | Inside the image |
| The path of the program | `$AXIUM_HOME/server`. The world records the full path of `.venv/bin/python` inside it | Inside the image |
| The path of the data directory | `$AXIUM_HOME/world`, as given to `init` | `/data` |

So, for a world you want to keep:

- Do not update, edit or switch branches in `$AXIUM_HOME/server`. To try
  a newer Axium, clone it into a different directory and give it a
  different data directory.
- Do not move or rename `$AXIUM_HOME`, `server/` or the data directory,
  and do not delete `server/.venv`.
- With Docker, [save the built image with the volume](#back-up-and-restore-the-volume).
  The Dockerfile pins the Python and uv images by digest, but rebuilding
  with a changed checkout can still produce a different installation.

There is no command yet that carries a world created by this version to a
newer version of Axium. [Upgrade from an older world](UPGRADING.md) covers
one older format only.

### Getting back after a change

These changes are reversible. Put things back and the world opens again.
A world that failed to open comes back paused, even if it was running
before, so finish with `ops resume`.

- **The code changed.** Return the checkout to the version you recorded
  at install time: `git -C "$AXIUM_HOME/server" checkout VERSION`, where
  `VERSION` is the output of `git rev-parse HEAD` from then.
- **Files were edited.** `git -C "$AXIUM_HOME/server" status` lists them.
  `git -C "$AXIUM_HOME/server" restore .` puts every file back as it was
  and discards the edits, so copy anything you want to keep first.
- **The program was deleted or `.venv` was removed.** Clone the recorded
  version into the same path and run the same `uv sync` command. The
  `controller executable is missing` message gives the recorded path.
- **A directory moved.** Move it back.
- **The image was rebuilt.** Load the saved image, or check out the
  recorded version and build again.

### Moving a world to another machine

This is not a supported operation, and it has not been tested between
machines. It can only work when the new machine has the same operating
system and processor type, the same Python build, the same Axium version,
and both directories at the same full paths. If you try it, keep the
original, and run `validate` on the new machine before relying on the
copy. With Docker, moving the saved image and a volume
backup together is the closest equivalent, with the same caution.

## Remove Axium

Stop the server first. For the direct install shown here, run this
from any terminal. It prints the exact paths and moves both directories
to a new private folder only if you type `move`. If you used a custom
location, or any check fails, stop and inspect the installation by
hand. Never guess at a missing path.

```bash
(
  set -eu
  cd -P "$HOME/axium"
  test "$PWD" = "$HOME/axium"
  test ! -L server
  test ! -L world
  test -x server/.venv/bin/axium-server
  test -f world/world.sqlite3
  printf '%s\n' "$PWD/world" "$PWD/server"
  printf 'Type move to set these aside: '
  read -r answer
  test "$answer" = move
  saved=$(mktemp -d "$PWD/removed.XXXXXXXX")
  echo "Keep this directory: $saved"
  mv world server "$saved/"
  echo "Installation moved"
)
```

Check the saved folder before moving it to the trash. Emptying the trash
permanently deletes the world, the server and any edits inside them.
To undo the move, put both directories back at the original paths
before starting the server. Backups and player directories stay in place.

For Docker, inspect `docker compose ps -a` from your original checkout
and confirm the project and [volume](#where-the-world-is). Use
`docker compose down` there to remove the container and keep the volume.
Removing the volume permanently deletes the world. Keep the matching
image and a verified backup before retiring a volume.

## Troubleshooting

Start with `ops status`, or `curl http://127.0.0.1:8000/readyz` if the
token is part of the problem. When `state` is `failed`, `error_code` names
the kind of failure and the server terminal (or `docker compose logs
axium`) has a message with the detail. A failed world stays failed until
you fix the cause and restart the server. No command resets it.

| `error_code` | Message in the server's output | Cause | What to do |
| --- | --- | --- | --- |
| `initialization_required` | `No such file or directory: '.../world.sqlite3'` | The data directory or its database is missing | Check the path. Restore a missing world from backup. Run `init` only for a new world |
| `initialization_required` | `No such file or directory: '.../management.token'` | The token file is missing | [Restore](#restore) it from a backup, or [write a new one](#change-the-management-token) |
| `persistence_failure` | `unable to open database file` | SQLite cannot open the database | Check access to the database and its directory |
| `persistence_failure` | `unsupported SQLite schema version 2; explicit migration required` | The world was created by an older Axium with a different storage format | [Upgrade from an older world](UPGRADING.md) |
| `persistence_failure` | `implementation identity changed (axium_rules); migration or original installation required` | The named package or Python differs from the one that created the world | [Getting back after a change](#getting-back-after-a-change) |
| `invalid_initialization` | `incompatible player initialization (axium_server changed)` | The server's own code is not what created the world | The same |
| `invalid_initialization` | `management token must be a private regular file` | Other users can read `management.token`, or it has a second name | `chmod 600` the file. If it is a hard link, replace it with a plain copy |
| `invalid_initialization` | `invalid management token` | The token is too short, too long or has other characters in it | [Change the management token](#change-the-management-token) |
| `invalid_initialization` | `database must be a regular file without aliases` | `world.sqlite3` is a symbolic link or has a hard link | Restore from a plain copy |
| `software_unavailable` | `recorded controller path ... is outside ...` | A deployed controller still points to the original directory | Restore the world to the recorded location |
| `software_unavailable` | `managed artifact unavailable` | A file in `artifacts/` is gone | [Restore](#restore) from a backup |
| `software_unavailable` | `managed artifact bytes changed` | A file in `artifacts/` was edited | [Restore](#restore) from a backup |
| `software_unavailable` | `controller executable is missing: ...` | `$AXIUM_HOME/server` or its `.venv` was moved or deleted | [Getting back after a change](#getting-back-after-a-change) |
| `software_unavailable` | `durable software must use the current Python interpreter` | The server was started from a different copy of Axium than the one that created the world | [Getting back after a change](#getting-back-after-a-change) |
| `world_in_use` | `world already has a process owner` | Another server, or an `inspect` or `validate`, has this world open | Stop the other process |
| `stale_owner` | `session head advanced; reopen before continuing` | Something else wrote to the database while the server was running | Stop whatever it was, then restart the server |
| `transition_failure` | `Permission denied: '.../.owner.lock'` | Your user cannot read or write the data directory | Fix the directory's owner or permissions |
| `transition_failure` | Any other traceback | An unexpected error | Restart the server. If it repeats, keep the output and [restore](#restore) from a backup |

Other things that go wrong:

| What you see | Cause | What to do |
| --- | --- | --- |
| `error: Failed to spawn: axium-server` | `.venv/` does not contain the server | Run `uv sync --locked --all-packages --python 3.12` in `$AXIUM_HOME/server` |
| `No module named axium_server` | The same | The same |
| `error while attempting to bind on address ... address already in use`, and the server exits | Another program, perhaps another Axium server, is using the port | Stop it, or pass `--port` |
| `axium-server: WEB_CONCURRENCY must be 1; Axium supports exactly one server process` | Your environment sets `WEB_CONCURRENCY`, `UVICORN_WORKERS` or `UVICORN_RELOAD` | Unset the variable |
| The client prints `"error": "connection_failed"` | The server is not running, or `AXIUM_URL` has the wrong port | Start the server, or correct the address |
| The client prints `"error": "invalid_configuration"` | No token is configured, or the token file is missing or unreadable | Correct the path. If the data directory moved, move it back |
| The client prints `"error": "unauthorized"` | The supplied token does not match the server | Point it at this world's `management.token` |
| The client prints `"error": "management_unavailable"` | The server could not read its own token when it started | Look at `/readyz` and the table above |
| The client prints `"error": "world_unavailable"` | The world is still opening, is shutting down, or has failed | Wait a few seconds and look at `ops status` |
| `docker compose ps` shows `(unhealthy)`, about a minute after starting | The server is up but the world has failed | `docker compose logs axium`, then the table above |
| The server exits with status 143 after printing `Application shutdown complete.` | Nothing. That is how a normal stop by `kill` or `docker compose stop` is reported. Ctrl-C exits with 0 | |

[Server reference](SERVER_REFERENCE.md) has the full list of server
commands, the HTTP interface and the exact rules for scheduling and
shutdown.
