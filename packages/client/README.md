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

The client is built from an Axium checkout and installed into a virtual
environment of its own, in the directory where you keep your controllers.
The [tutorial](../../docs/GETTING_STARTED.md) does this as part of setting
up a world; these are the same steps on their own. They need
[uv](https://docs.astral.sh/uv/).

In the Axium checkout, build the package. This writes one wheel file into
`dist/`:

```bash
uv build --package axium-client --wheel
```

```text
Successfully built dist/axium_client-0.1.0-py3-none-any.whl
```

In your controller directory, create an environment and install that
wheel. Replace `/path/to/axium` with the checkout's location:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python /path/to/axium/dist/axium_client-*.whl
```

```text
 + axium-client==0.1.0 (from file:///path/to/axium/dist/axium_client-0.1.0-py3-none-any.whl)
```

Every example below runs the client as `.venv/bin/axium` from that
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

Three options override the environment for one command:

| Option | Meaning | Default |
| --- | --- | --- |
| `--url URL` | Server address. Overrides `AXIUM_URL`. | `http://127.0.0.1:8000` |
| `--token-file PATH` | File holding the token. Overrides `AXIUM_TOKEN_FILE`. | none |
| `--timeout SECONDS` | How long to wait for an answer. | `30` |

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

The token can also be given directly in the `AXIUM_TOKEN` variable. A
token file, from the option or from `AXIUM_TOKEN_FILE`, is used in
preference to it, and if that file cannot be read the client stops instead
of trying the variable. There is no option for passing the token itself on
the command line, where other users of the machine could see it.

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
| `status` | The HTTP status the server answered with, or `null` if the failure happened before any answer. |
| `operation_id` | Only on a failed deployment: the ID the request used. |
| `entry_id` | Only on a failed `backlog create` or `update`: the note's ID. |

| Exit code | Meaning |
| --- | --- |
| 0 | Success. |
| 2 | The command line, the configuration or a local file was wrong. Nothing was sent. A mistyped command prints ordinary usage text, not JSON. |
| 3 | No usable answer came back: the server could not be reached, the request timed out, or the answer was not JSON. |
| 4 | The server answered with an error. |

When the server rejects a request, `message` is always `Server rejected
the request (HTTP nnn)`. The server never sends details, so the code is
all you get. In the example above `broken.py` has a syntax error, and the
answer does not say where. Check a controller locally before publishing
it:

```bash
python -m py_compile broken.py
```

```text
  File "broken.py", line 1
    def broken(:
               ^
SyntaxError: invalid syntax
```

Exit code 3 does not mean nothing happened. A request that timed out may
have reached the server and been carried out. The client sends each
request once, never retries by itself and does not follow redirects.
[Receipts and retries](../../docs/PLAYER.md#receipts-and-retries) says
what is safe to run again.

## Deployments

`install` and `replace` need `--memory-mode`:

- `--memory-mode reset` starts the controller with empty memory (`null`).
  Add `--memory-file FILE` to start it with the JSON value in that file
  instead, for example a file containing `{"built": 0}`.
- `--memory-mode retain` keeps the memory the entity's current controller
  has. It is valid only with `replace`. The client accepts `retain` with
  `install`, but the server rejects it with `invalid_request`.
  `--memory-file` cannot be combined with `retain`.

```bash
.venv/bin/axium deployments replace 1 \
  --identity my-factory --version 2 --memory-mode retain
```

```json
{"action": "replace", "committed_tick": 0, "entity_id": 1, "memory_mode": "retain", "operation_id": "49f22b2a631245789963f32af3e32284", "revision": 2, "software": {"identity": "my-factory", "version": "2"}}
```

Every deployment has an operation ID. The client makes a random one, as
above, unless you choose one with `--operation-id`. Running the identical
command again with the same ID returns the first receipt and does not
deploy twice, which is how to recover from a timeout. The same ID with a
different request is `operation_id_conflict`.

## Clock control

A new world starts paused. The `ops` commands move its clock:

```bash
.venv/bin/axium ops step
```

```json
{"committed_tick": 1, "error_code": null, "ready": true, "recovery_required": false, "state": "paused", "tick_in_progress": false, "tick_interval": 5.0}
```

- `ops step` runs exactly one tick and leaves the world paused. It works
  only on a paused world; on a running one it fails with
  `world_not_paused`. Each `step` is a new tick, so after a timeout check
  `ops status` before running it again.
- `ops resume` lets the world tick by itself, once per interval, until
  you pause it. It keeps ticking after the client exits.
- `ops pause` stops it again.
- `ops interval SECONDS` sets the time between ticks. The value is in
  seconds, from `0.01` to `86400` (one day), and may be fractional.
- `ops status` prints the same object without changing anything.
  [Controlling the clock](../../docs/PLAYER.md#controlling-the-clock)
  explains each field.

## Backlog

The backlog is a list of short notes kept with the world.

```bash
.venv/bin/axium backlog create --title 'Check return energy'
```

```json
{"created_tick": 5, "description": "", "entry_id": "c96d5eafcf024465b2dde661c5940ff7", "references": [], "status": "open", "title": "Check return energy", "updated_tick": 5}
```

Without `--entry-id` the client makes a random ID, which you need to read
from the output to refer to the note later. It is easier to choose one:

```bash
.venv/bin/axium backlog create --entry-id return-energy \
  --title 'Check return energy' \
  --description 'Unit 2 came home with 3 energy at tick 9' \
  --reference tick:9
.venv/bin/axium backlog show return-energy
.venv/bin/axium backlog close return-energy
.venv/bin/axium backlog list
```

`--description` and `--status` (`open` or `closed`) are optional.
`--reference` can be repeated; each one is a piece of free text.

Two things to know before editing notes:

- `backlog create --entry-id X` **overwrites** an existing note `X`
  without warning. `create` and `update` are the same operation; the only
  difference is that `create` can invent the ID.
- `backlog update` replaces the whole note. Any of `--description`,
  `--status` and `--reference` that you leave out goes back to its
  default: an empty description, `open` and no references. Updating a
  closed note without `--status closed` reopens it.

`backlog close` is the exception. It reads the note first and writes it
back unchanged apart from the status.

## Python SDK

The library has one class, `Client`, with a method for each command. The
methods return the same JSON the commands print, as dictionaries, and
raise `ClientError` on failure. The full method list is in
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

`load_config()` reads the same environment variables as the command, and
takes `url=`, `token_file=` and `timeout=` to override them.
`Client(url, token, timeout=30.0)` connects without touching the
environment. `ClientError` carries `code`, `message`, `status`, and
`operation_id` or `entry_id` where the command-line error would show
them; `error.as_dict()` returns the same object the command prints.
