# Look after a world

This page is for the person who runs an Axium server, once the world is
up. It covers where the world's files are, logs, backup and restore, what
must stay the same for a world to keep opening, removing Axium, and what
to do when the world will not start.
[Install and run a world](SERVER.md) gets you to a running world first.

The server can be installed in two ways, and many tasks here differ
between them. Where they do, the section has a part headed **Direct
install** and a part headed **Docker**, in that order. Read the one that
matches your installation. Sections without those parts apply to both.

Every command assumes the layout from the install page:

```bash
export AXIUM_HOME="$HOME/axium"
cd "$AXIUM_HOME/server"
```

With a direct install, `axium` commands also need
`export AXIUM_TOKEN_FILE="$AXIUM_HOME/world/management.token"`. With
Docker, if you set `COMPOSE_PROJECT_NAME` when you installed, set it
again in every new terminal.

## Record what you installed

The install page asks you to do this. If you did not, do it now, before
anything changes. A world only opens with the version of Axium that
created it, and this is how you find that version again:

```bash
git rev-parse HEAD
```

It prints a 40-character version identifier. Keep it somewhere outside
`$AXIUM_HOME`. [Retaining a world](#retaining-a-world) explains what it
protects you from.

## Where the world's files are

A world is one directory, the **data directory**. Creating a world puts
these files in it:

| File | What it holds |
| --- | --- |
| `world.sqlite3` | The whole world and its history, the server's settings, the list of published controllers and the players' notes. It is an SQLite database |
| `management.token` | The management token. Readable only by you |
| `artifacts/` | The controller programs the world runs. It starts with the two example controllers, `gather.py` and `manufacture.py`, and gains one read-only file each time a player publishes a controller |
| `initialization.json` | A record of how the world was created: the scenario, the seed and the two starting controllers. Nothing reads it after creation; it is there for you |
| `.owner.lock` | An empty file the server locks while it runs, so that two servers cannot open the same world. Leave it where it is |

While the server is writing you may also see `world.sqlite3-journal` for a
moment. The server writes no log files and no process ID file.

**Direct install.** The data directory is `$AXIUM_HOME/world`. The
program is separate, in `$AXIUM_HOME/server`: a copy of the Axium code
and, in `.venv/`, the Python packages it needs. Keep the data directory
outside `server/`, as the install page does, so that cleaning up or
replacing the code can never touch the world.

**Docker.** Inside the container the data directory is always `/data`.
On your machine it is in one of two places, depending on what you chose
when you installed:

- A directory you can see: `$AXIUM_HOME/world`, holding the files above.
- The Docker volume, which is storage that Docker manages and that
  outlives the container. Compose names it after the project, so with the
  default name it is `server_civilization`. Confirm the name with
  `docker volume ls --filter name=civilization`. To list the files, run
  `docker compose exec axium ls -la /data` while the server is up.

Stopping, restarting or removing the container leaves the world
untouched. Only removing the volume, or deleting the directory, deletes
the world.

## Logs

The server writes no log file. It prints time-stamped messages to
standard error, alongside the web server's own lines.

**Direct install.** The output goes to the terminal the server was
started in and nowhere else. To keep it, redirect it yourself:

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_HOME/world" 2>&1 | tee -a "$AXIUM_HOME/server.log"
```

**Docker.** Docker keeps the output. `docker compose logs axium` prints
it, and `docker compose logs --tail 20 axium` prints the last 20 lines.

In either case, look for `Opening world`, then `World ready` with the
clock state and committed tick. Pausing, resuming and stopping also
produce a line. On failure look for `error_code` and the last line of the
traceback. Keep logs private because they can include local paths and
error details. Individual ticks, HTTP requests and controller output are
not logged.

## Is it healthy

Two addresses answer without a token, for use by monitoring tools:

```bash
curl http://127.0.0.1:8000/livez
curl http://127.0.0.1:8000/readyz
```

`/livez` returns `{"live":true}` whenever the server process can answer,
even if the world has failed. `/readyz` returns the same status as `ops
status`, with HTTP 200 when the world is open and HTTP 503 when it is not.
`/readyz` is the one to watch.

Both installations answer on these addresses. With Docker,
`docker compose ps` also shows the result of a `/readyz` check that the
container runs every ten seconds: the `STATUS` column reads `(healthy)`
when the world is open. It takes up to a minute to change to
`(unhealthy)` after a world fails.

## Back up

A backup is only useful with the version of Axium that made the world,
and it contains the management token. Both procedures below save the
version with the files.

**Direct install.** Pause the world, note the committed tick and stop the
server with Ctrl-C. From `$AXIUM_HOME/server`, make a fresh private
backup:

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

**Docker.** With the service **running**, run this block from
`$AXIUM_HOME/server`. It pauses the world, prints the status, then stops
the service for you. Note the `committed_tick` it prints. The backup
contains the exact image of the stopped container and a private archive
of its data, including the management token. Keep the container until
the backup finishes.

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

The block works the same whether the world is in the Docker volume or in
a directory you can see.

## Restore

**Direct install.** Stop the server. From `$AXIUM_HOME/server`, set
`backup` to the saved directory. Check `cat "$backup/version"` against `git rev-parse HEAD`.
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

**Docker.** This restores into a fresh Docker volume and starts the copy
as a separate container, leaving the original in place. Set `backup` to
the directory the backup printed. Use only your own trusted archives.
Docker generates a new volume name on each run. Save that name and the
image ID the block prints. The copy goes into a Docker volume even if
the original world was in a directory you can see.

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

## Check a world without starting it

Two commands examine a stopped world. Both refuse to run while a server
has the world open.

**Direct install.**

```bash
uv run --no-sync axium-server validate --data-dir "$AXIUM_HOME/world"
```

**Docker.** `docker compose stop`, then:

```bash
docker compose run --rm axium validate --data-dir /data
```

Either prints one line:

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

`inspect` is a quicker, shallower version that prints the tick and the
fingerprints without checking the controller files. Put it in place of
`validate` in either command above.

## Disk space and start-up time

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

## Change the management token

Do this if the token may have leaked. The server reads the token only
when it starts, so stop the server first and start it again only after
`Token replaced` appears. Commands using the old token then get
`unauthorized`, so give players the new file. Changing the token does not
change the world.

**Direct install.** Stop the server, then:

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

**Docker.** From `$AXIUM_HOME/server`:

```bash
docker compose stop
docker compose run --rm --entrypoint sh axium -c '
  set -eu
  umask 077
  cd /data
  test -f world.sqlite3
  python -c "import secrets; print(secrets.token_urlsafe(32))" > management.token.new
  test -s management.token.new
  mv -f management.token.new management.token
  echo "Token replaced"
'
```

When it has printed `Token replaced`, start the server again:

```bash
docker compose start
```

A player using a copy of the token needs a new copy:
[Get the token file](SERVER.md#get-the-token-file-docker-only).

You can write the token by hand if you prefer. It must be 32 to 512
characters, made of letters, digits, `-` and `_`, in a file that only the
server's user can read.

## If the server was killed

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

- Direct install: do not update, edit or switch branches in
  `$AXIUM_HOME/server`. To try a newer Axium, clone it into a different
  directory and give it a different data directory.
- Direct install: do not move or rename `$AXIUM_HOME`, `server/` or the
  data directory, and do not delete `server/.venv`.
- Docker: [save the built image with the world](#back-up).
  The Dockerfile pins the Python and uv images by digest, but rebuilding
  with a changed checkout can still produce a different installation.

There is no command yet that carries a world created by this version to a
newer version of Axium. [Upgrade from an older world](UPGRADING.md) covers
one older format only.

### Getting back after a change

These changes are reversible. Put things back and the world opens again.
A world that failed to open comes back paused, even if it was running
before, so finish with `ops resume`.

- **The code changed (direct install).** Return the checkout to the
  [version you recorded](#record-what-you-installed):
  `git -C "$AXIUM_HOME/server" checkout VERSION`, where `VERSION` is the
  identifier you kept.
- **Files were edited (direct install).**
  `git -C "$AXIUM_HOME/server" status` lists them.
  `git -C "$AXIUM_HOME/server" restore .` puts every file back as it was
  and discards the edits, so copy anything you want to keep first.
- **The program was deleted or `.venv` was removed (direct install).**
  Clone the recorded version into the same path and run the same
  `uv sync` command. The
  `controller executable is missing` message gives the recorded path.
- **A directory moved.** Move it back.
- **The image was rebuilt (Docker).** Load the saved image, or check out the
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

Stop the server first.

**Direct install.** Run this from any terminal. It prints the exact paths
and moves both directories to a new private folder only if you type
`move`. If you used a custom location, or any check fails, stop and
inspect the installation by hand. Never guess at a missing path.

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

**Docker.** Inspect `docker compose ps -a` from `$AXIUM_HOME/server` and
confirm the project and [where the world is](#where-the-worlds-files-are).
`docker compose down` removes the container and keeps the world.
`docker compose down --volumes` also removes the Docker volume, which
permanently deletes a world kept there. A world in a directory is
deleted only when you delete the directory. Keep the matching image and a verified backup before you do
either.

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

## Where to go next

- [Server reference](SERVER_REFERENCE.md): every server command and
  option, the HTTP interface, and the exact rules for scheduling and
  shutdown.
- [Upgrade from an older world](UPGRADING.md): for a world created by one
  older build of Axium.
