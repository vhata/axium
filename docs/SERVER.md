# Running a persistent world

Increment 0.9c provides one trusted, self-hosted world in one server
process. FastAPI serves operational controls; a dedicated owner thread
opens SQLite, recovers the session and advances the existing persistence
Store. Player presence has no effect on ticking. Authenticated
[player management](PLAYER.md) supports immutable trusted software, local
deployment, current home knowledge and an engineering backlog. There is no
browser UI, arbitrary host command endpoint or untrusted-code service.

## First start on macOS or Linux

Install the Python 3.12 and uv prerequisites in [Development](DEVELOPMENT.md),
then run from the checkout:

```bash
bash scripts/setup.sh
uv run --no-sync python -m axium_server init \
  --data-dir .local/world --scenario starter-v1 --seed 11 --interval 5
uv run --no-sync python -m axium_server serve --data-dir .local/world
```

Initialization creates a new durable world and copies its trusted software
into the data directory. It defaults to **paused**. Serving opens an existing
world; it never initializes or repairs one. Repeating initialization cannot
replace the database or an incomplete initialization. Choose a separate
empty directory for another disposable world; preserve failed files for
investigation before deliberately removing anything.

In another terminal:

```bash
curl --fail http://127.0.0.1:8000/livez
curl --fail http://127.0.0.1:8000/readyz
export AXIUM_TOKEN_FILE="$PWD/.local/world/management.token"
uv run --no-sync axium ops status
uv run --no-sync axium ops resume
uv run --no-sync axium ops pause
uv run --no-sync axium ops step
uv run --no-sync axium ops interval 5
```

Ctrl-C or SIGTERM stops the server gracefully. Start the same `serve`
command to continue. Keep the data directory at its original absolute path:
controller argv contains absolute artifact and interpreter paths. The
application installation and interpreter must remain compatible as described
under [Retaining a world](#retaining-a-world).

## Operational API

Except for liveness, readiness and OpenAPI discovery, requests require the
management Bearer token created during explicit initialization. See
[access control](PLAYER.md#access-and-knowledge) for credential handling.
All mutations require JSON, including `{}` for commands without parameters.
Unknown body fields, invalid types, nonfinite values and unsupported
intervals return HTTP 422 with `{"error":"invalid_request"}`. The API schema
is at `/openapi.json`. No interactive documentation UI is included.

| Request | Completion and response |
| --- | --- |
| `GET /livez` | HTTP 200, `{"live":true}` while HTTP is responsive, including world failure. |
| `GET /readyz` | The status object; HTTP 200 for safely running or paused worlds, 503 during initialization, shutdown or failure. |
| `GET /status` | HTTP 200 with the most recently published operational status. |
| `POST /pause` `{}` | Wait for any current tick to finish, persist pause and return the paused boundary status. |
| `POST /resume` `{}` | Verify availability; on paused-to-running resume, persist the preference and schedule one interval later. Already running is unchanged. |
| `POST /step` `{}` | Only while paused: wait for exactly one committed tick, remain paused, then return that boundary status. |
| `PUT /interval` `{"seconds":5}` | Persist a changed interval at the serialized command boundary and reset the next running opportunity to now plus that interval. An unchanged value is a no-op. |

The status object has exactly `state`, `committed_tick`, `tick_interval`,
`tick_in_progress`, `error_code`, `recovery_required` and `ready`. The tick
and interval may be null before recovery succeeds. `tick_in_progress` does
not publish a candidate tick: `committed_tick` remains the previous durable
head until commit succeeds. A response records its command's completion
boundary; another queued command can subsequently change the world.

Commands are synchronous acknowledgements, serialized in owner queue order.
The bounded queue rejects excess pending work with HTTP 503.
Concurrent steps while paused each request one tick. A step ordered after
resume fails with HTTP 409. Requests rejected during initialization,
shutdown or failure return HTTP 503. Operational errors have the shape
`{"error":"stable_code"}`; host exceptions, paths and controller diagnostics
are logged privately. An accepted command continues if the HTTP client
disconnects. A timed-out client must inspect status before deciding whether
to issue another step: repeated requests are distinct commands, without
idempotency keys or exactly-once network delivery claims. Deployment commands
use separate durable operation IDs; see [retry semantics](PLAYER.md#retries-and-failures).

Command conflicts use `world_not_paused` (409). Unavailable lifecycle states
use `world_unavailable` (503), failures during a command use `world_failed`
(503), and a full queue uses `command_queue_full` (503). Status failures use
`initialization_required`, `invalid_initialization`, `world_in_use`,
`software_unavailable`, `stale_owner`, `persistence_failure` or
`transition_failure`. Inspect trusted process logs for the underlying cause.

No route returns world snapshots, journal rows, global entity rosters, controller
memories, software paths, undelivered messages or developer diagnostics.
These controls are operator privileges, independent of simulated radio
connectivity. They do not grant a player remote unit observations or control.

## Lifecycle and scheduler policy

The explicit states are `initializing`, `running`, `paused`, `stopping`,
`stopped` and `failed`. Readiness means the recovered world can safely
advance when requested; paused worlds are ready. Liveness only means the
process can respond. Initialization and retained-history verification happen
on the owner thread, so a long recovery does not block liveness.

Only that thread opens, uses and closes the Store and operational settings
connection. HTTP handlers read an immutable status and enqueue commands;
they never borrow a SQLite connection. All ticks and commands share one
serialized lifecycle. Player reads, catalog/backlog updates and deployment
activation use that same queue. After sixteen queued commands, an overdue
tick receives a turn; a pause at the front and shutdown retain priority.
Commands stay FIFO and ticks never overlap. The generic engine and logical simulation clock have
no dependency on HTTP, threads or real time.

Scheduling uses a monotonic clock and condition waits. The default interval
is five seconds, a conservative development setting, not gameplay balance.
The supported finite interval is 0.01 through 86400 seconds inclusive; the
bounds prevent unusable timer arithmetic and accidental busy loops. Booleans
and numeric strings are invalid. An initial running start or paused-to-running resume schedules its
first tick one interval later. A slow tick runs to completion. Missed slots
are skipped until the next strictly future cadence slot, with no queued
catch-up ticks and no overlap. Changing interval resets the deadline at the
command boundary; it does not interrupt an in-progress tick.

Pause takes effect after an already executing tick commits or fails.
On SIGTERM, Uvicorn first stops accepting new connections and drains active
HTTP requests for up to 30 seconds. Already accepted commands and autonomous
ticks can still finish during that drain. The ASGI lifespan then asks the
coordinator to stop: it rejects new and queued work, finishes an admitted tick,
and closes connections on their owning thread. The coordinator does
not admit another tick after that stop boundary. To determine the final
committed tick, wait until the process has exited. Forced termination can interrupt a
controller, but recovery uses the Store's durable head and never repeats
already committed world effects. Trusted controller filesystem/network side
effects remain outside SQLite rollback.

Operational settings live in a versioned `server_settings` table alongside
the unchanged authoritative persistence tables. Pause and tick interval
persist independently of wall time. Clean shutdown preserves the running
or paused preference. A clean restart of a running world schedules from the
new monotonic time; downtime contributes no simulation ticks.

A durable in-progress marker is committed before invoking a tick or
activating a deployment, and cleared after success. Deployment changes use
non-ticking durable revisions; they do not advance the logical clock. If a process dies before clearing it, startup first recovers
the durable head and persists **paused**, even if that tick committed. This
conservative interruption policy avoids automatic retry of uncertain work;
inspect status and logs, then explicitly resume. Ordinary controller crashes
retain the existing gameplay semantics: old instance memory and no proposals,
while other controllers and the tick proceed.

Trusted transition, database, artifact and stale-owner failures latch
`failed`; the scheduler never loops over a failing tick. It closes and reopens
the Store to establish the durable head before any further execution, retains
failure status and attempts to persist pause. Repair the actual cause and
restart using the original data. Startup with unresolved incompatibility or
corruption stays failed and unready. If even recovery fails, the reported tick
is null rather than a claim about an uncertain commit. No
HTTP command resets a failed world or bypasses compatibility checks.

### Owner thread and HTTP boundary

```mermaid
flowchart TD
  H[HTTP event loop] -->|Read immutable status| S[Published status]
  H -->|Enqueue commands| Q[Bounded FIFO queue]
  Q --> O[Dedicated owner thread]
  O --> T[Scheduler]
  T -->|Advance one tick| P[Persistence Store]
  P -->|Begin transaction and verify head and pins| D[(SQLite)]
  P -->|Stage inside transaction| X[Shared session transition]
  X -->|Candidate session| P
  P -->|Write and commit| D
  P -->|Committed head| O
  O --> S
```

The Store acquires its writer transaction, checks the durable head and
verifies artifact pins before invoking the shared session transition.
Only the owner touches storage and executes controllers. Slow operations
do not block the HTTP event loop. A missed monotonic deadline is skipped,
not accumulated as catch-up work. Management traffic gets a bounded burst
before an overdue tick; a front-of-queue pause and shutdown retain priority.

## Ownership and trust

The supported deployment has one process and one world on local storage.
A lifetime advisory lock guards the canonical data directory; a competing
owner fails before scheduling. Directory symlinks resolve to the same lease.
The database must be a normal singly linked file: database symlinks and
hardlinks are rejected to prevent alternate paths from bypassing ownership.
The command launcher rejects multi-worker environment settings and starts
one Uvicorn worker without reload. Store stale-head checks remain an
additional guard against trusted tools that bypass the server lease. Never
run an external mutating Store owner alongside the service. Filesystem
replacement, network filesystems and distributed coordination are unsupported.
Do not remove or replace a lock file while the service owns it.

Only deploy trusted controllers. Subprocess limits and filtered observations
are not a security sandbox. A random owner-only management token authenticates player access and
operational mutations/status; health and schema discovery remain public.
This is intended for a trusted single-player machine; default binding is loopback.
Do not publish the port to an untrusted network. No cloud infrastructure,
external database, task queue or paid service is needed.

## Starter world

`starter-v1` uses the existing `combat-v1` registry and protocol 5 with default
simulation seed 11. Its fixed 15 by 15 terrain has a home clearing and eastward
corridor. A protected stationary base has a range-two camera, capacity-40
storage, rate-six charger and fabricator. One worker starts at home with
walking, range-two camera, capacity-24 charged battery, capacity-four cargo,
extractor and Structure. A finite 30-matter deposit lies east of home.

The standalone `starter-gather` version 3 and `starter-manufacture` version 3
deployments use programs bundled byte-for-byte from the existing examples. The gatherer uses legitimate
home instructions, filtered observations and private map/return-energy
memory; the base is instructed to manufacture at most one additional unit.
Initialization copies the packaged scripts to persistent artifacts and records
scenario, seed and software identities. Store pins verify executable/script
bytes before continuation. Serving never updates those files from the image.

This small scenario demonstrates exploration, extraction, return, charging,
material delivery and manufacturing. Resources are finite; it is not an
endless economy or a balanced game. The manufactured unit starts without a deployment and remains idle until
the player installs software through the local servicing API. There is no
automatic remote software installation, combat encounter, radio coordination
or new gameplay policy in this starter.

## Docker Compose

Docker with the Compose plugin is required for these commands. Run them from
the checkout. The image installs locked Python 3.12 workspace dependencies;
the service runs as a non-root user with one process and stable paths.

```bash
docker compose build
docker compose run --rm axium init --data-dir /data \
  --scenario starter-v1 --seed 11 --interval 5
docker compose up -d
docker compose ps
docker compose logs --tail 100 axium
mkdir -p .local
(umask 077; docker compose exec -T axium cat /data/management.token > .local/management.token)
export AXIUM_TOKEN_FILE="$PWD/.local/management.token"
uv run --no-sync axium ops status
```

Resume with the API command above. The Compose port is bound to
`127.0.0.1:8000`. A persistent named volume mounted at `/data` holds the
SQLite database, operational/player settings, credential, backlog and immutable
deployment artifacts.
Mutable data is outside the image; application and interpreter paths remain
stable across container restarts. The health check uses readiness, so an
operational failure leaves a running but unhealthy container for inspection.
A paused world is healthy. The shutdown grace period permits the normal
starter's bounded invocations to complete; larger rosters or slow storage
may need a longer operator-configured grace period.

```bash
# Stop without deleting civilization data:
docker compose stop
# Start the same containers and data:
docker compose start
# Gracefully stop and restart against the same volume:
docker compose restart
# Remove containers and network, preserving the named volume:
docker compose down
# Destructive: remove the civilization's persistent volume too:
docker compose down --volumes
```

Deleting the volume deletes the civilization, memories and pinned scripts.
Initialization after deletion creates a new world; stopping and restarting
containers does not. Back up the entire data directory/volume while stopped,
including artifacts, using a consistent filesystem copy. Preserve the original
application image as well; a database-only backup is insufficient for future
controller execution.

After stopping the service, obtain trusted offline tick and session-hash
diagnostics with:

```bash
docker compose run --rm axium inspect --data-dir /data
```

This refuses to inspect through an active server ownership lease. Use the
session hash and pinned artifact bytes to compare civilization continuity;
changing pause or interval settings can legitimately change database file
bytes. Keep these developer diagnostics separate from player observations.

The supplied image and retained-volume lifecycle were
[validated on local Colima Linux/arm64](DEVELOPMENT_HISTORY.md#container-lifecycle-verification),
including non-root ownership, healthy/unhealthy transitions, container
recreation and unchanged downtime. In that image a handled SIGTERM produces
exit 143 after `Application shutdown complete.`; that exit code alone does
not imply a failed graceful shutdown. Retain shutdown logs and verify the
durable head when investigating an interrupted stop.

## Retaining a world

Ordinary recovery continues to require the world's exact implementation and
player-policy fingerprints. Preserve the original image/interpreter, package
source, artifact bytes and absolute paths. Installing or rebuilding a different
image against the same volume is not an implicit upgrade.

The explicit [civilization upgrade procedure](UPGRADING.md) supports the
pinned schema-2 implementation from `6505202` to this schema-3 implementation.
The original runtime verifies the source without controller execution; the
target creates a separate complete destination, initially paused at the same
tick. Historical records remain bound to their originating implementation.
Unsupported versions and incomplete destinations fail explicitly.

Use the complete offline validator before activating an upgraded world:

```bash
uv run --no-sync python -m axium_server validate --data-dir .local/upgraded-world
```

Unlike the smaller `inspect` diagnostic, `validate` checks the authoritative
session, available software, player metadata/settings and retained migration
evidence. Both refuse an active ownership lease. Keep their diagnostics
private. The upgrade walkthrough covers new destination paths, Docker volumes,
backup/runtime retention, credentials and failure handling.

Earlier databases that lack supported server/player initialization are not
invented into complete civilizations. No compaction, history truncation, fast
checkpoint recovery or general migration framework is supplied. Long-lived
storage growth and broader protocol compatibility remain separate work.

## Executable verification

```bash
uv run --no-sync python -m examples.server_lifecycle
```

This developer demonstration runs real server processes and HTTP commands in
an owned temporary directory. It checks autonomous progression, paused
stability, exact single-step, resume, shutdown, unchanged downtime and restart
against the same data. Privileged offline Store inspection compares complete
session hashes and private memories, then a missing artifact demonstrates
failure without reset. Those diagnostics are never exposed over HTTP.
Measurements identify sample duration and workload; they do not establish
fleet-scale performance or general storage bounds. See
[Development history](DEVELOPMENT_HISTORY.md#09b--production-session-coordination)
for the recorded validation and its limits.
