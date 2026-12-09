# Upgrade a persistent civilization

Use an explicit offline upgrade to move a supported civilization to a new
Axium implementation. The source remains recoverable with its original
installation. The destination starts **paused at the same logical tick**,
with its software, memories, ownership, receipts and engineering backlog.

This guide is for the trusted operator. Upgrade bundles contain authoritative
state, private controller memories and the management credential. Store them
with the same private permissions and backup protection as the world itself;
never publish them or give them to a player as historical observations.

## Supported combination

The implemented migration is `schema2-to-epoch1`, using handoff format
`axium-upgrade-v1`:

| Source | Target | Required continuity |
| --- | --- | --- |
| The schema-2 server implementation in merged commit `6505202`, durable JSON format 1, `combat-v1`, protocol 5 | This implementation's schema-3 server | Identical engine, rules, protocol and controller-runtime source; identical Python implementation, full `sys.version` and interpreter executable bytes |

Eligibility uses source-file fingerprints, not a caller-supplied version label
or Git branch name. Documentation-only commits with identical package source
have the same supported identity. The source bridge and target both reject
unrecognized implementations. See the [compatibility matrix](PERSISTENCE.md#upgrade-compatibility-policy)
for other kinds of change.

Only managed standalone Python artifacts are supported: the original
interpreter, `-I -S`, and one managed `.py` file, without additional arguments.
Every published version and historical deployment must have a consistent
catalog binding. The migration preserves exact source bytes and private memory;
it performs no protocol, language, dependency-package or memory conversion.
No schema-1 import, general schema-3-to-future migration, downgrade or arbitrary
migration script is provided.

Keep the source and target installations separate. Use the same preserved
Python runtime and standard-library/dependency environment for both. The
checks do not prove a hermetic environment: full Python identity and executable
hashes cannot detect every change to standard-library files or dependencies.
A different Python build or container base is unsupported even if both report
Python 3.12. Rebuilding an old image tag does not preserve its original image.

## Before stopping

Locate these values and choose new paths for the handoff and destination:

- The source world's current absolute data directory and the Python executable
  in its original Axium installation.
- The target checkout containing `scripts/export_world.py`, and the Python
  executable in its separately installed target environment.
- An existing private parent directory with room for the handoff, destination
  and retained source backup. Handoff and destination directories must not
  exist, even as empty directories or dangling symlinks.

For example, set the following shell variables to your actual locations:

```bash
AXIUM_SOURCE_PYTHON=/srv/axium-original/.venv/bin/python
AXIUM_SOURCE_WORLD=/srv/civilization
AXIUM_TARGET_CHECKOUT=/srv/axium-target
AXIUM_TARGET_PYTHON=/srv/axium-target/.venv/bin/python
AXIUM_HANDOFF=/srv/upgrades/civilization-handoff
AXIUM_DESTINATION=/srv/upgrades/civilization-upgraded
```

Install the target checkout's environment with the exact source interpreter;
`setup.sh` passes the Python selection through to uv:

```bash
(cd "$AXIUM_TARGET_CHECKOUT" && \
  bash scripts/setup.sh --python "$AXIUM_SOURCE_PYTHON")
```

See [development setup](DEVELOPMENT.md#setup-and-checks) for prerequisites.
Run this only in the separate target checkout, never over the preserved source
installation. Absolute interpreter and artifact paths are part of original
deployment identities; preserve the source at those paths while using it for
verification or recovery. Container users instead retain the compatible images
as described below.

## Stop, back up and export with the source

1. Pause the source through its operational API, then stop its server and wait
   for the process/container to exit. A pause alone does not release ownership.
2. Back up the **entire stopped data directory or volume**, including SQLite,
   managed artifacts, initialization metadata, settings, backlog and credential.
   Use a new backup location. Preserve the original application source or exact
   image, interpreter, standard library and dependency environment as well.
   A copied database alone is insufficient. A backup restored elsewhere still
   needs the original artifact paths when run under the source implementation.

For a local filesystem backup, choose an absent path whose parent exists:

```bash
AXIUM_SOURCE_BACKUP=/srv/backups/civilization-before-upgrade
test ! -e "$AXIUM_SOURCE_BACKUP" && test ! -L "$AXIUM_SOURCE_BACKUP" && \
  cp -a "$AXIUM_SOURCE_WORLD" "$AXIUM_SOURCE_BACKUP"
```

3. Run the bridge using the **source Python**, without installing the target
   packages into the source environment:

```bash
"$AXIUM_SOURCE_PYTHON" -I "$AXIUM_TARGET_CHECKOUT/scripts/export_world.py" \
  --data-dir "$AXIUM_SOURCE_WORLD" --output "$AXIUM_HANDOFF"
```

The bridge acquires the same exclusive directory lease as the server, verifies
source recovery under the original implementation without running controllers,
then holds a SQLite writer reservation while exporting. It checks the full
managed catalog, historical pins and receipts, ownership provenance, backlog,
credential and settings. SQLite must use the supported DELETE journal mode.
A competing owner, unsupported source, missing artifact or inconsistent record
fails explicitly. Do not remove lock files to bypass a refusal.

Success prints only the handoff format, source tick and source revision.
`handoff.json` is written last, after the copied files are synced. The bundle
contains `world.sqlite3`, artifacts, initialization metadata and credential,
plus the versioned complete-session handoff and file hashes. Keep the source
stopped after export; further source progress would create a separate timeline
that is absent from this handoff.

## Convert, validate and resume with the target

```bash
"$AXIUM_TARGET_PYTHON" -I -m axium_server upgrade \
  --bundle "$AXIUM_HANDOFF" --data-dir "$AXIUM_DESTINATION"

"$AXIUM_TARGET_PYTHON" -I -m axium_server validate \
  --data-dir "$AXIUM_DESTINATION"
```

`upgrade` refuses an existing destination, validates the handoff and retained
source records, creates the destination, validates it completely, and removes
its incomplete marker only after syncing. `validate` independently opens the
complete destination under the target implementation without controller
execution. Its output is privileged diagnostic evidence; it includes migration
provenance, the committed tick/revision and state hashes.

Before serving, confirm `paused` is `true`, the tick equals the exported tick,
and revision equals the source revision plus one. The snapshot hash is
unchanged. The session hash normally changes because active software commands
now name destination artifact paths and the target interpreter path. Exact
memories, gameplay state and previous outcomes remain unchanged. See
[epoch continuity](PERSISTENCE.md#migration-boundary-and-continuity) for the
validation contract.

```bash
"$AXIUM_TARGET_PYTHON" -I -m axium_server serve \
  --data-dir "$AXIUM_DESTINATION"
```

In another terminal, activate the installed client environment and point it at
this server and its retained credential. Repeat your actual paths here; shell
variables from the first terminal are not automatically available:

```bash
source /srv/axium-target/.venv/bin/activate
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE=/srv/upgrades/civilization-upgraded/management.token
axium ops status
axium observe
axium targets
axium deployments list
axium backlog list
axium ops resume
```

The destination retains the source interval and credential. Resume schedules
ordinary execution one interval later, with no downtime catch-up. Upgrade
copies the credential deliberately; rotate it afterward only as an explicit
operator action using the [credential procedure](PLAYER.md#changing-the-management-token),
and update clients. Rotating the active token does not erase the private
historical copy in the retained handoff.

## Containers and retained images

Stop the existing Compose service with `docker compose stop`; wait for it to
exit. Preserve its exact source image ID and back up its complete source volume
while stopped. Keep the original volume mounted at its original path when
exporting; the example below assumes the source world is `/data`.

Set `AXIUM_SOURCE_IMAGE` to the retained source image ID, `AXIUM_TARGET_IMAGE`
to the separately built supported target image ID, and
`AXIUM_SOURCE_VOLUME` to the existing civilization volume. Set
`AXIUM_TARGET_CHECKOUT` to the absolute target checkout on the host. Use new
volume names below; these commands do not replace the source volume. A local
private backup can retain both the exact image and stopped volume:

```bash
# Choose a new directory; mkdir refuses an existing one.
AXIUM_BACKUP_DIR=/private/backups/axium-before-upgrade
mkdir -m 700 "$AXIUM_BACKUP_DIR" && (
 umask 077; set -e -o noclobber
 docker image save "$AXIUM_SOURCE_IMAGE" > "$AXIUM_BACKUP_DIR/source-image.tar"
 docker run --rm --network none \
   --mount "type=volume,src=$AXIUM_SOURCE_VOLUME,dst=/data,readonly" \
   --entrypoint tar "$AXIUM_SOURCE_IMAGE" -C /data -cf - . \
   > "$AXIUM_BACKUP_DIR/source-volume.tar")
```

Check both commands succeeded and retain the backup with the source image ID
and original mount path. Then export and convert:

```bash
docker volume create axium-upgrade-handoff
docker volume create axium-upgrade-destination

# Initialize ownership of the empty transfer volume from the image's /data.
docker run --rm --network none \
  --mount type=volume,src=axium-upgrade-handoff,dst=/data \
  --entrypoint /app/.venv/bin/python "$AXIUM_SOURCE_IMAGE" \
  -I -c 'import os; assert os.access("/data", os.W_OK)'

docker run --rm --network none \
  --mount "type=volume,src=$AXIUM_SOURCE_VOLUME,dst=/data" \
  --mount type=volume,src=axium-upgrade-handoff,dst=/transfer \
  --mount "type=bind,src=$AXIUM_TARGET_CHECKOUT,dst=/bridge,readonly" \
  --entrypoint /app/.venv/bin/python "$AXIUM_SOURCE_IMAGE" \
  -I /bridge/scripts/export_world.py --data-dir /data --output /transfer/bundle

docker run --rm --network none \
  --mount type=volume,src=axium-upgrade-handoff,dst=/handoff,readonly \
  --mount type=volume,src=axium-upgrade-destination,dst=/data \
  "$AXIUM_TARGET_IMAGE" upgrade --bundle /handoff/bundle --data-dir /data/world

docker run --rm --network none \
  --mount type=volume,src=axium-upgrade-destination,dst=/data \
  "$AXIUM_TARGET_IMAGE" validate --data-dir /data/world

docker run -d --name axium-upgraded --init --stop-timeout 45 \
  -p 127.0.0.1:8000:8000 \
  --mount type=volume,src=axium-upgrade-destination,dst=/data \
  "$AXIUM_TARGET_IMAGE" serve --data-dir /data/world --host 0.0.0.0 --port 8000
```

The mounted volume root already exists, so `/data/world` is the new destination
subdirectory. Keep that path stable for future restarts. The target mounts the
handoff read-only and runs as the image's non-root user. With the client
installed in your host shell, save the retained token privately and inspect
before resuming:

```bash
mkdir -p .local
(umask 077; set -o noclobber
 docker exec axium-upgraded cat /data/world/management.token \
   > .local/upgraded-management.token)
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$PWD/.local/upgraded-management.token"
axium ops status
axium ops resume
```

The token copy refuses an existing file; select a new private filename if
needed. The named target container has its own lifecycle:

```bash
docker stop axium-upgraded
docker start axium-upgraded
docker logs --tail 100 axium-upgraded
```

Keep the original source Compose project stopped. Its `docker compose start`
or `restart` commands still control the preserved source, not this target.
Keep the source image/volume and handoff after activation; changing the old
Compose image against the old volume is not this procedure.

### Optional target Compose project

Choose either the named container above or this separate Compose project for
continued operation. Export, import and offline validation are the same. If
choosing Compose initially, skip the manual `docker run -d` serve command.
If switching after that command, first run `docker stop axium-upgraded` and
wait for it to exit. Running both would contend for the same world lease and
listener port.

Save this file as `compose.upgraded.yaml` in an operator directory:

```yaml
services:
  axium:
    image: ${AXIUM_TARGET_IMAGE}
    command: ["serve", "--data-dir", "/data/world", "--host", "0.0.0.0", "--port", "8000"]
    init: true
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - upgraded:/data
    stop_grace_period: 45s
    restart: "no"

volumes:
  upgraded:
    external: true
    name: axium-upgrade-destination
```

The external volume is the destination already created and validated above;
Compose must not initialize a replacement world. Export the retained target
image ID for Compose interpolation, and use the explicit file and project
name for every target lifecycle command:

```bash
export AXIUM_TARGET_IMAGE
docker compose -f compose.upgraded.yaml -p axium-upgraded up -d
docker compose -f compose.upgraded.yaml -p axium-upgraded ps
docker compose -f compose.upgraded.yaml -p axium-upgraded logs --tail 100 axium

# Stop and restart this target while retaining the same volume and paths:
docker compose -f compose.upgraded.yaml -p axium-upgraded stop
docker compose -f compose.upgraded.yaml -p axium-upgraded start
```

For a first Compose start, obtain its token using the target service name:

```bash
mkdir -p .local
(umask 077; set -o noclobber
 docker compose -f compose.upgraded.yaml -p axium-upgraded exec -T axium \
   cat /data/world/management.token > .local/upgraded-compose-management.token)
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$PWD/.local/upgraded-compose-management.token"
axium ops status
axium ops resume
```

The source's original Compose file and volume remain separate and stopped.


## Failures and returning to the source

| Boundary or diagnostic | Result and operator action |
| --- | --- |
| Source verification or ownership refusal | Source committed state remains unchanged. Stop its owner or repair the actual compatibility/artifact problem; never bypass verification. |
| Export interrupted before a complete handoff | Treat the output as incomplete. Preserve it for inspection and export to another new path. A missing, truncated or mismatched handoff is rejected. |
| Unsupported path, runtime or malformed bundle | Target refuses conversion. Preserve the source and use its original implementation; no best-effort conversion is attempted. |
| Failure after destination reservation, before activation | `.upgrade-incomplete` blocks ordinary Store recovery, validation and serving. Retain the directory for inspection and retry into a different new directory. Do not delete the marker to activate it. |
| Lost result or process death after activation | The destination may already be valid and paused. Run target `validate` before deciding what to do; repeating `upgrade` cannot overwrite it. |
| Failure during later gameplay | Follow ordinary [server recovery](SERVER.md#lifecycle-and-scheduler-policy) with the target implementation. |

Returning to the preserved source is an operator choice: stop the destination,
then recover and serve the untouched source with its original implementation,
paths and credentials. Any gameplay committed only in the destination is absent
from the source. No downgrade or merge of subsequent progress is implemented.
Do not run both as if they were one authoritative civilization.

## What historical verification establishes

1. **Source verification:** the original implementation replays its own committed
   accepted actions, verifies continuation and exports the verified session.
   Controller software is never executed to reconstruct that session.
2. **Migration verification:** the target verifies the handoff, original archive
   hash chains, state/metadata continuity, supported identities and exact
   conversion. It retains the bundle under `history/schema2/` and binds its
   hashes into the new origin. This checks evidence; it does not execute the
   old rules transition or independently repeat old gameplay replay.
3. **Target verification:** target recovery replays only the new segment, from
   the migrated origin, using the target implementation.

Keep the original runtime/image and original data for a future source replay.
The destination's archive preserves records and original absolute paths; it is
not an automatically runnable historical installation. There is no historical
runtime download/launcher, cross-version action replay or player-facing
historical investigation here. Corruption checks do not authenticate a bundle
against a malicious administrator who can rewrite records and hashes.
