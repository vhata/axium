# CLI and Python SDK

`axium-client` is the player's tool for talking to an Axium server. It
installs a command, `axium`, and a Python library, `axium_client`, that do
the same things: read what your home base sees, publish controllers,
deploy them, control the world's clock and keep notes. It needs Python
3.12 and nothing else.

This page is the tool's manual. The game-side rules behind each command
(what you may deploy where, what a memory schema is, every error code) are
in [Player commands and API](../../docs/PLAYER.md). If you have not used
Axium before, start with
[Your first controller](../../docs/GETTING_STARTED.md).

## Install

If an operator has already installed the world, follow
[Connect a player](../../docs/SERVER.md#connect-a-player).

For your own tutorial world,
[Terminal A](../../docs/GETTING_STARTED.md#terminal-a-install-axium-and-start-a-world)
builds the client's wheel from an Axium checkout, and
[Terminal B](../../docs/GETTING_STARTED.md#terminal-b-set-up-your-workspace)
creates `.venv` in your controller directory and installs the wheel into
it.

You end up with the command `.venv/bin/axium` and the importable package
`axium_client`, on Python 3.12 only. Every example below runs from that
directory. `.venv/bin/python -m axium_client` is the same program.

## Configuration

The client needs the server's address and its management token, the secret
in the file `management.token` in the world's data directory. Set both
once per terminal:

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE=/path/to/world/management.token
.venv/bin/axium ops status
```

```json
{"committed_tick": 0, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

Both the CLI and the SDK connect directly and ignore proxy settings so
a proxy cannot receive your management token. Plain HTTP is allowed
only for `localhost` or a loopback IP address such as `127.0.0.1` or
`[::1]`. Any other host requires HTTPS. The built-in server speaks plain
HTTP, so keep the default address when running it on your own machine.

Three options override the environment for one command:

| Option | Meaning | Default |
| --- | --- | --- |
| `--url URL` | Server address. Overrides `AXIUM_URL`. | `http://127.0.0.1:8000` |
| `--token-file PATH` | File holding the token. Overrides `AXIUM_TOKEN_FILE`. | none |
| `--timeout SECONDS` | How long to wait for each socket operation. | `30` |

These go **before** the command name:

```bash
.venv/bin/axium --timeout 5 ops status
```

After the command name they are an error:

```bash
.venv/bin/axium ops status --timeout 5
```

```text
usage: axium [-h] [--url URL] [--token-file TOKEN_FILE] [--timeout TIMEOUT]
             {observe,targets,software,deployments,backlog,ops} ...
axium: error: unrecognized arguments: --timeout 5
```

The CLI and SDK have no overall deadline or response size limit. Each
read gets a fresh timeout, so a server that keeps sending small amounts
of data can keep a command waiting longer than `--timeout`.

The token can also be given in the `AXIUM_TOKEN` variable; a token file
is used in preference to it. [Connecting](../../docs/PLAYER.md#connecting)
has the full rule. There is no option for passing the token itself on the
command line.

`.venv/bin/axium --help` lists the commands, and every command explains
its own arguments, for example `.venv/bin/axium deployments replace
--help`.

## Commands

Each command prints one JSON object on one line. The fields are described
in [Player commands and API](../../docs/PLAYER.md).

| Command | What it does | What it prints |
| --- | --- | --- |
| `observe` | Reads what your home base knows now. | The base's observation, its ID and the current tick. |
| `targets` | Lists the entities you can deploy to now. | Each entity's ID, position and current controller. |
| `software list` | Lists published controller versions. | Each version's identity, version, memory schema and hash. |
| `software publish FILE --identity NAME --version V --memory-schema LABEL` | Uploads one controller file under a name and version. | The new entry. |
| `deployments list` | Lists the starting controllers and every deployment you made. | A list of receipts. |
| `deployments install ID --identity NAME --version V --memory-mode reset` | Attaches a controller to an entity that has none. | A receipt. |
| `deployments replace ID --identity NAME --version V --memory-mode reset\|retain` | Swaps an entity's controller for another version. | A receipt. |
| `deployments remove ID` | Detaches an entity's controller and discards its memory. | A receipt. |
| `backlog list` | Lists your notes. | Every note. |
| `backlog show ENTRY` | Reads one note. | The note. |
| `backlog create --title TEXT` | Writes a note. | The note as stored, including its ID. |
| `backlog update ENTRY --title TEXT` | Rewrites a note. | The note as stored. |
| `backlog close ENTRY` | Marks a note closed. | The note as stored. |
| `ops status` | Shows the clock. | The status object. |
| `ops pause` | Stops the clock. | The status object. |
| `ops resume` | Starts the clock. | The status object. |
| `ops step` | Advances a paused world one tick. | The status object. |
| `ops interval SECONDS` | Sets the time between ticks. | The status object. |

`ID` is an entity ID from `targets`. In the starter world the home base is
`1` and the first unit is `2`.

## Output, errors and exit codes

A command that succeeds prints its JSON on standard output and exits with
code 0. A command that fails prints a JSON error on standard error instead:

```bash
.venv/bin/axium software publish broken.py \
  --identity my-broken --version 1 --memory-schema m1
```

```json
{"error": "invalid_artifact", "message": "Server rejected the request (HTTP 422)", "status": 422}
```

| Field | Meaning |
| --- | --- |
| `error` | A fixed code naming the failure. All of them are listed under [Errors](../../docs/PLAYER.md#errors). |
| `message` | A sentence for people. |
| `status` | The HTTP status for a complete server error, or `null` for a client or connection failure. |
| `operation_id` | Only on a failed deployment: the ID the request used. |
| `entry_id` | Only on a failed `backlog create` or `update`: the note's ID. |

| Exit code | Meaning |
| --- | --- |
| 0 | Success. |
| 2 | The command line, the configuration or a local file was wrong. Nothing was sent. A mistyped command prints ordinary usage text, not JSON. |
| 3 | The server could not be reached, the response was interrupted or the answer was unusable. |
| 4 | The server returned a complete error response. |

When the server rejects a request, `message` is always `Server rejected
the request (HTTP nnn)`, so the code is all you get.
[Errors](../../docs/PLAYER.md#errors) says what each code means and what
to do about it. In the example above `broken.py` has a syntax error, and
the answer does not say where. Check a controller locally before
publishing it:

```bash
.venv/bin/python -m py_compile broken.py
```

```text
  File "broken.py", line 1
    def broken(:
               ^
SyntaxError: invalid syntax
```

Exit code 3 does not mean nothing happened: a request that timed out may
still have been carried out. The client sends each request once and never
retries by itself.
[Receipts and retries](../../docs/PLAYER.md#receipts-and-retries) says
what is safe to run again.

## Deployments

`install` and `replace` need `--memory-mode reset` or `--memory-mode
retain`. With `reset` you can add `--memory-file FILE` to give the
controller a starting memory from a JSON file.
[Memory: reset or retain](../../docs/PLAYER.md#memory-reset-or-retain)
explains the two modes. The client accepts `retain` with `install` and
leaves it to the server to reject.

```bash
.venv/bin/axium deployments replace 1 \
  --identity my-factory --version 2 --memory-mode retain
```

```json
{"action": "replace", "committed_tick": 0, "entity_id": 1, "memory_mode": "retain", "operation_id": "49f22b2a631245789963f32af3e32284", "revision": 2, "software": {"identity": "my-factory", "version": "2"}}
```

The client made up the `operation_id` above. Pass `--operation-id` to
choose your own, which lets you repeat a deployment safely; see
[Receipts and retries](../../docs/PLAYER.md#receipts-and-retries).

## Clock control

The `ops` commands show and move the world's clock, and each prints the
status object.
[Controlling the clock](../../docs/PLAYER.md#controlling-the-clock)
explains what each one does and every field of the output.

```bash
.venv/bin/axium ops step
```

```json
{"committed_tick": 1, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

## Backlog

The backlog is a list of short notes kept with the world.
[Backlog notes](../../docs/PLAYER.md#backlog-notes) describes the fields
and their limits.

```bash
.venv/bin/axium backlog create --entry-id track-gatherer \
  --title 'Track the gatherer' \
  --description 'Unit 2 left camera range on tick 4' \
  --reference software:starter-gather@3 --reference tick:4
.venv/bin/axium backlog show track-gatherer
.venv/bin/axium backlog close track-gatherer
.venv/bin/axium backlog list
```

Each command prints the note, or for `list` every note, as stored.
`--description`, `--status` (`open` or `closed`) and `--reference` are
optional, and `--reference` can be repeated. Without `--entry-id`,
`create` makes a random ID that you have to read from its output.

**Warning:** `backlog create --entry-id X` overwrites an existing note `X`
without asking, and `backlog update` sets every option you leave out back
to its default, which empties the description and references and reopens a
closed note.

`backlog close` and the SDK's `close_backlog` read the note, then send
the same title, description and references back with status `closed`.
This overwrites any edits made between the read and the write.

## Python SDK

The library has one class, `Client`, with a method for each command. The
methods return the same JSON the commands print, as dictionaries, and
raise `ClientError` on failure. The method list is in
[Player commands and API](../../docs/PLAYER.md#python-sdk).

This script reads the clock, lists the deployment targets, then publishes
`factory.py` from the current directory and deploys it to entity `1`, the
starter world's home base:

```python
from pathlib import Path

from axium_client import Client, ClientError, load_config

client = Client.from_config(load_config())

status = client.status()
print(status["state"], status["committed_tick"])

for target in client.targets()["targets"]:
    print(target["entity_id"], target["software"])

try:
    client.publish(
        "my-factory", "1", Path("factory.py").read_bytes(),
        memory_schema="my-factory-v1",
    )
    receipt = client.deploy(
        "replace", 1, identity="my-factory", version="1",
        memory_mode="reset", memory={"built": 0},
        operation_id="sdk-example-1",
    )
    print(receipt["action"], receipt["revision"])
except ClientError as error:
    print(error.code, error.status, error.operation_id)
```

Save it as `sdk_example.py` next to `factory.py` and run it with the
client's Python:

```bash
.venv/bin/python sdk_example.py
```

On the world used to write this page it printed:

```text
paused 8
1 {'identity': 'my-factory', 'version': '1'}
replace 16
```

`load_config()` reads the same environment variables as the command.
`ClientError` carries `code`, `message` and `status`, and
`error.as_dict()` returns the object the command would print.
