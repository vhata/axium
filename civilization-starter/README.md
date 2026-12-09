# Starter civilization

This directory is a starting point for your own controller source. Copy it
somewhere outside the Axium code, install the `axium` client next to it,
and edit the files as you like. It is the directory
[Your first controller](../docs/GETTING_STARTED.md) has you copy, and that
tutorial is the place to begin.

| File | What it is |
| --- | --- |
| [`factory.py`](factory.py) | A controller for your home base. It manufactures units. |
| [`patrol.py`](patrol.py) | A controller for a newly built unit. It charges, then walks around the base. |
| [`workflow.py`](workflow.py) | A script that plays through a whole session using the client's Python library. |
| `.gitignore` | Keeps the client environment, token files and the script's output out of version control. |

The controllers use only the Python standard library and never import the
client. The server runs each one as a separate program, as described in
[How Axium works](../docs/CONCEPTS.md#controllers).

The gatherer that the starting unit runs is not in this directory. It
ships with the server, and you can read it at
[`examples/controllers/gather.py`](../examples/controllers/gather.py).

## Set up

Follow
[Terminal B: set up your workspace](../docs/GETTING_STARTED.md#terminal-b-set-up-your-workspace)
in the tutorial. It copies this directory, creates `.venv` with the client
in it, and sets `AXIUM_URL` and `AXIUM_TOKEN_FILE`. The commands below
assume that setup and are run from your copy of this directory.

## factory.py

Each tick the factory checks three things: its base holds at least 6
matter (the cost of one unit), its camera shows a free floor cell next to
the base, and it has built fewer units than `BUILD_LIMIT`. If all three
hold, it asks to manufacture a unit on that cell. It tries the cells in
the order east, south, west, north.

It counts the units it has built by reading `previous_outcomes` for
manufactures that succeeded, and keeps the count in its memory as `built`.
That is why the tutorial deploys the second version with `retain`: a
reset would set the count back to zero.

`BUILD_LIMIT` is `0` in the copy you get, so it builds nothing until you
change it.

## patrol.py

The patrol is written for a unit that has just been manufactured, which
starts with an empty battery. While its battery is empty it asks a charger
next to it to charge it, and keeps asking until the battery is full. Then
it walks, one cell per tick, around the floor cells that are on or next to
the home position, turning to a new direction after each move. It does not
go further from home than that.

It has to be told where home is. Give it starting memory of this shape
when you deploy it, with your base's position from `axium observe`:

```json
{"home": {"x": 1, "y": 7}}
```

A patrolling unit can get in the way of the gatherer, which shares the
cells next to the base. Sorting that out is a fair first problem to work
on.

## workflow.py

`workflow.py run` plays a complete session by script: it deploys the
factory, waits for matter, edits `factory.py`, deploys the new version,
installs the patrol on the unit that gets built, watches the gatherer walk
out of reach and confirms the server then refuses to change its
controller, and saves a note with `axium backlog`. It is useful as a
worked example of the Python library, and as a check that a server is
behaving.

It has two requirements, and it stops with an error if either is not met:

- **A fresh world at tick 0.** A world you have already stepped gives
  `RuntimeError: Use a fresh paused starter world for this reproducible
  demonstration`.
- **An unedited copy of this directory.** The script itself changes
  `BUILD_LIMIT` in `factory.py` from 0 to 1. If it is already 1 you get
  `RuntimeError: Begin with the supplied factory.py BUILD_LIMIT = 0`.

[Start over](../docs/GETTING_STARTED.md#start-over) in the tutorial gives
you both. Then:

```bash
.venv/bin/python workflow.py run
```

It takes a few seconds and prints a summary:

```json
{
  "backlog_entry_id": "fc89270e95114dc591dba505d8bf81af",
  "committed_tick": 87,
  "home_entity_id": 1,
  "new_entity_id": 4,
  "receipt_ids": [
    "8d0c526f79264c03b7faf180c4811869",
    "91eac5de998b4dbd946374ba1a34d27b",
    "8e3940c6e1ca4b3f94dc6565471111aa"
  ],
  "remote_target_rejected": true,
  "source_edit_preserved_published_v1": true,
  "v1_sha256": "5cd83c5a1a65e7bad3fc0bffcd7285e2766c5d51b095cd186db7a5628ddf2094",
  "v2_sha256": "61b4a746e3c3773526d0a3eae5124a4d2b3efa0a9256fa2e6f80c4d967b5b6e0"
}
```

Your IDs will differ. The script leaves the world paused and writes the
same summary to `workflow-state.json`. That file holds no secrets.

The second half checks that everything survived a server restart. Leave
the world paused, stop the server with Ctrl-C in its terminal, start it
again with the same `serve` command, and run:

```bash
.venv/bin/python workflow.py verify
```

```json
{
  "committed_tick": 87,
  "restart_continuity": "verified"
}
```

`verify` fails with an `AssertionError` if the world was resumed or
stepped after `run` finished.

Next: [Write your own controller](../docs/WRITING_CONTROLLERS.md).
