# Write your own controller

This page starts from an empty file and ends with a controller of your own
running on a unit. It also shows how to test a controller on your own
machine before you deploy it, which matters because the server tells you
very little about a controller that goes wrong.

It continues from [Your first controller](GETTING_STARTED.md). You need
that tutorial's world, with the server running, the world paused, and
entity 4 sitting next to your base. Commands run from
`$AXIUM_TUTORIAL/civilization` in Terminal B.

## What a controller is given

Once per tick the server runs your file as a new process and writes one
JSON request to its standard input. This is a real request, the one the
starting unit's controller received on tick 12 while standing next to the
deposit. Three long parts have been cut down: the list of camera cells,
the list of hardware and the memory.

```json
{
  "protocol_version": 5,
  "tick": 12,
  "entity_id": 2,
  "observation": {
    "position": {"x": 11, "y": 7},
    "battery": {"capacity": 24, "charge": 13},
    "cargo": {"amount": 1, "capacity": 4},
    "camera": {
      "range": 2,
      "cells": [
        {"position": {"x": 11, "y": 6}, "traversable": false},
        {"position": {"x": 9, "y": 7}, "traversable": true}
      ],
      "entities": [
        {"entity_id": 3, "position": {"x": 12, "y": 7},
         "blocking": false, "services": ["deposit"]}
      ]
    },
    "nearby": [
      {"entity_id": 3, "position": {"x": 12, "y": 7},
       "deposit": {"amount": 29}}
    ],
    "hardware": [
      {"component": "battery", "functional": true, "integrity": 1, "maximum": 1}
    ],
    "previous_outcomes": [
      {"action": "extract", "index": 0, "reason": null, "status": "applied"}
    ]
  },
  "capabilities": ["grid.camera", "grid.move", "resource.charge",
                   "resource.deliver", "resource.extract"],
  "memory": {"policy": "safe", "mode": "gather"}
}
```

| Field | What it tells the controller |
| --- | --- |
| `tick` | The world's current tick, the last one completed. Actions sent now take effect in the next tick. |
| `entity_id` | Which entity this controller is running on. |
| `observation.position` | Where the entity is. `x` grows to the east and `y` to the south. |
| `observation.battery` | Energy left and the most the battery holds. |
| `observation.cargo` | Matter being carried and the most the unit can carry. |
| `observation.camera` | Terrain (`cells`) and other entities (`entities`) within `range` cells. A cell that is not `traversable` cannot be walked on. An entity that is `blocking` occupies its cell. `services` says what an entity offers, such as `deposit` or `charging`. |
| `observation.nearby` | Entities on this one's cell or one of the four cells beside it (diagonals do not count) that it can interact with, and the detail needed to do so: a deposit's remaining matter, a base's storage and charger. |
| `observation.hardware` | The components installed on this entity and whether each still works. The real list has one entry per component. |
| `observation.previous_outcomes` | Results of this entity's actions on the previous tick, even if a different controller sent them. |
| `capabilities` | What this entity's hardware lets it do. |
| `memory` | The initial or retained value for this deployment, updated after each successful run. |

A base's request has `storage` where a unit's has `battery` and `cargo`.
Fields only appear when the entity has the hardware for them.
[Controller protocol](CONTROLLERS.md) lists every field and when it is
present.

## What it sends back

The controller prints one JSON object to standard output and exits:

```json
{"protocol_version": 5,
 "actions": [{"action": "move", "arguments": {"dx": -1, "dy": 0}}],
 "memory": {"heading": "west"}}
```

`actions` is what the entity should try to do this tick. In the starter
world these are the actions available:

| Action | Arguments | What it does | Needs capability |
| --- | --- | --- | --- |
| `move` | `dx`, `dy`: one of them 1 or -1, the other 0 | Walk one cell. Costs 1 energy. | `grid.move` |
| `extract` | `target`: a deposit's entity ID | Take 1 matter from a deposit on or next to the unit. Costs 2 energy. | `resource.extract` |
| `deliver` | `target`: the base's entity ID; `amount` | Put carried matter into a base on or next to the unit. | `resource.deliver` |
| `charge` | `target`: the base's entity ID | Take up to 6 energy from a base on or next to the unit. | `resource.charge` |
| `manufacture` | `dx`, `dy`: the cell next to the base for the new unit | Build a unit for 6 matter. Only a base can do this. | `resource.manufacture` |

An entity gets one of these per tick. Send an empty list to do nothing.

An action is a request and can fail. The result arrives in
`previous_outcomes` on the next tick. `status` is `applied` if it
happened and `rejected` if it did not, and a rejected outcome carries a
`reason`:

| Reason | Meaning |
| --- | --- |
| `blocked` | Something was in the way, such as a wall or another unit. |
| `unavailable` | The entity could not do it just then: not enough energy, nothing in reach, no room. |
| `invalid_action` | The action or its arguments made no sense for this entity. |

Use `memory` to carry data between runs. It can be any JSON value.
Replacing a controller can reset the memory while leaving the entity's
[previous outcomes](CONTROLLERS.md#previous_outcomes) in place.

## A first controller

This controller walks its unit three cells east and back again, and tops
up the battery whenever it is back where it started. Save it as
`pacer.py` in your `civilization/` directory:

```python
import json
import sys

request = json.load(sys.stdin)
observation = request["observation"]
x = observation["position"]["x"]
battery = observation["battery"]

# We deploy with a reset and no initial memory, so the first value is null.
memory = request["memory"] or {"start_x": x, "direction": 1}

# Turn round after three cells, or if the last move did not happen.
outcomes = observation["previous_outcomes"]
blocked = any(o["action"] == "move" and o["status"] != "applied" for o in outcomes)
if blocked or x >= memory["start_x"] + 3:
    memory["direction"] = -1
if x <= memory["start_x"]:
    memory["direction"] = 1

# At the starting cell, top up from the base before setting out again.
charger = next((c for c in observation.get("nearby", []) if "charger" in c), None)
if x == memory["start_x"] and charger and battery["charge"] < battery["capacity"]:
    actions = [{"action": "charge", "arguments": {"target": charger["entity_id"]}}]
elif blocked and x == memory["start_x"]:
    actions = []  # Something is in the way at the start. Wait a tick for it to pass.
else:
    actions = [{"action": "move", "arguments": {"dx": memory["direction"], "dy": 0}}]

print(json.dumps({"protocol_version": 5, "actions": actions, "memory": memory}))
```

Four things in it are worth copying into anything you write:

- **It uses memory for anything it needs next tick.** The starting
  position and current direction live in `memory`, because the program
  itself starts from nothing each tick.
- **It reads outcomes.** A controller is not told the shape of the map.
  This one learns it has hit a wall when its last move comes back
  rejected.
- **It finds things by what they offer.** It does not assume the base is
  entity 1. It looks in `nearby` for anything with a `charger`.
- **It gives way.** When two otherwise valid moves compete for the same
  cell on the same tick, both moves are rejected. Two controllers that each retry straight
  away will reject each other for ever, and neither unit moves again. This
  one waits a tick when it is blocked on its way out, which lets the
  gatherer through.

## Test it before you deploy

You can run a controller yourself, because it is only a program that reads
JSON and prints JSON. Check [Trust and safety](CONCEPTS.md#trust-and-safety)
before running someone else's code. A local test runs with your own file
permissions and in your current directory.

Save this as `request.json`. This test unit has no camera, so the request
omits both `grid.camera` and the camera view. It is two cells from where
it started and its last move was blocked.

```json
{"protocol_version": 5,
 "tick": 80,
 "entity_id": 4,
 "observation": {
   "position": {"x": 3, "y": 8},
   "battery": {"charge": 22, "capacity": 24},
   "cargo": {"amount": 0, "capacity": 4},
   "nearby": [],
   "previous_outcomes": [
     {"action": "move", "index": 0, "reason": "blocked", "status": "rejected"}
   ]
 },
 "capabilities": ["grid.move", "resource.charge",
                  "resource.deliver", "resource.extract"],
 "memory": {"start_x": 1, "direction": 1}}
```

Run the controller on it the way the server does. The `-I -S` flags stop
Python from loading installed packages, so an import that would fail on
the server fails here too:

```bash
.venv/bin/python -I -S pacer.py < request.json
```

```json
{"protocol_version": 5, "actions": [{"action": "move", "arguments": {"dx": -1, "dy": 0}}], "memory": {"start_x": 1, "direction": -1}}
```

The unit turns west, which is right. Change the request and run it again
to try other situations: put the unit at `"x": 1` with a base in `nearby`
and a low battery, and it should ask to charge.

Keep a few request files next to each controller and run them after every
edit. If the program prints a Python traceback here, it would have failed
on the server too, and there you would not have seen the traceback.

For a controller that runs on your base you do not need to write the
request by hand. `.venv/bin/axium observe` returns the base's real `observation` and
`capabilities`, so this builds a request from the live world:

```bash
.venv/bin/axium observe | .venv/bin/python -c '
import json, sys
seen = json.load(sys.stdin)
print(json.dumps({"protocol_version": 5, "tick": seen["tick"],
                  "entity_id": seen["home_entity_id"],
                  "observation": seen["observation"],
                  "capabilities": seen["capabilities"], "memory": None}))
' > home-request.json
.venv/bin/python -I -S factory.py < home-request.json
```

The one thing it cannot include is the base controller's current memory,
which the server does not show you. Put in whatever memory you want to
test with.

## Deploy it

Publish the controller and put it on entity 4 in place of the patrol:

```bash
.venv/bin/axium software publish pacer.py \
  --identity pacer --version 1 --memory-schema pacer-v1
.venv/bin/axium deployments replace 4 \
  --identity pacer --version 1 --memory-mode reset
```

If the second command fails with `deployment_target_unavailable`, entity 4
is not on or next to the base at this moment. Run
`.venv/bin/axium targets`, step once, and try again when it is listed.

Then step the world and watch entity 4's position in the base's camera:

```bash
.venv/bin/axium ops step
.venv/bin/axium observe | .venv/bin/python -m json.tool
```

Repeat those two commands. The unit's `x` goes up for a few ticks, comes
back down, stays put for a tick or more while it charges or waits for the
gatherer to pass, and goes up again. If the unit started in the room rather than in the corridor it only
gets two cells before the wall turns it round. The base's camera reaches
2 cells, so a unit in the corridor disappears from `observe` for a tick or
more at the far end of its walk.

If the pacer's route is the corridor, it shares cells with the gatherer
and the two get in each other's way. Matter arrives more slowly while
that goes on. A controller that never gave way could stop deliveries
altogether. If yours does, replace it, or take it off the unit with
`.venv/bin/axium deployments remove 4`, while the unit is at the base.

## Limits a controller runs under

- **One second.** A controller that has not answered within a second is
  stopped.
- **Standard library only.** It is a single file, run without any
  installed packages.
- **Temporary working directory.** The server tries to remove this
  directory after each run. Files written elsewhere can persist. The
  process has the server user's permissions.
- **One JSON object on standard output.** Anything else printed there,
  such as a stray `print` for debugging, makes the response invalid. Print
  debugging text to standard error instead.
- **Keep memory small.** Memory comes back inside the next request, and
  requests have a size limit.

When a controller breaks any of these, crashes, or prints something that
is not a valid response, its entity does nothing that tick and its memory
stays as it was. The world carries on.
[Controller protocol](CONTROLLERS.md) has the exact limits.

## Debugging

You cannot yet read what a deployed controller printed to standard error,
or the reason it failed. The server keeps going and reports nothing, so a
controller that crashes on every tick looks the same as one that has
decided to stand still. Finding out which takes some work.

What you can see:

- **Where units near the base are.** `.venv/bin/axium targets` and the
  camera in `.venv/bin/axium observe` show positions. Pause the world, step one tick at a
  time, and compare.
- **What your base's own actions did.** `previous_outcomes` in `axium
  observe` belongs to the base's controller. An empty list after a tick
  means the base asked for nothing, or its controller failed.
- **Which controller an entity is running.** `.venv/bin/axium targets` shows the
  name and version, which catches the case where you published a fix and
  forgot to deploy it.

What to do when a unit is not behaving:

1. Write a request file for the situation it is in and run the controller
   on it locally, as in
   [Test it before you deploy](#test-it-before-you-deploy). Most failures
   show up as a traceback straight away.
2. Check the usual causes: an exception on a field that is missing in some
   situations (`nearby` is empty away from everything, and a base has no
   `battery`), memory that is `null` on the first run, a `print` left in
   for debugging, or an import of a package that is not in the standard
   library.
3. Check the syntax before publishing. A file that is not valid Python is
   rejected with `invalid_artifact` and no line number. `.venv/bin/python
   -m py_compile pacer.py` shows the error.
4. Remember what you cannot see. A unit beyond the base's camera is
   invisible to you, and its controller's memory is never shown. If you
   need to know what a unit did out there, have its controller behave
   differently when it gets home, in a way the base's camera will show.

A unit whose controller is broken can only be fixed while it is on or next
to the base. Test the trip home before you send a unit away.

Next: [Controller protocol](CONTROLLERS.md) is the full reference for
requests and responses. [Your starter world](STARTER_WORLD.md) has the map
and the numbers.
