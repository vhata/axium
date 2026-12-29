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
`[::1]`. Any other host requires HTTPS unless you opt in to plain HTTP,
as [Plain HTTP to another machine](#plain-http-to-another-machine)
describes. The built-in server speaks plain HTTP, so keep the default
address when running it on your own machine.

Four options override the environment for one command:

| Option | Meaning | Default |
| --- | --- | --- |
| `--url URL` | Server address. Overrides `AXIUM_URL`. | `http://127.0.0.1:8000` |
| `--token-file PATH` | File holding the token. Overrides `AXIUM_TOKEN_FILE`. | none |
| `--allow-insecure-http` | Allow plain HTTP to a host that is not this machine. Same as `AXIUM_ALLOW_INSECURE_HTTP=1`. | off |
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
usage: axium [-h] [--url URL] [--token-file TOKEN_FILE]
             [--allow-insecure-http] [--timeout TIMEOUT]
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

### Plain HTTP to another machine

The built-in server has no HTTPS. To use the client against a server on
another machine you have two choices.

The safer one keeps the default settings: forward a local port to the
server over SSH and connect to that. Nothing crosses the network
unencrypted, and the server stays closed to other machines.
[A player on another machine](../../docs/SERVER.md#a-player-on-another-machine)
has the command.

The other is to tell the client to accept plain HTTP:

```bash
export AXIUM_URL=http://192.168.1.20:8000
export AXIUM_ALLOW_INSECURE_HTTP=1
.venv/bin/axium ops status
```

`192.168.1.20` stands for the server's address. With this setting the
management token is sent unencrypted on every request. Anyone who can
see the traffic between the two machines can read it, and the token
lets its holder run programs on the server machine as the server's
user. Use it only on a network where you trust every machine and
person, such as your own home network, and never across the internet.
The server's operator must also have opened the server to the network.

`AXIUM_ALLOW_INSECURE_HTTP` accepts `1` or `0`. In the SDK, pass
`allow_insecure_http=True` to `Client` or to `load_config`. Without the
setting, the client refuses the address before it sends anything.

## Commands

Each successful command prints one JSON object on standard output.
The fields are described in [Player commands and API](../../docs/PLAYER.md).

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
| `backlog update ENTRY [options]` | Changes selected fields of an existing note. | The note as stored. |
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
code 0. When [creating a note](#backlog) without an explicit ID, the CLI
also prints the generated ID on standard error before sending a request.
If a request fails, its JSON error appears on standard error on a separate
line. For example, this reports a syntax error in `broken.py`.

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
| `entry_id` | The note's ID on a failed `backlog create`, `update` or `close` request. |

| Exit code | Meaning |
| --- | --- |
| 0 | Success. |
| 2 | The client refused the command. It may have read an existing note but sent no write. A mistyped command prints usage text instead of JSON. |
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

`install` requires `--memory-mode reset`. Only `replace` accepts
`--memory-mode retain` as well. With `reset` you can add
`--memory-file FILE` to give the controller a starting memory from a JSON
file. [Memory: reset or retain](../../docs/PLAYER.md#memory-reset-or-retain)
explains the two modes.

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

**Retry a create with the same ID and content.** If you omit
`--entry-id`, the CLI prints a random ID on standard error before its
first request. The line looks like this.

```json
{"entry_id": "fc89270e95114dc591dba505d8bf81af"}
```

If you lose the response, repeat the command with `--entry-id` and the
ID you received. Omitting it again creates another ID and can duplicate
the note. An identical note is returned without writing. If the existing
note differs, the client stops with `backlog_entry_conflict`.

**Update just the fields you want to change.** For example, this changes
the title of the note above and prints it with its description,
references and closed status intact.

```bash
.venv/bin/axium backlog update track-gatherer --title 'Gatherer found'
```

Supply at least one of `--title`, `--description`, `--status` (`open` or
`closed`), `--reference` or `--clear-references`. Use `--description ''`
to clear the description. Each set of `--reference` options replaces the
entire list. Use `--clear-references` to empty it.

Coordinate edits with other writers. The client checks the note before
writing it, so a concurrent change between the two requests can still be
lost, even when you only [close the note](../../docs/PLAYER.md#backlog-notes).

## Python SDK

The library has one class, `Client`, with a method for each command. The
methods return the same JSON the commands print, as dictionaries, and
raise `ClientError` on failure. Use `create_backlog` with a stable ID to
create or retry a note, and `update_backlog` to change individual fields.
`put_backlog` replaces the full note. The method list is in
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
