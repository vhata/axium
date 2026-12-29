# Player commands and API

This page is the reference for everything a player can ask a server to do:
what each command reads or changes, the rules the server applies, the HTTP
routes underneath and every error you can get back. It assumes you have
done [Your first controller](GETTING_STARTED.md) or
[connected to a world an operator installed](SERVER.md#connect-a-player).
The words used here are defined in [How Axium works](CONCEPTS.md).

The examples run the client as `.venv/bin/axium` from the player directory
the tutorial created (`$AXIUM_TUTORIAL/civilization`). The client prints
one line of JSON; longer outputs are reformatted and trimmed here. The
tool's own options, output and exit codes are in
[CLI and Python SDK](../packages/client/README.md).

Anyone who holds the management token can run code on the server's
machine; see [Trust and safety](CONCEPTS.md#trust-and-safety).

## Connecting

The client needs two things: the server's address and the management
token.

| Setting | Environment variable | Command-line option | Default |
| --- | --- | --- | --- |
| Server address | `AXIUM_URL` | `--url` | `http://127.0.0.1:8000` |
| File holding the token | `AXIUM_TOKEN_FILE` | `--token-file` | none |
| The token itself | `AXIUM_TOKEN` | none | none |
| Allow plain HTTP to another machine | `AXIUM_ALLOW_INSECURE_HTTP=1` | `--allow-insecure-http` | off |

For the addresses the client accepts and how it handles proxies, see
[Client configuration](../packages/client/README.md#configuration). To
play from a machine other than the server's, see
[Plain HTTP to another machine](../packages/client/README.md#plain-http-to-another-machine).

The token is created when the operator initializes a world. It is the file
`management.token` in the world's data directory, readable only by the
user who created it. Point the client at that file instead of copying its
contents around:

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE="$AXIUM_TUTORIAL/world/management.token"
.venv/bin/axium ops status
```

A token file, from the option or the variable, is used in preference to
`AXIUM_TOKEN`. If the file cannot be read the client stops with
`invalid_configuration` and does not try the other source. With no token
configured, the client reports `invalid_configuration` before sending a
protected request. With the wrong token, the server answers `unauthorized`.

Every route needs the token except three that reveal nothing about the
game: `/livez`, `/readyz` and `/openapi.json` (see [HTTP API](#http-api)).

### Changing the management token

The server reads the token once, when it starts. To replace it, the
operator stops the server, writes a new token into `management.token` and
starts the server again;
[Change the management token](OPERATING.md#change-the-management-token) has the
commands. Clients using the old token then get `unauthorized` until they
are given the new one. Changing the token does not change the world.

## What you can see

You can read two things about the world: what your home base observes, and
which entities are close enough to deploy to. There is no command that
shows a unit out of the base's sight, the whole map, or a controller's
memory.

### `observe`

`observe` prints what the home base knows at the current tick. It is the
same observation the base's own controller receives. On a new starter
world:

```bash
.venv/bin/axium observe
```

```json
{
  "tick": 0,
  "home_entity_id": 1,
  "capabilities": ["grid.camera", "resource.manufacture"],
  "observation": {
    "position": {"x": 1, "y": 7},
    "storage": {"amount": 0, "capacity": 40},
    "previous_outcomes": [],
    "hardware": [
      {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "fabricator", "functional": true, "integrity": 1, "maximum": 1}
    ],
    "camera": {
      "range": 2,
      "cells": [
        {"position": {"x": 1, "y": 5}, "traversable": false},
        {"position": {"x": 1, "y": 6}, "traversable": true}
      ],
      "entities": [
        {"entity_id": 2, "position": {"x": 1, "y": 7},
         "hardware": [
           {"component": "walking", "functional": true, "integrity": 1, "maximum": 1}
         ]}
      ]
    }
  }
}
```

The real output lists 8 hardware components on the base, 14 camera cells
and 3 components on the unit.

| Field | Meaning |
| --- | --- |
| `tick` | The last tick the world completed. |
| `home_entity_id` | Your home base's entity ID. In the starter world it is `1`. |
| `capabilities` | What the base's hardware lets its controller do. |
| `observation.position` | Where the base is on the grid. |
| `observation.storage` | Matter held by the base and how much it can hold. |
| `observation.previous_outcomes` | The result of each action the base's controller asked for on the previous tick. |
| `observation.hardware` | The base's own components and their condition. `functional` is false when `integrity` reaches zero. |
| `observation.camera.range` | How many cells the camera sees in each direction. |
| `observation.camera.cells` | The visible cells and whether each can be walked on. |
| `observation.camera.entities` | Other entities the camera sees, with ID and position. This is how you learn where a unit is while it is near home. |

A base with a working radio would also have `observation.radio`, holding
the messages delivered to it this tick. They are shown for one tick and
are not kept. The starter base has no radio. The complete observation
format is in the [controller protocol](CONTROLLERS.md#observation).

Nothing here is history. `observe` shows the current tick only, and
`previous_outcomes` covers only the base's own actions, so the base cannot
tell you why a unit's controller failed. You cannot yet read a deployed
controller's error output; see
[Debugging](WRITING_CONTROLLERS.md#debugging) for what to do instead.

### `targets`

`targets` lists the entities you can deploy to right now, and what each is
running:

```bash
.venv/bin/axium targets
```

```json
{"home_entity_id": 1, "service_range": 1, "tick": 0,
 "targets": [
   {"entity_id": 1, "position": {"x": 1, "y": 7},
    "software": {"identity": "starter-manufacture", "version": "3"}},
   {"entity_id": 2, "position": {"x": 1, "y": 7},
    "software": {"identity": "starter-gather", "version": "3"}}]}
```

`software` is `null` for an entity with no controller, such as a newly
manufactured unit. `service_range` is how far from the base, in cells, a
unit may be and still be deployed to. [Where you can
deploy](#where-you-can-deploy) gives the exact rule.

## Publishing controllers

Publishing stores one controller source file on the server under a name
(its identity) and a version. It does not change what any entity runs.
From the directory holding `factory.py`:

```bash
.venv/bin/axium software publish factory.py \
  --identity my-factory --version 1 --memory-schema my-factory-v1
```

```json
{"identity": "my-factory", "memory_schema": "my-factory-v1",
 "protocol_version": 5,
 "sha256": "af838d8a2ca338098ce053f1a42507a298ded2e726a75e2382b907d38578d772",
 "version": "1"}
```

`sha256` is the hash of the bytes the server stored. `software list`
prints every published version in the same form, including the two the
starter world comes with.

The rules:

- **A version never changes.** Publishing the same identity and version
  again succeeds only if the file bytes and the memory schema are
  identical, in which case you get the same answer back. Anything else is
  `software_version_conflict`. To change a controller, publish a new
  version.
- **Versions are never deleted.** There is no command to remove a
  published version, and it stays in the list after nothing runs it.
- **Labels.** The identity, the version and the memory schema are each 1
  to 64 characters: letters, digits, `.`, `_` and `-`, starting with a
  letter or digit. A version is a label, so `2`, `2.1` and `fix-return`
  are all valid and the server does not order them.
- **Memory schema.** This is a label you choose for the shape of the
  memory this version reads and writes. It matters only when you
  [replace a controller and keep its memory](#memory-reset-or-retain).
- **The file.** One nonempty UTF-8 Python file using only the standard
  library. An optional UTF-8 byte-order mark counts toward the file
  hash. The server compiles the original bytes without running them,
  so a file can publish cleanly and still crash every tick.
- **Size.** A request may be at most 8 MiB. The file is sent
  base64-encoded, which leaves room for a source file of a little under
  6 MiB.

If the file is empty, is not UTF-8 or fails to compile, you get
`invalid_artifact`. The server does not say which line is wrong, so check
first with `.venv/bin/python -m py_compile factory.py`.

The server keeps its own copy. Editing or deleting your source file
afterwards has no effect on what is published or deployed.

## Deploying

Deploying attaches a published version to one entity. There are three
actions, and each entity runs at most one controller.

| Action | What it does | Fails when |
| --- | --- | --- |
| `install` | Attaches a controller to an entity that has none. | The entity already has one (`deployment_exists`). |
| `replace` | Swaps the entity's controller for another published version. | The entity has none (`deployment_missing`). |
| `remove` | Detaches the controller and discards its memory. | Never, for an entity in reach. Removing from an entity with no controller succeeds. |

```bash
.venv/bin/axium deployments replace 1 \
  --identity my-factory --version 1 --memory-mode reset \
  --operation-id factory-v1-to-base
```

```json
{"action": "replace", "committed_tick": 0, "entity_id": 1,
 "memory_mode": "reset", "operation_id": "factory-v1-to-base",
 "revision": 1, "software": {"identity": "my-factory", "version": "1"}}
```

`1` is the entity ID of the starter world's home base; take IDs from
`targets`. A deployment takes effect as soon as the command returns. It
works whether the world is paused or running, it does not advance the
clock, and the entity's next tick runs the new controller.

### Where you can deploy

You can deploy to an entity only when all of these are true at the moment
the server handles the command:

- It is your home base, the unit you started with, or a unit your base
  manufactured.
- It is the base itself, or the base's camera currently sees it.
- It is on the base's cell or one of the four cells directly beside it.
  Diagonal neighbours are too far.
- It has not been destroyed.

Anything else gets `deployment_target_unavailable`, with no indication of
which condition failed. A unit that `targets` listed a moment ago may have
walked away by the time you deploy. Publishing a version does not let you
update a unit in the field, and neither does radio contact: a unit keeps
the controller it left home with until it comes back.

If an entity is destroyed, its controller and memory are discarded with
it.

### Memory: reset or retain

`install` and `replace` require `--memory-mode`.

- `reset` starts the controller with new memory: `null` by default, or the
  JSON value in the file you pass as `--memory-file`. The value may be
  nested at most 63 levels deep, and its integers must lie between
  -(2^53 - 1) and 2^53 - 1; otherwise the server answers `invalid_memory`.
- `retain` keeps the memory the entity's current controller has. It is
  valid only with `replace`, and only when the old and new versions were
  published with the same memory schema; otherwise the server answers
  `incompatible_memory`. The server does not inspect the memory. The
  schema label is your statement that the new version can read what the
  old one wrote.

The CLI accepts only `reset` for `install` because there is no memory to
keep. Sending `retain` with `install` directly over HTTP gives
`invalid_request`. The retained memory is never sent back to you.

### Receipts and retries

A successful deployment returns a receipt:

| Field | Meaning |
| --- | --- |
| `operation_id` | The name of this request. You choose it with `--operation-id`, or the client makes a random one and prints it. Same syntax as a label. |
| `action`, `entity_id`, `software`, `memory_mode` | What was done. `software` is `null` for `remove`. |
| `committed_tick` | The world's tick when the change was saved. |
| `revision` | A counter the server increases each time it saves a tick or a deployment. It orders several deployments made during one tick. |

The operation ID makes a deployment safe to repeat. If you send the same
request again with the same ID, the server returns the original receipt
and does nothing else. It does not reset memory a second time, and it
answers even if the unit has since left. This is what to do when a
deployment times out and you do not know whether it happened: run the
identical command again with the same `--operation-id`. A failed
deployment prints the ID it used, so you can do this even when the client
chose the ID.

Using an ID again for a different request is `operation_id_conflict`.
Receipts are kept for the life of the world.

`deployments list` prints the receipt of every deployment you made, in
order, after one entry for each controller the world started with. Those
have an `operation_id` of `initial:` followed by the entity ID, revision 0
and tick 0. The list is a record of what you asked for. It does not tell
you whether a unit still exists or what it runs now; only `targets` shows
that, and only for entities in reach.

The client sends each request once. If you lose the response, the server
can still carry out the command. The other commands have no operation ID,
so how you handle a timeout depends on the command.

- **`ops step`** asks for a new tick every time. Treat the result as
  unknown. Even if `ops status` shows the same tick and
  `tick_in_progress` is false, your step could still be waiting in line.
  Send another step only if you are willing to advance twice.
- **`ops pause`, `resume` and `interval`** can be repeated if you still
  want that clock setting.
- **`software publish`** returns the same entry when you repeat the
  command with the same file bytes and labels.
- **`backlog create`** can be repeated with the same `--entry-id` and
  content. If you omit the ID, the client prints a random one on
  standard error before sending the request. Use that ID on the retry.
- **`backlog update` and `close`** can overwrite
  [someone else's edits](#backlog-notes). Check `backlog show ENTRY`
  before trying again.

## Controlling the clock

The `ops` commands show and control the world's clock. They need the same
token as everything else.

| Command | What it does |
| --- | --- |
| `ops status` | Prints the clock's state. Changes nothing. |
| `ops pause` | Stops the clock. If a tick is in progress, it finishes first. |
| `ops resume` | Starts the clock. The first tick happens one interval later. |
| `ops step` | Advances a paused world by exactly one tick and leaves it paused. On a running world it fails with `world_not_paused`. |
| `ops interval SECONDS` | Sets how long a running world waits between ticks, from `0.01` to `86400` seconds (one day). On a running world the next tick is one new interval from now. |

Every `ops` command prints the same status object, as it stands after the
command:

```bash
.venv/bin/axium ops status
```

```json
{"committed_tick": 0, "error_code": null, "ready": true,
 "recovery_required": false, "state": "paused",
 "tick_in_progress": false, "tick_interval": 5.0}
```

| Field | Meaning |
| --- | --- |
| `state` | `paused` or `running` in normal use. `initializing` while the server starts, `stopping` or `stopped` while it shuts down, and `failed` when it cannot continue. |
| `committed_tick` | The last tick the world completed and saved. `null` if the server could not load the world. |
| `tick_interval` | Seconds between ticks while running. |
| `tick_in_progress` | True while the server is working out a tick. `committed_tick` does not move until that tick is saved. |
| `error_code` | `null` unless something has gone wrong, then a short code naming the cause. The codes and what to do about each are listed under [Troubleshooting](OPERATING.md#troubleshooting). |
| `recovery_required` | True after a failure that the operator has to deal with by restarting the server. |
| `ready` | True when the state is `paused` or `running` and no recovery is required. Other commands work only when this is true. |

The interval and whether the world is paused are saved with the world
and survive a server restart. Time the server spends stopped adds no
ticks.

## Backlog notes

The backlog is a list of short notes stored with the world: things you
noticed, questions to follow up, what to try next. Each note records the
tick at which it was written, and the notes stay with the world, so anyone
you give the token to sees the same list. Nothing in the game reads them,
and you can keep notes in your own repository instead.

```bash
.venv/bin/axium backlog create --entry-id track-gatherer \
  --title 'Track the gatherer' \
  --description 'Unit 2 left camera range on tick 4' \
  --reference software:starter-gather@3 --reference tick:4
```

```json
{"created_tick": 5, "description": "Unit 2 left camera range on tick 4",
 "entry_id": "track-gatherer",
 "references": ["software:starter-gather@3", "tick:4"],
 "status": "open", "title": "Track the gatherer", "updated_tick": 5}
```

| Field | Limits |
| --- | --- |
| `entry_id` | Same syntax as a label. The client makes a random one if you give none. |
| `title` | 1 to 200 characters. |
| `description` | Up to 4000 characters. Empty by default. |
| `status` | `open` or `closed`. Closed notes stay in the list. |
| `references` | Up to 32 strings of up to 200 characters each. They are free text; the server does not check that they refer to anything. |
| `created_tick`, `updated_tick` | Set by the server from the world's tick. Writing a note does not advance the clock. |

`backlog create` accepts an identical note at the same ID, and refuses
a different one. `backlog update` changes the fields you specify on an
existing note. The [CLI and Python SDK](../packages/client/README.md#backlog)
page shows how to choose an ID, retry a create and clear a field.

The CLI reads the note before writing. The HTTP `PUT` and the SDK's
`put_backlog` always write a whole note, and the last write wins.
Even `backlog close` writes the whole copy back as closed. If someone
changes the title between the read and the write, closing the note
restores the old title. Coordinate edits to shared notes.

## HTTP API

The client sends JSON over HTTP. For example, `ops status` sends
`GET /status` and prints the [clock status](#controlling-the-clock).
It reads the token from the file you [configured](#connecting) and
connects directly, ignoring proxy settings.

If you write your own client, send the token in the `Authorization`
header as `Bearer`, a space and the token. Keep the token out of command
arguments, which other processes can read. Connect directly to the
intended server and refuse redirects so the token stays private.

Request bodies are JSON objects. A `POST` with nothing to say still needs
an empty object, `{}`. Unknown fields, repeated keys and values of the
wrong type (a number sent as a string, for example) are rejected with
`invalid_request`. A failed request returns a body of the form
`{"error": "unauthorized"}` with one of the codes under
[Errors](#errors), and nothing else.

These three routes need no token:

| Route | Returns |
| --- | --- |
| `GET /livez` | `{"live": true}` whenever the server process can answer. |
| `GET /readyz` | The [status object](#controlling-the-clock). HTTP 200 when `ready` is true, 503 otherwise. |
| `GET /openapi.json` | A machine-readable description of every route. |

There is no interactive API browser: the server does not serve `/docs` or
`/redoc`.

Clock routes. Each returns the status object.

| Route | Request body | CLI command |
| --- | --- | --- |
| `GET /status` | none | `ops status` |
| `POST /pause` | `{}` | `ops pause` |
| `POST /resume` | `{}` | `ops resume` |
| `POST /step` | `{}` | `ops step` |
| `PUT /interval` | `{"seconds": 5}`, a number from 0.01 to 86400 | `ops interval 5` |

Player routes.

| Route | Request body | Response | CLI command |
| --- | --- | --- | --- |
| `GET /player/observation` | none | `tick`, `home_entity_id`, `capabilities`, `observation` | `observe` |
| `GET /player/targets` | none | `tick`, `home_entity_id`, `service_range`, `targets` (each `entity_id`, `position`, `software`) | `targets` |
| `GET /player/software` | none | `software`, a list of published versions | `software list` |
| `POST /player/software` | `identity`, `version`, `memory_schema`, `source_base64` | One published version: `identity`, `version`, `memory_schema`, `sha256`, `protocol_version` | `software publish` |
| `GET /player/deployments` | none | `records`, a list of receipts | `deployments list` |
| `POST /player/deployments` | `operation_id`, `action`, `entity_id`, `memory_mode`, and for `install` and `replace` also `identity`, `version` and optionally `memory` | One receipt: `operation_id`, `revision`, `committed_tick`, `entity_id`, `action`, `software`, `memory_mode` | `deployments install`, `replace`, `remove` |
| `GET /player/backlog` | none | `entries`, a list of notes | `backlog list` |
| `GET /player/backlog/{entry_id}` | none | One note: `entry_id`, `title`, `description`, `status`, `references`, `created_tick`, `updated_tick` | `backlog show` |
| `PUT /player/backlog/{entry_id}` | `title`, and optionally `description`, `status`, `references` | The note as stored | `backlog create`, `update`, `close` |

Details of the request fields:

- `source_base64` is the controller file's bytes, base64-encoded.
- `action` is `install`, `replace` or `remove`. `memory_mode` is `reset`
  or `retain`.
- `memory` is the starting memory for a `reset`. Leave it out for `null`.
  It must be left out with `retain` and with `remove`, and `remove` must
  use `reset` and name no software.
- `entity_id` is a whole number from 1 upwards.

## Errors

Every failure has a code. Over HTTP it arrives as `{"error": "CODE"}` with
the status shown. The client prints it on standard error with a message
and exits with a nonzero code:

```bash
.venv/bin/axium ops step
```

```json
{"error": "world_not_paused", "message": "Server rejected the request (HTTP 409)", "status": 409}
```

The message for a server error is always that generic sentence. Only the
code says what went wrong.

| Code | HTTP | When it happens | What to do |
| --- | --- | --- | --- |
| `unauthorized` | 401 | The token is missing or is not this server's token. | Point `AXIUM_TOKEN_FILE` at this world's `management.token`. |
| `not_found` | 404 | The server has no route for that path. | Check the URL against the HTTP API. |
| `method_not_allowed` | 405 | The route does not support that method. | Check the `Allow` response header. |
| `software_not_found` | 404 | A deployment names an identity and version that were never published. | Check `software list`, then publish or fix the labels. |
| `backlog_not_found` | 404 | `backlog show`, `update` or `close` names a note that does not exist. | Check `backlog list`. |
| `software_version_conflict` | 409 | You published an existing identity and version with different bytes or a different memory schema. | Publish under a new version. |
| `deployment_target_unavailable` | 409 | The entity is not [in reach](#where-you-can-deploy): not yours, not seen, too far, destroyed or nonexistent. | Run `targets`. Wait for the unit to come home. |
| `deployment_exists` | 409 | `install` on an entity that already has a controller. | Use `replace`. |
| `deployment_missing` | 409 | `replace` on an entity with no controller. | Use `install`. |
| `incompatible_memory` | 409 | `replace` with `retain`, but the two versions have different memory schemas. | Use `reset`, or publish the new version with the old schema if it can read the old memory. |
| `operation_id_conflict` | 409 | The operation ID was already used for a different deployment. | Choose a new ID. |
| `world_not_paused` | 409 | `ops step` on a running world. | `ops pause` first. |
| `home_unavailable` | 409 | Your home base has been destroyed. `observe`, `targets` and deployments all fail. | You can no longer observe or deploy in this world. |
| `request_too_large` | 413 | The request body is over 8 MiB. | Publish a smaller file. |
| `invalid_request` | 422 | The request is malformed: bad JSON, an unknown or missing field, a wrong type, a label with characters that are not allowed, a title or reference that is too long, an interval outside 0.01 to 86400, `retain` with `install`, or `memory` with `retain`. | Compare the request with this page. The server does not say which part was wrong. |
| `invalid_artifact` | 422 | The published file is empty, is not UTF-8 or does not compile. | Run `.venv/bin/python -m py_compile` on the file. |
| `invalid_memory` | 422 | The starting memory is nested more than 63 levels deep or holds an integer beyond 2^53 - 1 in either direction. | Simplify the memory file. |
| `world_unavailable` | 503 | The server is starting, shutting down or has failed. | Run `ops status`. If the state is `failed`, the operator has to look at the server. |
| `world_failed` | 503 | The server hit an internal failure while carrying out this command. | The same. Do not assume the command had no effect. |
| `command_queue_full` | 503 | 128 commands are already waiting. | Wait and try again. |
| `management_unavailable` | 503 | The server could not read its own token file when it started. | The operator has to fix `management.token` and restart. |

The client adds a few codes of its own. Only `http_error` carries an
HTTP status. The others have `"status": null`.

| Code | Exit code | When it happens |
| --- | --- | --- |
| `invalid_configuration` | 2 | The URL, token, token file or timeout is unusable, or no token is configured. |
| `backlog_entry_conflict` | 2 | A note with different content already uses that ID. Read it before deciding whether to update it. |
| `invalid_request` | 2 | The client refused to send the request, for example `--memory-file` with `--memory-mode retain`. |
| `invalid_input` | 2 | A local file could not be read, or a memory file is not valid JSON. |
| `connection_failed` | 3 | The connection failed, timed out or ended before the whole response arrived, even if the server sent an error status. The server may still have acted. See [Receipts and retries](#receipts-and-retries). |
| `invalid_response` | 3 | The server reported success but the client could not use the response as a JSON object. |
| `http_error` | 4 | The server answered with an error but no recognizable code. |

A server error reported by the CLI gives exit code 4. A create uses
`backlog_not_found` during its initial check to proceed with a new note.

## Python SDK

The client package is also a library. Every method returns the same JSON
the matching command prints, as a `dict`, and raises `ClientError` on any
failure above.

| Method | Does the same as |
| --- | --- |
| `Client(url, token, timeout=30.0, allow_insecure_http=False)` | Connects with explicit settings. |
| `Client.from_config(load_config())` | Connects using `AXIUM_URL`, `AXIUM_TOKEN_FILE`, `AXIUM_TOKEN` and `AXIUM_ALLOW_INSECURE_HTTP`. |
| `status()` | `ops status` |
| `pause()` | `ops pause` |
| `resume()` | `ops resume` |
| `step()` | `ops step` |
| `set_interval(seconds)` | `ops interval` |
| `observation()` | `observe` |
| `targets()` | `targets` |
| `software()` | `software list` |
| `publish(identity, version, source, memory_schema=...)` | `software publish`. `source` is the file's bytes. |
| `deployments()` | `deployments list` |
| `deploy(action, entity_id, identity=..., version=..., memory_mode=..., memory=None, operation_id=None)` | `deployments install`, `replace` and `remove`. `memory` is a JSON value, not a file. |
| `backlog()` | `backlog list` |
| `backlog_entry(entry_id)` | `backlog show` |
| `create_backlog(entry_id, title=..., description="", status="open", references=())` | `backlog create --entry-id ENTRY` |
| `update_backlog(entry_id, title=None, description=None, status=None, references=None)` | `backlog update ENTRY`. Supply at least one field. `None` keeps the fetched value. |
| `put_backlog(title=..., description="", status="open", references=(), entry_id=None)` | Direct HTTP `PUT`. Creates or replaces a whole note without checking for existing content. |
| `close_backlog(entry_id)` | `backlog close` |

`ClientError` has `code`, `message`, `status` (the HTTP status, or `None`),
and `operation_id` or `entry_id` when the failed call was a deployment or
a note. A working example is in the
[CLI and Python SDK](../packages/client/README.md#python-sdk) page.

## Where to go next

- [CLI and Python SDK](../packages/client/README.md) for the tool's
  options, output and exit codes.
- [Write your own controller](WRITING_CONTROLLERS.md) for the program you
  publish.
- [Controller protocol](CONTROLLERS.md) for the full request and response
  format.
