# Server reference

This page states exactly what the Axium server does: its commands, the
HTTP routes an [operator](CONCEPTS.md#the-server-and-the-client) uses to
watch and control the clock, how ticks are scheduled, and what happens on
shutdown and failure. It is for someone who already runs a server and
wants precise behaviour. To install a server and start a world, follow
[Install and run a world](SERVER.md) first.

Terms such as world, tick, controller, data directory and management
token are explained in [How Axium works](CONCEPTS.md).

## Server commands

Run every command on this page from the directory where Axium is
installed. The examples follow [Install and run a world](SERVER.md): the
variable `AXIUM_HOME` holds the path of your Axium directory, the program
is in `$AXIUM_HOME/server` and the data directory is `$AXIUM_HOME/world`.
Always give `--data-dir` as a full path.

`axium-server` has five subcommands. Each takes `--data-dir`. On success a
command exits with status 0. When it cannot do what was asked it prints
one line starting with `axium-server:` on standard error and exits with
status 1. A missing or misspelled option prints a usage message and exits
with status 2.

### `init`

Creates a new world in a data directory. It never changes a world that is
already there.

| Option | Default | Meaning |
| --- | --- | --- |
| `--data-dir PATH` | required | Where to create the world. The directory is created, readable by you only, along with any missing parents. |
| `--scenario NAME` | `starter-v1` | Which world to create. `starter-v1`, described in [Your starter world](STARTER_WORLD.md), is the only choice. |
| `--seed INTEGER` | `11` | Seed for the world's random number generator. The map is the same for every seed. A seed repeats the random sequence; controller input, timeouts and external state can still change play. |
| `--interval SECONDS` | `5.0` | Seconds between ticks while the world runs, from `0.01` to `86400` (one day). |
| `--running` | off | Make the world tick as soon as it is served. Without this option the world starts paused. |

```bash
uv run --no-sync axium-server init --data-dir "$AXIUM_HOME/world"
```

```json
{"database": "/Users/you/axium/world/world.sqlite3", "state": "paused"}
```

`database` is the full path of the world's database file and `state` is
`paused` or `running`, the state the world will be in when you serve it.

`init` writes these files into the data directory:

| File | Contents |
| --- | --- |
| `world.sqlite3` | The world: its history, the clock settings, published controllers' records and the player's notes. |
| `artifacts/` | The controller source files. A new world holds the two starter controllers, `gather.py` and `manufacture.py`. |
| `initialization.json` | A record of what `init` created: scenario, seed and the starter controllers' SHA-256 hashes. |
| `management.token` | The [management token](CONCEPTS.md#the-server-and-the-client), readable by you only. |
| `.owner.lock` | An empty file the server locks while it has the world open. See [One process, one world](#one-process-one-world). |

If the directory already holds any of the first four, `init` stops
without changing anything:

```text
axium-server: initialization requires a new world and artifact directory
```

That includes a directory where an earlier `init` was interrupted part
way. Use a new directory in that case. An interval outside the allowed
range is refused before anything is created:

```text
axium-server: tick interval must be between 0.01 and 86400 seconds
```

### `serve`

Opens a world and serves it over HTTP until you stop it.

| Option | Default | Meaning |
| --- | --- | --- |
| `--data-dir PATH` | required | The world to serve. |
| `--host ADDRESS` | `127.0.0.1` | The address to listen on. The default accepts connections from this machine only. Read [Trust and exposure](#trust-and-exposure) before changing it. |
| `--port NUMBER` | `8000` | The port to listen on, from 1 to 65535. |

```bash
uv run --no-sync axium-server serve --data-dir "$AXIUM_HOME/world"
```

```text
INFO:     Started server process [18863]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

The number in brackets is the process ID and will differ.

`serve` does not create or repair a world. Pointed at a directory with no
world, or a world it cannot open, it still starts and answers HTTP, but
the world's state is `failed` and
[`error_code`](#error-codes-in-the-status-object) says why.

All server output goes to standard error in the terminal where `serve`
runs. Axium logs lifecycle changes at `INFO`, interrupted tick recovery
at `WARNING` and failures at `ERROR` with the error code and traceback.
See [Logs](OPERATING.md#logs) for what to look for and how to save them.

`serve` always runs as a single process. It refuses to start if the
environment asks for anything else:

| Environment variable | `serve` refuses when | Message |
| --- | --- | --- |
| `WEB_CONCURRENCY` | set to anything but `1` | `axium-server: WEB_CONCURRENCY must be 1; Axium supports exactly one server process` |
| `UVICORN_WORKERS` | set to anything but `1` | `axium-server: UVICORN_WORKERS must be 1; Axium supports exactly one server process` |
| `UVICORN_RELOAD` | set to anything but empty, `0` or `false` | `axium-server: UVICORN_RELOAD is unsupported for authoritative sessions` |

To stop the server press Ctrl-C, or send the process `SIGTERM`.
[Shutdown and interruption](#shutdown-and-interruption) describes what
happens next.

### `inspect`

Prints a short summary of a stopped world. It reads the world's saved
history and checks that it is consistent, and changes nothing.

```bash
uv run --no-sync axium-server inspect --data-dir "$AXIUM_HOME/world"
```

```json
{"committed_tick": 0, "deployments": 2, "developer_diagnostics": true, "epoch": 0, "implementation_fingerprint": "9da7daa95324", "schema_version": 3, "session_hash": "be4cc435e3297ba094396da5dbe12a4b9878e0d8a981543479805ab6c51497bc", "snapshot_hash": "c3f22796a0549e3e8c40db9b2b5f66d5556e22d7f56d254729e0a497ad056407"}
```

| Field | Meaning |
| --- | --- |
| `committed_tick` | The last tick the world completed and saved. |
| `deployments` | How many entities have a controller. A new starter world has 2: the base and the first unit. |
| `developer_diagnostics` | Always `true`. It marks the output as operator information that a player could not get through the game. |
| `epoch` | The current stretch of history. A new world starts at 0. Upgrading a schema 2 world starts epoch 1. |
| `implementation_fingerprint` | First 12 hexadecimal digits of the SHA-256 hash of the saved Python and core package identity. The server package has a separate check during `validate` and startup. |
| `schema_version` | The SQLite storage format, currently 3. |
| `session_hash` | A fingerprint of the simulation snapshot, current controller deployments and their memories, and the previous tick's events. |
| `snapshot_hash` | A fingerprint of the simulation snapshot alone, including the world state and random number generator state. |

Use `session_hash` to compare the simulation before and after a restore.
Two copies with matching hashes can still have different backlog notes,
published software lists, deployment receipts or clock settings. Check
those separately after startup with `backlog list`, `software list`,
`deployments list` and `ops status` in the
[client](../packages/client/README.md#commands).

### `validate`

Checks a stopped world and prints a summary. On top of what
`inspect` checks, it verifies that every published controller file is
present and unaltered, that the token file is usable, and that the clock
settings, deployment records and notes can be read. It runs no controller
and changes nothing. Run it after restoring a backup or finishing an
[upgrade](UPGRADING.md), before you serve the world.

```bash
uv run --no-sync axium-server validate --data-dir "$AXIUM_HOME/world"
```

```json
{"committed_tick": 0, "developer_diagnostics": true, "epoch": 0, "implementation_fingerprint": "9da7daa95324", "paused": true, "provenance": null, "revision": 0, "schema_version": 3, "session_hash": "be4cc435e3297ba094396da5dbe12a4b9878e0d8a981543479805ab6c51497bc", "snapshot_hash": "c3f22796a0549e3e8c40db9b2b5f66d5556e22d7f56d254729e0a497ad056407"}
```

Shared fields have the same meaning as for [`inspect`](#inspect).
Validation also reports these fields.

| Field | Meaning |
| --- | --- |
| `paused` | The saved clock setting at the time of validation. |
| `provenance` | `null` for a world made by `init`. For a world made by `upgrade`, the migration name, metadata version and source tick and revision. Add `--full-provenance` to include the source-file hashes and other source metadata. |
| `revision` | How many changes have been saved: one for each tick and one for each deployment change. |

Check `ops status` when the server is ready. Even if `validate` reported
`"paused": false`, the server pauses on startup if it finds an
[interrupted tick or deployment](#shutdown-and-interruption).

A world that fails a check produces one line and exit status 1, for
example:

```text
axium-server: unsupported SQLite schema version 2; explicit migration required
```

`inspect` and `validate` both need the server stopped. While a server has
the world open they print:

```text
axium-server: world already has a process owner
```

### `upgrade`

Builds a new world in a new data directory from the exported files of an
older one. It takes `--bundle PATH`, the directory holding the export, and
`--data-dir PATH`, the directory to create. The output and optional
`--full-provenance` flag match [`validate`](#validate). The whole procedure, including
how to produce the export, is in
[Upgrade from an older world](UPGRADING.md).

## Operational HTTP API

The server's HTTP API has two parts. The player routes under `/player/`
are documented in [Player commands and API](PLAYER.md#http-api). The
routes below show and control the clock. The client's `axium ops`
commands call them.

| Route | Request body | Token | What it does |
| --- | --- | --- | --- |
| `GET /livez` | none | no | Returns `{"live":true}` with HTTP 200 whenever the process can answer, including when the world has failed. |
| `GET /readyz` | none | no | Returns the status object. HTTP 200 when the world is [ready](#world-states), 503 when it is not. |
| `GET /openapi.json` | none | no | Returns a machine-readable description of every route. |
| `GET /status` | none | yes | Returns the status object with HTTP 200, whatever the state. |
| `POST /pause` | `{}` | yes | Pauses the clock. A tick already under way finishes first. Pausing a paused world changes nothing. |
| `POST /resume` | `{}` | yes | Checks that every deployed controller's file is intact, then starts the clock. The first tick comes one interval later. Resuming a running world leaves its schedule alone. |
| `POST /step` | `{}` | yes | Runs exactly one tick on a paused world and leaves it paused. On a running world it fails with `world_not_paused`. |
| `PUT /interval` | `{"seconds": 5}` | yes | Sets the seconds between ticks, from `0.01` to `86400`. On a running world the next tick comes one new interval from now. Sending the value already in force changes nothing. |

The four routes that change the clock answer only when the change has
been saved, and return the status object as it stands at that moment.

### Sending requests

For routes marked "yes", the client reads the management token from a
file and sends it in the [Authorization header](PLAYER.md#http-api).
Using the client keeps the token out of command arguments and bypasses
proxies.

With a new world running on this machine, open a second terminal in
`$AXIUM_HOME/server`, with `AXIUM_HOME` set as above. Send `GET /status`
to check that the clock is paused at tick 0.

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_HOME/world/management.token"
.venv/bin/axium ops status
```

```json
{"committed_tick": 0, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

A `POST` or `PUT` body must be a JSON object sent with
`Content-Type: application/json`. Routes that take no parameters still
need an empty object. In the same terminal, this sends `POST /step` with
`{}` and advances the paused world to tick 1.

```bash
.venv/bin/axium ops step
```

```json
{"committed_tick": 1, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

The server reads the token file once, when it starts.
[Change the management token](OPERATING.md#change-the-management-token)
gives the rules for the file and how to replace it.

### The status object

| Field | Meaning |
| --- | --- |
| `state` | One of the six [world states](#world-states). |
| `committed_tick` | The last tick the world completed and saved. `null` while the server is still loading the world, and when it could not read the world at all. |
| `tick_interval` | Seconds between ticks while running. `null` in the same cases as `committed_tick`. |
| `tick_in_progress` | `true` while a tick is being worked out. `committed_tick` does not change until that tick has been saved. |
| `error_code` | `null` in normal operation. After a failure, one of the [error codes](#error-codes-in-the-status-object) below. |
| `recovery_required` | `true` after a failure. It stays `true` until the server is restarted. |
| `ready` | `true` when `state` is `running` or `paused` and `recovery_required` is `false`. |

`/status` and `/readyz` report the most recent status the server
published. They do not wait for a tick or a queued request to finish.

### Errors

A request that fails returns a JSON object with one field, `error`, and
the HTTP status shown. These are all the errors the clock routes can
return. The player routes add their own, listed under
[Errors](PLAYER.md#errors) on the player page.

| HTTP status | `error` | When |
| --- | --- | --- |
| 401 | `unauthorized` | The `Authorization` header is missing, or does not carry this world's token. The response also has a `WWW-Authenticate: Bearer` header. |
| 409 | `world_not_paused` | `POST /step` on a running world. |
| 413 | `request_too_large` | The request body is larger than 8 MiB (8,388,608 bytes). |
| 422 | `invalid_request` | The body is missing, is not JSON, is not sent as `application/json`, repeats a key, has a field the route does not take, or has a value of the wrong type. For `PUT /interval` this covers a number outside `0.01` to `86400` and anything that is not a JSON number, such as `"5"` or `true`. The response does not say which part was wrong. |
| 503 | `management_unavailable` | When the server started it could not read `management.token`, or the file did not meet the token rules. Every route that needs a token answers this until the file is fixed and the server restarted. |
| 503 | `world_unavailable` | The world is not ready: it is still loading, shutting down or `failed`. Requests that were waiting when the server began to shut down, or when the world failed, also get this answer. |
| 503 | `world_failed` | The world failed while carrying out this request. The request may or may not have taken effect. Check `/status`. |
| 503 | `command_queue_full` | 128 requests are already waiting. Try again shortly. |

For example, a step on a running world:

```json
{"error":"world_not_paused"}
```

The server checks a request in a fixed order: the token first, then the
size of the body, then whether the body is well-formed JSON, then the
route, then the fields. So a request without a valid token gets 401 even
for a path that does not exist. With a valid token, a path the server
does not have returns HTTP 404 with `{"error":"not_found"}`, and a known
path with the wrong method returns HTTP 405 with
`{"error":"method_not_allowed"}`. The server has no interactive API
browser, so `/docs` is one of the paths that return 404.

### Lost responses

Disconnecting does not cancel an accepted request. If a `POST /step`
response is lost, the outcome is unknown. Even an unchanged `/status`
with `tick_in_progress` set to `false` can mean the step is still in the
queue. Every step requests a new tick. Send another only if two ticks
would be acceptable.

You can repeat pause, resume and interval requests if you still want
that clock setting. For deployment and note retries, see
[Receipts and retries](PLAYER.md#receipts-and-retries).

## World states

| `state` | Meaning | Ready |
| --- | --- | --- |
| `initializing` | The server has started and is loading the world from the data directory. | no |
| `running` | The clock is ticking. | yes |
| `paused` | The clock is stopped. Steps, deployments and every other request still work. | yes |
| `stopping` | The server is shutting down and is finishing work already under way. | no |
| `stopped` | Shutdown is complete and the data directory is closed. | no |
| `failed` | Something went wrong that the server will not try to work around. See [When the world fails](#when-the-world-fails). | no |

Ready means the world is loaded and can tick when asked. A paused world
is ready. Liveness (`/livez`) is weaker: it means only that the process
answers HTTP. Loading happens in the background, so `/livez` answers and
`/readyz` returns 503 with `initializing` while a large world loads.
`/readyz` is the route to use for a health check that should report a
failed world as unhealthy.

The server stops listening for connections before it enters `stopping`,
so a client does not normally see `stopping` or `stopped`.

### Error codes in the status object

When `state` is `failed`, `error_code` gives the kind of failure. The
server's terminal output has the detail.
[Troubleshooting](OPERATING.md#troubleshooting) lists the causes of each
code and what to do.

| `error_code` | Meaning |
| --- | --- |
| `initialization_required` | The data directory, `world.sqlite3` or the token file is missing. |
| `invalid_initialization` | The data directory is there but is not as `init` left it: the token file, the database file or `artifacts/` breaks a rule, the server's own records in the database are damaged, or the server's code has changed since the world was created. |
| `world_in_use` | Another process has this world open. |
| `software_unavailable` | A controller file or its Python interpreter is missing or has changed, or a deployed controller points outside this world's `artifacts/` directory. |
| `stale_owner` | Something other than this server changed the world's database while the server was running. |
| `persistence_failure` | The world's database could not be read or written, failed a consistency check, or was created by different Axium code or a different Python version. |
| `transition_failure` | Any other failure, including one the operating system reported, such as a permission error. |

## Scheduling

The clock interval can be any number of seconds from `0.01` to `86400`.
`init` sets it, `PUT /interval` changes it, and it is saved with the
world. Whether the world is paused is saved the same way. Both survive a
restart.

While the world runs:

- The first tick comes one interval after the world starts running. That
  applies when a running world is served, and when a paused world is
  resumed.
- Ticks never overlap. A tick that takes longer than the interval runs to
  completion.
- After each tick, the next one is set for the next point on the same
  regular schedule that is still in the future. Points that passed while
  the tick was running are skipped, and the skipped ticks are not made up
  later. For example, with a 5-second interval, if the tick due at 10
  seconds finishes at 17 seconds, the next tick is at 20 seconds and the
  one that would have been at 15 never happens.
- Changing the interval sets the next tick to one new interval from the
  moment the change is handled. It does not cut short a tick already
  under way.
- Time while the server is stopped adds no ticks. A running world that is
  restarted picks up from its last saved tick, with its first new tick
  one interval after it finishes loading.

Scheduling follows a clock that only moves forward, so changing the
machine's date or time does not cause or skip ticks.

### How requests and ticks take turns

The server does one thing to the world at a time. Every clock request and
every player request, including reads such as `GET /player/observation`,
waits in one line and is handled in the order it arrived. Ticks take
their turns in the same sequence, so a request never sees a half-finished
tick.

```mermaid
flowchart LR
    reads["GET /livez<br/>GET /readyz<br/>GET /status"] -->|answered at once| status["Latest status"]
    requests["Clock and player<br/>requests"] --> line["Waiting line<br/>up to 128 requests"]
    line --> worker["One worker:<br/>one request or one tick<br/>at a time"]
    timer["Tick timer"] --> worker
    worker --> data[("Data directory")]
    worker -->|after each change| status
```

The diagram shows why `/status` answers immediately during a slow tick
while `/pause` waits for the tick to finish: status reads skip the line
and everything else goes through the single worker.

The rules for the line:

- At most 128 requests can wait. A request that arrives when 128 are
  waiting is refused with `command_queue_full`.
- A waiting request is handled before a tick that has come due.
- So that a steady stream of requests cannot hold the clock back, the
  server counts the requests it has handled since the last scheduled
  tick. When that count has reached 16 and a tick is overdue, the tick
  runs before the next waiting request.
- A `pause` at the front of the line is the exception. It is always
  handled before an overdue tick.
- Several `step` requests sent together each run one tick, in order.

## Shutdown and interruption

Ctrl-C or `SIGTERM` starts an orderly shutdown:

1. The server stops accepting new connections and waits up to 30 seconds
   for requests already being answered to finish. Ticks that come due
   during this wait still run.
2. Requests still waiting in line after that are refused with
   `world_unavailable`.
3. A tick or request already under way finishes and is saved. No new
   tick starts.
4. The server closes the data directory and exits.

The server prints this as it goes:

```text
INFO:     Shutting down
INFO:     Waiting for application shutdown.
INFO:     Application shutdown complete.
INFO:     Finished server process [18863]
```

After Ctrl-C the process exits with status 0. After `SIGTERM` it exits
with status 143, which is the normal result of an orderly `SIGTERM`
shutdown and does not mean something went wrong. The last committed tick
is final only once the process has exited. A world that was running when
it was shut down is running again when next served, and a paused one is
paused.

If the process is killed outright, or the machine loses power, there is
no orderly shutdown. The server guards against this with a marker in the
world's database. It saves the marker before every tick and before every
deployment change, and removes it afterwards. If the marker is still
there at the next start, the server:

- loads the world as it was last saved. A tick is saved completely or not
  at all, so the interrupted tick has either happened or it has not. It
  is never run a second time to make up for the interruption.
- saves the world as paused, even if it was running before.
- prints `Recovered an interrupted tick; world is paused for operator
  resume`.

The status then shows `paused` with no error code. Check
`committed_tick`, then resume when you are satisfied. If a deployment was
being applied at the time, the player can find out whether it took effect
by sending the same command again with the same operation ID, as
described under [Receipts and retries](PLAYER.md#receipts-and-retries).

Saving a tick is all-or-nothing only for the world's own data. A
controller is an ordinary program, and anything it did outside the game
before the interruption, such as writing a file, stays done.

## When the world fails

A controller that crashes, runs out of time or prints an invalid answer
does not fail the world. Its entity does nothing that tick and the tick
goes ahead.

The world enters `failed` when the server itself cannot continue safely:
it cannot open the data directory, a controller file has gone missing or
changed, the database does not pass its checks, or saving a tick did not
complete cleanly. When that happens the server:

- stops ticking. It does not retry the tick that failed.
- sets `state` to `failed`, `recovery_required` to `true` and
  `error_code` to the kind of failure, and prints the detail to its
  terminal.
- reloads the world from disk, without running any controller, to find
  the last tick that was saved. `committed_tick` shows that tick. If the
  world cannot be read, `committed_tick` is `null`.
- saves the world as paused, if it can still write to it.
- refuses waiting and later requests with `world_unavailable`. The
  request that was being handled when the failure happened gets
  `world_failed`.

The process keeps running so that you can read `/status`, and `/livez`
keeps answering. No HTTP request clears a failure. Fix the cause, stop
the server and start it again. If the cause is gone, the world comes up
`paused` at its last saved tick and you can resume it.

There is one case where the server does not mark the world paused. If it
could not take the lock on the data directory, because another process
holds it (`world_in_use`), the directory is missing or unreadable, or the
database file breaks the rules under
[One process, one world](#one-process-one-world), it leaves the world
exactly as it found it.

## One process, one world

A server process serves one world, and a world can be open in only one
process at a time. The server enforces this with a lock on the file
`.owner.lock` in the data directory. `serve` holds the lock for as long
as it runs. `init`, `inspect`, `validate` and `upgrade` hold it while
they work. A second process that wants the same world is turned away:
`serve` reports `world_in_use` in its status, and the other commands
print `axium-server: world already has a process owner`.

Before creating a lock file, `serve`, `inspect` and `validate` check for
`world.sqlite3`. An empty directory stays empty.

Rules that keep the lock meaningful:

- Leave `.owner.lock` alone. Do not delete or replace it while a server
  is running. The file is always empty.
- The data directory may be reached through a symbolic link. The server
  follows the link first, so two paths to one directory share one lock.
- `world.sqlite3` must be an ordinary file with one name. If it is a
  symbolic link, or has a second hard link, the server refuses the world
  with `invalid_initialization`. Backup tools that work by hard-linking
  files will cause this.
- `management.token` and the files in `artifacts/` must also be ordinary
  files with one name each, and `artifacts/` must be a real directory.
- Do not swap the database file for another one while the server is
  running.
- Keep the data directory on a local disk. The lock relies on the
  operating system's file locking, which network file systems do not
  provide dependably, and it cannot coordinate servers on different
  machines.
- Do not let any other program write to `world.sqlite3`. The lock only
  stops other Axium commands. If the server finds that the database
  changed behind its back, it stops with `stale_owner`.

## Published controllers on disk

When a player [publishes](CONCEPTS.md#publishing-and-deploying) a
controller, the server stores the source in `artifacts/` as a read-only
file named after the SHA-256 hash of its contents, with a `.py` ending.
The two starter controllers keep the names `gather.py` and
`manufacture.py`.

- The file is written and flushed to disk before the version is recorded
  in the database. If the server dies between the two, the file is left
  behind with no record. It is harmless. Publishing the same source again
  checks the file and uses it.
- Published versions are never deleted, and there is no command to delete
  one. `artifacts/` only grows.
- At startup and during `validate`, the server checks the recorded
  script path of each active deployment against this world's `artifacts/`
  directory. A mismatch reports both paths to the operator. A missing
  controller interpreter reports its recorded path. These paths stay
  out of HTTP status responses.
- When the server starts, it checks every published file against its
  recorded hash, whether or not anything still uses it. For controllers
  that are deployed, it also checks the Python interpreter that runs
  them, by path and by content. It repeats the check on deployed
  controllers at every resume and every tick.
- If a file or the interpreter is missing or different, the world fails
  with `software_unavailable`. The server never fetches, rebuilds or
  substitutes a file. Putting back the exact original bytes and
  restarting clears the failure.

The server starts each controller directly, as the recorded Python
interpreter with the options `-I -S` followed by the controller file's
full path. No shell is involved, and the player cannot add arguments. The
only environment variable the controller receives is a default `PATH`.

The server checks that published source compiles. That check says nothing
about whether the controller follows the
[controller protocol](CONTROLLERS.md) or what it does when it runs.

## Deployments and the clock

Installing, replacing or removing a controller does not run a tick. It
changes which controller an entity has and what memory it starts with,
and nothing else in the world. The new controller first runs on the next
tick. Deployments, publishing and notes all work while the world is
paused, and the HTTP response is sent only after the change has been
saved.

## Trust and exposure

Controllers are ordinary programs that the server runs as your user, and
the management token lets its holder publish controllers. Read
[Trust and safety](CONCEPTS.md#trust-and-safety) for what follows from
that. For the HTTP side, keep these points in mind:

- The server speaks plain HTTP, without encryption, and has one token
  with full access. It has no accounts and no read-only access.
- `/livez`, `/readyz` and `/openapi.json` need no token. They reveal the
  status object and the list of routes, and nothing about the game, the
  controllers or the files on the machine.
- Nothing in the game limits what a controller can do to the machine. A
  unit's sight or radio range restricts what the controller is told about
  the world. It does not restrict the files or network the program can
  reach.

For those reasons, keep `--host` at `127.0.0.1` unless every machine that
can reach the port is one you would trust with your user account. The
`axium` client refuses plain HTTP to another machine unless the player
opts in; [A player on another machine](SERVER.md#a-player-on-another-machine)
describes that and the safer route through SSH.

## Related pages

- [Install and run a world](SERVER.md): installing, directly or under
  Docker.
- [Look after a world](OPERATING.md): logs, backups, what must not
  change, and troubleshooting.
- [Player commands and API](PLAYER.md): the player routes and the `axium`
  client.
- [Upgrade from an older world](UPGRADING.md): moving a world to a newer
  version of Axium.
