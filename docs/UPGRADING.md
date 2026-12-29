# Upgrade from an older world

This page moves a [world](CONCEPTS.md#the-world-and-its-clock) created by
one older build of Axium to the current code. It is for the
[operator](CONCEPTS.md#the-server-and-the-client), the person who runs the
server.

It applies only to worlds created by the build at commit `6505202`, which
stored worlds in an older format. A world created by the current code has
no upgrade path yet. If you update the checkout that such a world runs
from, the world will not start, so read
[Retaining a world](OPERATING.md#retaining-a-world) before you change
anything. To tell the two kinds apart, see
[Check which kind of world you have](#check-which-kind-of-world-you-have).

The upgrade is done with the server stopped. It reads the old world and
writes a new one in a different directory. The old world is not changed,
so you can go back to it.

## Names used in the commands

The commands on this page use the shell variables below. The values shown
are placeholders. Replace every one with a real absolute path before you
run anything.

```bash
# The checkout that created the old world and still runs it.
AXIUM_SOURCE_CHECKOUT=/path/to/old-axium
# The old world's data directory. The older install guide used
# .local/world inside the checkout.
AXIUM_SOURCE_WORLD=/path/to/old-axium/.local/world
# Where the new version of Axium will be cloned. Must not exist yet.
AXIUM_TARGET_CHECKOUT=/path/to/new-axium
# Where the backup of the old world goes. Must not exist yet.
AXIUM_BACKUP=/path/to/axium-upgrade/backup
# Where the exported copy of the old world goes. Must not exist yet.
AXIUM_HANDOFF=/path/to/axium-upgrade/handoff
# The upgraded world's data directory. Must not exist yet.
AXIUM_NEW_WORLD=/path/to/axium-upgrade/world
```

Save these lines, with your values, in a file such as
`~/axium-upgrade.env`. Run `source ~/axium-upgrade.env` in every terminal
you use for the upgrade. The parent directory of each new path must
already exist; `mkdir -p /path/to/axium-upgrade` creates one.

Choose `AXIUM_NEW_WORLD` and `AXIUM_TARGET_CHECKOUT` with care. The
upgraded world records both absolute paths. If either directory is moved
later, the world stops opening until it is moved back.

The backup, the exported copy and the new world all contain the
[management token](CONCEPTS.md#the-server-and-the-client), every
controller's private memory and the full state of the world. Keep them as
private as the world itself.

If the old world runs in Docker, you need `AXIUM_SOURCE_CHECKOUT`,
`AXIUM_TARGET_CHECKOUT` and `AXIUM_BACKUP` from this list. The
[Docker section](#upgrade-a-world-that-runs-in-docker) sets two more,
`AXIUM_SOURCE_IMAGE` and `AXIUM_SOURCE_VOLUME`, with commands that find
their values.

## Check which kind of world you have

Stop the server first if it is running; stopping does not change the
world. Then, from any directory, ask the world's database for its format
number:

```bash
sqlite3 -readonly "${AXIUM_SOURCE_WORLD:?}/world.sqlite3" "PRAGMA user_version"
```

If you do not have the `sqlite3` command, this does the same thing:

```bash
"$AXIUM_SOURCE_CHECKOUT/.venv/bin/python" -c 'import sqlite3, sys
from pathlib import Path
uri = Path(sys.argv[1]).resolve().as_uri() + "?mode=ro"
print(sqlite3.connect(uri, uri=True).execute("PRAGMA user_version").fetchone()[0])' \
  "${AXIUM_SOURCE_WORLD:?}/world.sqlite3"
```

| Output | Meaning |
| --- | --- |
| `2` | An older world. This page applies. |
| `0`, another number or an error | Stop and check the path and the original installation. Even a populated database can report zero. Keep the file intact. |
| `3` | A world in the current format. This page does not apply, and there is nothing to upgrade to yet. Keep running it from the checkout that created it, unchanged. |

For a world in Docker, run the check in
[step 2 of the Docker section](#2-find-the-old-image-and-volume).

The current server also tells you. On a compatible world, `inspect` and
`validate` report `schema_version`, `epoch` and a short fingerprint of
the Python build and core game code. On a schema 2 world they stop
with this message.

```text
axium-server: unsupported SQLite schema version 2; explicit migration required
```

`serve` keeps running but reports the world as `failed` with
`persistence_failure`, and prints the same message in its output.

Format `2` alone is not enough. The old installation must also still be
the build that created the world, with its game code unchanged. An
untouched checkout usually shows `6505202` for
`git -C "$AXIUM_SOURCE_CHECKOUT" log -1 --format=%h`, though a few
neighbouring commits carry identical game code and also qualify. The
export step makes the real check, by comparing the code itself, and
refuses to run from any other build.

## What the upgrade keeps

The new world starts [paused](CONCEPTS.md#the-world-and-its-clock) at the
same tick the old world stopped on. It keeps:

- the whole world: terrain, entities, hardware, matter, energy and radio
  messages still in transit;
- every deployed controller and its
  [memory](CONCEPTS.md#controllers), byte for byte;
- every published controller version, including ones no longer deployed;
- the record of past deployments, so a deploy command retried with an
  operation ID used before the upgrade still returns its original result;
- the player's backlog notes;
- the tick interval and the management token.

Nothing is reset. A published name and version still refers to the same
source, and cannot be reused for different source.

Two things change. Controllers now run from files inside the new data
directory, using the new checkout's Python. And the new world keeps a
private copy of the old one under `history/schema2/` in its data
directory. The server checks that copy every time it starts, so do not
delete it.

The upgrade does not convert anything else. The new code must have the
same game rules and controller request format as the old build, and must
run on exactly the same Python build. `upgrade` checks all of this and
refuses if it does not hold.
[Persistence internals](PERSISTENCE.md#migration-boundary-and-continuity)
explains what is checked and why.

## Upgrade a world that runs from a checkout

Follow these steps if the old server runs directly on your machine. If it
runs under Docker Compose, skip to
[Upgrade a world that runs in Docker](#upgrade-a-world-that-runs-in-docker).

Do not move, update or edit the old checkout or the old world at any
point. The export needs both exactly where they were.

### 1. Install the new version

You need Git and uv, as for [installing a server](SERVER.md). Clone the
new version into its own directory and install it with the same Python
interpreter the old installation uses:

```bash
git clone https://github.com/vhata/axium.git "$AXIUM_TARGET_CHECKOUT"
cd "$AXIUM_TARGET_CHECKOUT"
uv sync --locked --all-packages \
  --python "$AXIUM_SOURCE_CHECKOUT/.venv/bin/python"
```

`uv sync` creates `.venv` in the new checkout and installs Axium into it.
It finishes by listing the installed packages. The `--python` option
matters: the upgrade refuses to run unless both installations use the
same Python build, and without the option uv may pick a newer 3.12
release than the old installation has.

Use the `main` branch as cloned. If step 5 refuses with `upgrade target
gameplay, protocol and runtime sources mismatch`, the new checkout
has different game rules, controller protocol or process handling than
the upgrade supports. In that case run
`git checkout 60dc2dd` in the new checkout, the commit this procedure was
last run against, and repeat the `uv sync` command.

### 2. Pause and stop the old server

If the old server is already stopped, go to step 3.

The old server occupies its own terminal. In the terminal you used for
step 1, pause the old world so that no tick is in progress when it
stops:

```bash
cd "$AXIUM_SOURCE_CHECKOUT"
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_SOURCE_WORLD/management.token"
NO_PROXY="*" no_proxy="*" .venv/bin/axium ops pause
```

The old client uses system proxies. The two proxy overrides keep the
management token on this machine. Use the same overrides inside the old
container for a Docker upgrade. Change the port in `AXIUM_URL` if needed. The
command prints the server's status. Note the tick:

```json
{"committed_tick": 9, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

Then go to the terminal where the old server is running and press
Ctrl-C. Wait for it to print `Finished server process` and return to the
shell prompt. Pausing alone is not enough: while the server process is
alive it holds the world, and the export will refuse to run.

### 3. Back up the old world

This copies the whole stopped data directory. Run it from any directory:

```bash
if [ -L "$AXIUM_SOURCE_WORLD" ] || [ ! -f "$AXIUM_SOURCE_WORLD/world.sqlite3" ]; then
  echo "stop and choose the original world directory"
elif [ -e "$AXIUM_BACKUP" ] || [ -L "$AXIUM_BACKUP" ]; then
  echo "backup path already exists; choose another"
else
  cp -a "$AXIUM_SOURCE_WORLD" "$AXIUM_BACKUP" && echo "backup complete"
fi
```

It prints `backup complete`. The backup is only useful together with the
old checkout and its `.venv`, so keep those too. A copy of
`world.sqlite3` alone is not a backup.

To restore the backup later, stop every server, move the damaged
directory out of the way and copy the backup to the original path:
`cp -a "$AXIUM_BACKUP" "$AXIUM_SOURCE_WORLD"`. The old world only runs at
its original path.

### 4. Export the old world

The export script lives in the new checkout but must be run by the old
installation's Python, because only the old code can read and verify the
old format. Run it from any directory:

```bash
"$AXIUM_SOURCE_CHECKOUT/.venv/bin/python" -I \
  "$AXIUM_TARGET_CHECKOUT/scripts/export_world.py" \
  --data-dir "$AXIUM_SOURCE_WORLD" --output "$AXIUM_HANDOFF"
```

It verifies the old world's whole history without running any controller,
then writes a private copy of it, called the handoff here, to
`$AXIUM_HANDOFF`. It does not change the old world. On success it prints
one line:

```json
{"format": "axium-upgrade-v1", "revision": 10, "tick": 9}
```

`tick` is the tick you noted in step 2. `revision` counts every saved
change to the world, ticks and deployments alike. Note both numbers for
the next step.

Leave the old server stopped from here on. Anything the old world does
after the export is not in the handoff.

### 5. Create and check the new world

These two commands use the new installation. `upgrade` creates
`$AXIUM_NEW_WORLD` from the handoff. `validate` then opens the new world
the way the server will and checks all of it again.

```bash
cd "$AXIUM_TARGET_CHECKOUT"
uv run --no-sync axium-server upgrade \
  --bundle "$AXIUM_HANDOFF" --data-dir "$AXIUM_NEW_WORLD"
uv run --no-sync axium-server validate --data-dir "$AXIUM_NEW_WORLD"
```

Both commands print the same summary. This example shortens the hashes.

```json
{"committed_tick": 9, "developer_diagnostics": true, "epoch": 1, "implementation_fingerprint": "9da7daa95324", "paused": true, "provenance": {"migration": "schema2-to-epoch1", "source": {"revision": 10, "tick": 9}, "version": 1}, "revision": 11, "schema_version": 3, "session_hash": "cd070684...", "snapshot_hash": "437c89b3..."}
```

Check three fields:

- `committed_tick` equals the `tick` the export printed.
- `revision` is the export's `revision` plus one.
- `paused` is `true`.

To see all source metadata, including the hash of each source file,
add `--full-provenance` to either command. On an existing destination,
use `validate`. Keep this information private.

### 6. Start the new world

Still in `$AXIUM_TARGET_CHECKOUT`, start the server on the new world:

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_NEW_WORLD"
```

It prints `Uvicorn running on http://127.0.0.1:8000` and keeps running.
Add `--port` with another number if 8000 is taken.

In another terminal, load the variables, point the client at the new
world and look before you resume:

```bash
source ~/axium-upgrade.env
cd "$AXIUM_TARGET_CHECKOUT"
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_NEW_WORLD/management.token"
.venv/bin/axium ops status
.venv/bin/axium deployments list
.venv/bin/axium backlog list
```

`ops status` shows the world paused at the tick you noted:

```json
{"committed_tick": 9, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

`deployments list` and `backlog list` show the same records the old world
had. When you are satisfied, start the clock:

```bash
.venv/bin/axium ops resume
```

The status now shows `"state": "running"`, and the first new tick happens
one interval later. The world does not try to catch up on the time it was
stopped.

The token is the same one the old world used, so a player's client needs
only the new `AXIUM_TOKEN_FILE` path, or no change at all if it reads the
token from its own copy. To replace the token, follow
[Change the management token](OPERATING.md#change-the-management-token).

## Upgrade a world that runs in Docker

Follow these steps if the old world was started with `docker compose`
from the old checkout. They use the old image to export and a new image
to upgrade, and leave the old volume as it was. You do not need Python or
uv on the host.

The commands create these Docker objects. Check that the names are free,
or change them everywhere they appear:

| Name | What it is |
| --- | --- |
| `axium-upgraded:local` | The new image. |
| `axium-upgrade-handoff` | A volume that holds the exported copy of the old world. |
| `axium-upgraded-world` | The volume that holds the new world. |
| `axium-upgraded` | The container that serves the new world. |

### 1. Pause and stop the old server

Run these from the old checkout. If the service is already stopped, run
only the last command.

```bash
cd "$AXIUM_SOURCE_CHECKOUT"
docker compose exec -e NO_PROXY="*" -e no_proxy="*" \
  -e AXIUM_URL=http://127.0.0.1:8000 -e AXIUM_TOKEN_FILE=/data/management.token \
  axium axium ops pause
docker compose stop
docker compose ps -a
```

`ops pause` prints the server's status with `"state": "paused"`; note its
`committed_tick`. After `docker compose stop`, the last command lists the
`axium` container as `Exited (143)`, which is how a clean shutdown
appears for this image. Do not run `docker compose down`: the next step
finds the image through the stopped container.

### 2. Find the old image and volume

Still in the old checkout:

```bash
docker compose images
AXIUM_SOURCE_IMAGE=$(docker inspect --format '{{.Image}}' \
  "$(docker compose ps -aq axium)")
echo "$AXIUM_SOURCE_IMAGE"
docker volume ls --filter name=_civilization
```

`docker compose images` shows which image the old container was created
from, with a shortened ID. The next two commands store and print that
image's full ID, which is `sha256:` followed by 64 hexadecimal
characters. The upgrade uses the ID, not the `axium:local` tag, because a
later build can move a tag to another image.

The last command lists volumes whose names contain `_civilization`.
Compose named the old world's volume `<project>_civilization`, where the
project is the name of the old checkout's directory unless you set
another. Set the variable to that name:

```bash
AXIUM_SOURCE_VOLUME=old-axium_civilization
```

Add both variables to `~/axium-upgrade.env`, with the image ID written
out, so that other terminals have them.

Now check the world's format. This reads the database through a
read-only mount:

```bash
docker run --rm --network none \
  --mount "type=volume,src=$AXIUM_SOURCE_VOLUME,dst=/data,readonly" \
  --entrypoint python "$AXIUM_SOURCE_IMAGE" -c 'import sqlite3
print(sqlite3.connect("file:/data/world.sqlite3?mode=ro", uri=True)
      .execute("PRAGMA user_version").fetchone()[0])'
```

Continue only if it prints `2`. For any other result, stop and see
[Check which kind of world you have](#check-which-kind-of-world-you-have).

### 3. Build the new image

Clone the new version and build an image from it under a new tag:

```bash
git clone https://github.com/vhata/axium.git "$AXIUM_TARGET_CHECKOUT"
cd "$AXIUM_TARGET_CHECKOUT"
docker build --tag axium-upgraded:local .
```

The build ends with a line naming `axium-upgraded:local`. Use that tag
for the commands below. A normal `docker compose build` in the new
checkout names the image after the project instead.

Both images must contain exactly the same Python build. The new
Dockerfile pins the base by digest. The old image may have been built
when that Python tag pointed to different bytes. If so, step 6 refuses
with a message naming the Python runtime or executable. Keep the old
image and volume together.

If step 6 instead refuses with `upgrade target gameplay, protocol and
runtime sources mismatch`, run `git checkout 60dc2dd` in the new
checkout, the commit this procedure was last run against, and build
again.

### 4. Back up the old image and volume

This writes two archive files into a new private directory on the host.
Run it from any directory:

```bash
mkdir -m 700 "$AXIUM_BACKUP" && (
  set -e
  umask 077
  docker image save "$AXIUM_SOURCE_IMAGE" > "$AXIUM_BACKUP/source-image.tar"
  docker run --rm --network none \
    --mount "type=volume,src=$AXIUM_SOURCE_VOLUME,dst=/data,readonly" \
    --entrypoint tar "$AXIUM_SOURCE_IMAGE" -C /data -cf - . \
    > "$AXIUM_BACKUP/source-volume.tar"
  ls -l "$AXIUM_BACKUP")
```

`mkdir` fails if the directory already exists, and nothing else runs.
The other commands stop at the first one that fails. On success the
listing shows `source-image.tar` and `source-volume.tar`,
both larger than zero bytes. Keep the two files together; the volume is
only usable with that image.

To restore later, load the image with
`docker image load < "$AXIUM_BACKUP/source-image.tar"`, then unpack the
volume archive into a new, empty volume:

```bash
(
  set -eu
  docker image inspect "$AXIUM_SOURCE_IMAGE" > /dev/null
  volume=$(docker volume create)
  echo "Restoring to $volume"
  docker run --rm -i --network none \
    --mount "type=volume,src=$volume,dst=/data" \
    --entrypoint tar "$AXIUM_SOURCE_IMAGE" -C /data -xf - \
    < "$AXIUM_BACKUP/source-volume.tar"
  echo "Restored to $volume"
)
```

Use the new volume only after `Restored to` appears. Mount it at `/data`,
as the original was. Keep the original and verify the restored world
with its original image and the saved tick before switching to it.

### 5. Export the old world

Create the two new volumes, then give the handoff volume the right owner:

```bash
docker volume create axium-upgrade-handoff
docker volume create axium-upgraded-world
docker run --rm --network none \
  --mount type=volume,src=axium-upgrade-handoff,dst=/data \
  --entrypoint /app/.venv/bin/python "$AXIUM_SOURCE_IMAGE" \
  -I -c 'import os; assert os.access("/data", os.W_OK)'
```

The last command prints nothing. It is there because a new Docker volume
belongs to root, and the Axium image runs as an unprivileged user that
could not write to it. The first time an empty volume is mounted at
`/data`, Docker copies the ownership of the image's `/data` directory
onto it, which makes it writable. The Python line only confirms that.

Now run the export. The script is sent to the old image's Python on
standard input, so the new checkout does not have to be shared with
Docker:

```bash
docker run --rm -i --network none \
  --mount "type=volume,src=$AXIUM_SOURCE_VOLUME,dst=/data" \
  --mount type=volume,src=axium-upgrade-handoff,dst=/transfer \
  --entrypoint /app/.venv/bin/python "$AXIUM_SOURCE_IMAGE" \
  -I - --data-dir /data --output /transfer/bundle \
  < "$AXIUM_TARGET_CHECKOUT/scripts/export_world.py"
```

The old volume is mounted at `/data`, where it has always been. The
export verifies the old world's history without running any controller
and does not change it. It prints one line:

```json
{"format": "axium-upgrade-v1", "revision": 6, "tick": 6}
```

`tick` is the tick you noted in step 1. `revision` counts every saved
change to the world. Note both.

### 6. Create and check the new world

`upgrade` builds the new world from the handoff, which it mounts
read-only. `validate` opens the new world the way the server will and
checks all of it again.

```bash
docker run --rm --network none \
  --mount type=volume,src=axium-upgrade-handoff,dst=/handoff,readonly \
  --mount type=volume,src=axium-upgraded-world,dst=/data \
  axium-upgraded:local upgrade --bundle /handoff/bundle --data-dir /data/world

docker run --rm --network none \
  --mount type=volume,src=axium-upgraded-world,dst=/data \
  axium-upgraded:local validate --data-dir /data/world
```

The new world is the `world` directory inside the volume, because
`upgrade` only writes to a directory that does not exist yet. Both
commands print the line shown in
[step 5 of the checkout procedure](#5-create-and-check-the-new-world).
Check the same three fields: `committed_tick` equals the exported `tick`,
`revision` is the exported `revision` plus one, and `paused` is `true`.

### 7. Start the new world

This starts a container named `axium-upgraded` that serves the new world
on port 8000 of the host's loopback address:

```bash
docker run -d --name axium-upgraded --init --stop-timeout 45 \
  -p 127.0.0.1:8000:8000 \
  --mount type=volume,src=axium-upgraded-world,dst=/data \
  axium-upgraded:local \
  serve --data-dir /data/world --host 0.0.0.0 --port 8000
```

It prints the new container's ID. Look at the world, then resume it:

```bash
docker exec -e AXIUM_TOKEN_FILE=/data/world/management.token \
  axium-upgraded axium ops status
docker exec -e AXIUM_TOKEN_FILE=/data/world/management.token \
  axium-upgraded axium ops resume
```

`ops status` shows `"state": "paused"` and the `committed_tick` you
noted. After `ops resume` the state is `running`, and the first new tick
happens one interval later.

From now on, manage the server with `docker stop axium-upgraded`,
`docker start axium-upgraded` and `docker logs --tail 100 axium-upgraded`.
Always serve the new world with `--data-dir /data/world` from this
volume.

The token is the same one the old world used, so a client on the host
that already has a copy keeps working. To make a fresh copy, run this
from the directory where you keep it:

```bash
(
  set -eu
  umask 077
  dir=$(mktemp -d "$PWD/axium-token.XXXXXXXX")
  docker exec axium-upgraded cat /data/world/management.token > "$dir/management.token"
  test -s "$dir/management.token"
  echo "$dir/management.token"
)
```

Use only the path printed on success. Each run creates a private
directory and leaves earlier copies alone.

Leave the old Compose project stopped. Its `docker compose start` and
`docker compose up` commands still start the old world, not this one.

### Use Compose for the new world instead

If you prefer Compose to a single named container, skip the `docker run
-d` command in step 7, or run `docker stop axium-upgraded` and
`docker rm axium-upgraded` if you already used it. Both cannot run at
once: they would compete for the same world and port.

Make a new, empty directory outside both checkouts and save this file in
it as `compose.yaml`:

```yaml
services:
  axium:
    image: axium-upgraded:local
    command: ["serve", "--data-dir", "/data/world", "--host", "0.0.0.0", "--port", "8000"]
    init: true
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - world:/data
    stop_grace_period: 45s
    restart: "no"

volumes:
  world:
    external: true
    name: axium-upgraded-world
```

`external: true` makes Compose use the volume you already filled and
never create or delete it. From that directory:

```bash
docker compose up -d
docker compose ps
docker compose exec -e AXIUM_TOKEN_FILE=/data/world/management.token \
  axium axium ops status
```

`docker compose ps` shows the `axium` service running, and `ops status`
shows the paused world. Use `docker compose stop` and
`docker compose start` in this directory from then on.

## If a step fails

Nothing on this page changes the old world, so a failed step can be
repeated. `export` and `upgrade` refuse to write into a path that exists,
so repeat them with a new `AXIUM_HANDOFF` or `AXIUM_NEW_WORLD`. In the
Docker procedure, remove and recreate the volume the failed step wrote
to before repeating it.

| Message | What it means and what to do |
| --- | --- |
| `world already has a process owner` | A server still has that world open. Stop it and wait for the process or container to exit. Do not delete `.owner.lock`. |
| `axium-export: unsupported source implementation; use the preserved 6505202 runtime` | The export was not run by the build that created the world. Use the old installation's Python, and check that the old checkout has not been updated. |
| `output path already exists` followed by a path | The output path exists, perhaps from an earlier attempt. Keep it for inspection and choose a new path. |
| `axium-export:` followed by another message | The old world failed its own verification, for example because a published controller file is missing or changed. Restore the missing piece or the backup, then export again. |
| `upgrade Python runtime (interpreter upgrades unsupported) mismatch` or `upgrade exact Python executable mismatch` | The new installation's Python differs from the old one's. Reinstall the new checkout with the `--python` option in step 1. |
| `upgrade target gameplay, protocol and runtime sources mismatch` | The new checkout has unsupported game rules, controller protocol or process handling. Use the commit named in step 1. |
| `incomplete migration destination; activation is forbidden` | An earlier `upgrade` stopped part-way and left `.upgrade-incomplete` in the new directory. Do not delete that file. Run `upgrade` again into a new directory. |
| Another `axium-server:` message from `upgrade` | The handoff does not pass its checks, usually because a file in it is missing or changed. Export again to a new path. |

If `upgrade` was interrupted and you cannot tell whether it finished, run
`validate` on the new directory. If it prints the status line, the
upgrade finished and the world is ready.

Once the new world is running, problems are handled as for any other
world. See [Look after a world](OPERATING.md#troubleshooting).

## Going back to the old world

The old world is still where it was. To return to it, stop the new
server, then start the old one exactly as you used to: the same checkout
or image, the same data directory or volume, the same token.

Anything that happened in the new world after the upgrade exists only
there. The two worlds cannot be merged, and there is no way to move a
new-format world back to the old format. Run one or the other, never
both as the same civilization.

## After the upgrade

- Keep the old checkout or image, the old world and the backup for as
  long as you might want to go back.
- The handoff is no longer needed once `validate` has passed, because the
  new world holds its own copy. It contains the token, so delete it or
  store it privately.
- The new world is in the current format, and is now tied to the new
  checkout or image exactly as it is. Do not update either in place. See
  [Retaining a world](OPERATING.md#retaining-a-world).

Next: [Look after a world](OPERATING.md) covers day-to-day operation,
and [Player commands and API](PLAYER.md) covers what players can do with
the upgraded world.
