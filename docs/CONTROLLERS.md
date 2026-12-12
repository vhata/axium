# Controller protocol

This page is the reference for what a controller receives each tick and
what it may send back. It describes protocol version 5, the only version
the server speaks. To learn by building one, start with
[Write your own controller](WRITING_CONTROLLERS.md) and come back here to
look things up. [How Axium works](CONCEPTS.md) defines the terms used
below.

## How a controller is run

A controller is one Python file deployed to one entity. On every tick the
server starts it as a new process, writes one JSON request to its
standard input, closes that input, and reads one JSON response from its
standard output. The process must then exit with status 0.

The server runs the file with its own Python 3.12 interpreter:

```text
<server python> -I -S <your file>
```

`-I` is Python's isolated mode and `-S` skips site-packages. Together
they mean:

- Python skips the usual installed packages and leaves the controller's
  directory off the import path. Write a single file using the standard
  library.
- The controller cannot rely on `PYTHONPATH` to find modules.

The server supplies only `PATH` in the environment and starts each run
in a fresh temporary directory. It tries to delete that directory when
the process exits. Files written elsewhere can persist. Use
[memory](#memory) to carry state between runs.

The server does not sandbox controllers. See
[Trust and safety](CONCEPTS.md#trust-and-safety) before publishing code
you did not write.

### Limits

| Limit | Value |
| --- | --- |
| Time for the whole exchange, including starting Python | 1 second |
| Request size | 1,048,576 bytes (1 MiB) |
| Standard output | 1,048,576 bytes (1 MiB) |
| Standard error | 65,536 bytes (64 KiB) |

### When a run fails

If any of the following happens, the entity does nothing on that tick,
its memory stays as it was before the tick, and its next request has an
empty `previous_outcomes`. Other entities are not affected, and the
controller is started again as usual on the next tick.

| Cause | Typical reason |
| --- | --- |
| The process exits with a status other than 0 | An uncaught exception. A valid response printed before the crash is discarded. |
| The exchange takes longer than 1 second | A slow loop, or a controller that never exits. |
| Standard output is not exactly one valid response | A stray `print`, invalid JSON, a missing or unknown field, or a `protocol_version` other than 5. |
| Standard output or standard error exceeds its size limit | A very large memory value, or a lot of logging. |
| An action is too deeply nested for the server to save | A value inside `actions` is deeper than level 62 of the response. The server needs two more levels to store the proposal. |
| The server cannot remove the working directory | A child process left running and writing files. |
| The request would exceed its size limit | Memory has grown too large. The controller is not started at all. See [Memory](#memory). |

## The request

This is a request the starter world's unit received, captured from a real
run. Entity 2 is the unit, entity 1 is the home base and entity 3 is the
matter deposit. On the previous tick the unit extracted one matter from
the deposit. The request is complete except for `memory.cells` and
`memory.visited`, which the example controller had filled with 44 and 11
entries and which are cut to two each here. Keys arrive sorted
alphabetically.

```json
{
  "capabilities": [
    "grid.camera",
    "grid.move",
    "resource.charge",
    "resource.deliver",
    "resource.extract"
  ],
  "entity_id": 2,
  "memory": {
    "cells": [
      {"position": {"x": 1, "y": 5}, "traversable": false},
      {"position": {"x": 2, "y": 5}, "traversable": false}
    ],
    "deposits": [{"amount": 30, "entity_id": 3, "position": {"x": 12, "y": 7}}],
    "home": {"entity_id": 1, "position": {"x": 1, "y": 7}},
    "mode": "gather",
    "policy": "safe",
    "version": 1,
    "visited": [{"x": 1, "y": 7}, {"x": 2, "y": 7}]
  },
  "observation": {
    "battery": {"capacity": 24, "charge": 13},
    "camera": {
      "cells": [
        {"position": {"x": 11, "y": 6}, "traversable": false},
        {"position": {"x": 9, "y": 7}, "traversable": true},
        {"position": {"x": 10, "y": 7}, "traversable": true},
        {"position": {"x": 11, "y": 7}, "traversable": true},
        {"position": {"x": 12, "y": 7}, "traversable": true},
        {"position": {"x": 13, "y": 7}, "traversable": false},
        {"position": {"x": 11, "y": 8}, "traversable": false}
      ],
      "entities": [
        {
          "blocking": false,
          "entity_id": 3,
          "position": {"x": 12, "y": 7},
          "services": ["deposit"]
        }
      ],
      "range": 2
    },
    "cargo": {"amount": 1, "capacity": 4},
    "hardware": [
      {"component": "battery", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "cargo", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "extractor", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "position", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "structure", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "walking", "functional": true, "integrity": 1, "maximum": 1}
    ],
    "nearby": [
      {"deposit": {"amount": 29}, "entity_id": 3, "position": {"x": 12, "y": 7}}
    ],
    "position": {"x": 11, "y": 7},
    "previous_outcomes": [
      {"action": "extract", "index": 0, "reason": null, "status": "applied"}
    ]
  },
  "protocol_version": 5,
  "tick": 12
}
```

All six top-level fields are always present.

| Field | Contents |
| --- | --- |
| `protocol_version` | Always the integer `5`. |
| `tick` | The world's current tick, the last one completed. Actions sent now take effect in the next tick. |
| `entity_id` | The ID of the entity this controller is deployed to. |
| `observation` | What the entity knows right now. See [Observation](#observation). |
| `capabilities` | What the entity's working hardware allows, as a sorted list of strings. See [Capabilities](#capabilities). |
| `memory` | The deployment's [memory](#memory), updated after each successful run. |

A request never contains the size of the world, a map, entities out of
view, or anything about another entity's memory or controller.
[What a controller can know](CONCEPTS.md#what-a-controller-can-know)
explains why.

## Observation

`position` and `previous_outcomes` are always present. Every other key
appears only while the entity has the working hardware that provides it,
and is absent otherwise. Check for a key before reading it.

Several entries on this page say "within one step". That means in the
same cell, or in one of the four cells that share an edge with it.
Diagonal cells do not count.

| Key | Contents | Present when | In the starter world |
| --- | --- | --- | --- |
| [`position`](#position) | The entity's own cell. | Always. | Yes: base and unit |
| [`previous_outcomes`](#previous_outcomes) | Results of this entity's actions on the previous tick. | Always. Empty if there were none. | Yes: base and unit |
| [`camera`](#camera) | Terrain and entities in view. | `grid.camera` is in `capabilities`. | Yes: base and unit |
| [`battery`](#battery) | Own charge and capacity. | `resource.charge` is in `capabilities`. | Yes: unit |
| [`cargo`](#cargo) | Matter carried and carrying capacity. | `resource.deliver` is in `capabilities`. | Yes: unit |
| [`storage`](#storage) | Matter in the entity's own store. | The entity has working storage. | Yes: base |
| [`nearby`](#nearby) | Entities within one step that the entity can interact with. | At least one such entity exists. | Yes: unit, when within one step of the base or the deposit |
| [`hardware`](#hardware) | Condition of each installed component. | The entity has any components, which every entity does. | Yes: base and unit |
| [`radio`](#radio) | Radio range and messages arriving this tick. | `radio.transmit` is in `capabilities`. | No |
| [`weapon`](#weapon) | Range, damage and energy cost of the entity's weapon. | `combat.attack` is in `capabilities`. | No |

Radios, weapons, recovery tools and repair tools are not installed on
anything in the starter world. Everything about them is collected in
[Hardware not in the starter world](#hardware-not-in-the-starter-world),
and the sections before it cover only what a starter-world controller can
meet.

### position

```json
"position": {"x": 11, "y": 7}
```

The cell the entity occupies. `x` and `y` are integers counted from 0.
Several entities can share a cell. The value is `null` for an entity that
has no place in the world, which does not occur in the starter world.
[Movement](SPATIAL.md) describes the grid.

### previous_outcomes

There is one entry per action the entity proposed on the previous tick,
in the order sent. Replacing its controller between ticks preserves
those results, even if you reset the memory. A new controller can see
results for actions it never sent. Check which actions you recorded in
memory before matching results to your own plans.

This unit sent five actions in one response, chosen so that the list
shows `applied` and each of the three rejection reasons.

```json
"previous_outcomes": [
  {"action": "dance", "index": 0, "reason": "invalid_action", "status": "rejected"},
  {"action": "move", "index": 1, "reason": "invalid_action", "status": "rejected"},
  {"action": "extract", "index": 2, "reason": "unavailable", "status": "rejected"},
  {"action": "move", "index": 3, "reason": "blocked", "status": "rejected"},
  {"action": "move", "index": 4, "reason": null, "status": "applied"}
]
```

The five were an action name that does not exist, a move of two cells, an
`extract` aimed at a deposit far out of reach, a move into a wall and a
move onto open floor.

| Field | Contents |
| --- | --- |
| `index` | Position of the action in the previous response's `actions` list, starting at 0. |
| `action` | The action name that was sent. |
| `status` | `applied` or `rejected`. |
| `reason` | `null` when applied. Otherwise `blocked`, `unavailable` or `invalid_action`. See [Outcomes](#outcomes). |

Outcomes are reported once. The list is empty at tick 0, after a tick on
which the controller sent no actions, and after a tick on which it
failed. It never includes another entity's actions.

### camera

```json
"camera": {
  "cells": [
    {"position": {"x": 11, "y": 6}, "traversable": false},
    {"position": {"x": 9, "y": 7}, "traversable": true},
    {"position": {"x": 10, "y": 7}, "traversable": true},
    {"position": {"x": 11, "y": 7}, "traversable": true},
    {"position": {"x": 12, "y": 7}, "traversable": true},
    {"position": {"x": 13, "y": 7}, "traversable": false},
    {"position": {"x": 11, "y": 8}, "traversable": false}
  ],
  "entities": [
    {
      "blocking": false,
      "entity_id": 3,
      "position": {"x": 12, "y": 7},
      "services": ["deposit"]
    }
  ],
  "range": 2
}
```

| Field | Contents |
| --- | --- |
| `range` | How far the camera reaches, in cells, along each axis. A range of 2 covers at most a 5 by 5 square centred on the entity. |
| `cells` | Every cell within range that the entity has a clear line of sight to, ordered by `y` and then `x`. `traversable` is `true` for floor and `false` for a cell that cannot be entered. The entity's own cell is included. |
| `entities` | Every other entity standing on a visible floor cell, ordered by ID. The entity itself is not listed. |

Walls block the view, so the example lists 7 cells where an open area
would give 25. A cell that is missing from `cells` is unknown. Do not
treat it as empty.

Each item in `entities` has these fields:

| Field | Contents |
| --- | --- |
| `entity_id`, `position` | Always present. |
| `blocking` | Present only as `false`, meaning other entities can enter its cell. When the field is absent the entity blocks movement into its cell. |
| `services` | Present when the entity offers something. A sorted list. In the starter world the values are `charging`, `deposit`, `manufacturing` and `storage`. |
| `hardware` | Present when the entity has any externally visible components. In the starter world those are `camera`, `structure` and `walking`. Same shape as own [`hardware`](#hardware). |

This is how the starter unit sees the home base:

```json
{
  "blocking": false,
  "entity_id": 1,
  "hardware": [
    {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
    {"component": "structure", "functional": true, "integrity": 4, "maximum": 4}
  ],
  "position": {"x": 1, "y": 7},
  "services": ["charging", "manufacturing", "storage"]
}
```

The camera never reports quantities such as how much matter a deposit
holds, and it does not say who owns an entity. The view is of this tick
only. To remember terrain or sightings, copy them into memory.
[Cameras and fog of war](SENSORS.md) has the visibility rules.

### battery

```json
"battery": {"capacity": 24, "charge": 13}
```

The entity's own energy. `charge` is between 0 and `capacity`. Moving and
extracting spend charge. See [Resources](RESOURCES.md).

### cargo

```json
"cargo": {"amount": 1, "capacity": 4}
```

Matter the entity is carrying, and the most it can carry.

### storage

```json
"storage": {"amount": 2, "capacity": 40}
```

Matter held in the entity's own store. In the starter world only the home
base has one. This key describes the entity's own storage. Another
entity's storage is visible only through [`nearby`](#nearby).

### nearby

Entities within one step. An entity is listed only if this entity's
working hardware can do something with it, and the key is absent when the
list would be empty. The list is ordered by ID and does not need a
camera.

The starter unit within one step of the home base, and of the deposit:

```json
"nearby": [
  {
    "charger": {"rate": 6},
    "entity_id": 1,
    "position": {"x": 1, "y": 7},
    "storage": {"amount": 0, "capacity": 40}
  }
]
```

```json
"nearby": [
  {"deposit": {"amount": 29}, "entity_id": 3, "position": {"x": 12, "y": 7}}
]
```

Each item has `entity_id`, `position` and at least one of these:

| Field | Contents | Needs in `capabilities` |
| --- | --- | --- |
| `deposit` | `{"amount": n}`: matter left in a deposit. | `resource.extract` |
| `storage` | `{"amount": n, "capacity": m}`: the other entity's store. | `resource.deliver` |
| `charger` | `{"rate": n}`: energy gained per `charge` action. | `resource.charge` |

### hardware

One entry for each component installed on the entity, sorted by
component name. This is the starter home base:

```json
"hardware": [
  {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "charger", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "fabricator", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "nonblocking", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "position", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "protection", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "storage", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "structure", "functional": true, "integrity": 4, "maximum": 4}
]
```

| Field | Contents |
| --- | --- |
| `component` | In the starter world, one of `battery`, `camera`, `cargo`, `charger`, `extractor`, `fabricator`, `nonblocking`, `position`, `protection`, `storage`, `structure`, `walking`. |
| `integrity` | Remaining condition, from 0 to `maximum`. |
| `maximum` | Condition when undamaged. |
| `functional` | `true` while `integrity` is above 0. |

Nothing in the starter world can cause damage, so every entry there stays
functional.

## Capabilities

`capabilities` lists what the entity's working hardware allows on this
tick. Sending an action without its capability gets the outcome
`unavailable`.

| Capability | Hardware | Allows | Adds to the observation |
| --- | --- | --- | --- |
| `grid.move` | Walking | `move` | |
| `grid.camera` | Camera | | `camera` |
| `resource.charge` | Battery | `charge` | `battery` |
| `resource.deliver` | Cargo | `deliver` | `cargo` |
| `resource.extract` | Extractor | `extract` | |
| `resource.manufacture` | Fabricator | `manufacture` | |

In the starter world the unit has `grid.camera`, `grid.move`,
`resource.charge`, `resource.deliver` and `resource.extract`. The home
base has `grid.camera` and `resource.manufacture`.

A capability says the hardware works. It does not say an action will
succeed: the entity may still lack energy, matter or a target in reach.

## The response

A response from the starter world's home base controller, captured on the
tick its store first held enough matter to build a unit:

```json
{
  "actions": [{"action": "manufacture", "arguments": {"dx": 0, "dy": 1}}],
  "memory": {"built": 0, "limit": 1},
  "protocol_version": 5
}
```

| Field | Required | Contents |
| --- | --- | --- |
| `protocol_version` | Yes | The integer `5`. |
| `actions` | Yes | A list of actions, which may be empty. Each is `{"action": name, "arguments": {...}}` with exactly those two keys. |
| `memory` | Yes | Any JSON value. It replaces the previous memory completely. See [Memory](#memory). |
| `diagnostics` | No | A list of strings. See [Diagnostics](#diagnostics). |

Any other top-level key, or any other key inside an action, makes the
whole response invalid and the run [fails](#when-a-run-fails). Whitespace
and a trailing newline around the object are fine.

### One physical action per tick

An entity can carry out one physical action per tick. Every action a
starter-world entity can take is physical. The one action that is exempt
is the radio's [`transmit`](#radio-and-combat-actions).

If a response contains two or more physical actions that would each have
been allowed if sent alone, all of them are rejected with
`invalid_action` and the entity does nothing. Two moves in one response
leave the entity where it is.

Actions that would have been rejected anyway do not count toward the
limit. A response holding a move into a wall and a move onto open floor
gets `blocked` for the first and `applied` for the second. Do not rely on
this to try alternatives, because a response in which both turn out to be
possible loses both.

### Actions

Argument objects must contain exactly the keys listed. A missing key, an
extra key or a value of the wrong type gets `invalid_action`. Integers
must be JSON integers, not `1.0` and not `true`.

| Action | Arguments | Needs | What it does |
| --- | --- | --- | --- |
| `move` | `dx`, `dy`: integers, one of them 0 and the other 1 or -1 | `grid.move` | Steps one cell. Costs 1 charge. |
| `extract` | `target`: ID of a deposit within one step | `resource.extract` | Moves 1 matter from the deposit into cargo. Costs 2 charge. |
| `deliver` | `target`: ID of an entity with storage within one step; `amount`: integer of 1 or more | `resource.deliver` | Moves `amount` matter from cargo into the target's store. |
| `charge` | `target`: ID of a charger within one step | `resource.charge` | Adds the charger's `rate` to the battery, up to its capacity. |
| `manufacture` | `dx`, `dy`: as for `move` | `resource.manufacture` | Spends 6 matter from the entity's own storage and creates a new unit in the cell one step away in that direction. |

The IDs to use are the ones `nearby` and `camera` report. Positive `dx`
is toward larger `x` and positive `dy` is toward larger `y`.

The actions as the starter controllers sent them in the captured run:

```json
{"action": "move", "arguments": {"dx": 1, "dy": 0}}
{"action": "extract", "arguments": {"target": 3}}
{"action": "deliver", "arguments": {"amount": 2, "target": 1}}
{"action": "charge", "arguments": {"target": 1}}
{"action": "manufacture", "arguments": {"dx": 0, "dy": 1}}
```

Two details:

- A unit made by `manufacture` has no controller and does nothing until
  one is deployed to it. See
  [Publishing and deploying](#publishing-and-deploying).
- The acting entity is always the one the controller is deployed to. An
  action cannot name a different actor.

The world-rule pages give the full conditions and costs:
[Movement](SPATIAL.md) and [Resources](RESOURCES.md).

### Timing

Every controller with a deployment is given a request describing the same
moment, tick n, before any action takes effect. The server then resolves
all the actions together to produce tick n + 1. The order in which
controllers run gives none of them an advantage.

| Request | What the starter unit saw and did |
| --- | --- |
| `tick` 11 | Cargo 0, deposit at 30. Sent `extract`. |
| `tick` 12 | `previous_outcomes` reports the `extract` as `applied`. Cargo 1, deposit at 29. |

So the result of an action sent in the request for tick n is visible in
the request for tick n + 1, both in `previous_outcomes` and in the rest
of the observation, and `previous_outcomes` does not repeat it after
that.

## Outcomes

Each entry in [`previous_outcomes`](#previous_outcomes) has `status`
`applied` with `reason` `null`, or `status` `rejected` with one of three
reasons.

| `status` | `reason` | Meaning |
| --- | --- | --- |
| `applied` | `null` | The action took effect. |
| `rejected` | `blocked` | A `move` or `manufacture` could not use the destination cell. It is outside the world, it is not floor, an entity that blocks movement stood there at the start of the tick, or another entity tried to enter or build in the same cell on the same tick. When two entities contend for a cell, both are blocked. |
| `rejected` | `unavailable` | The entity could not do this now. The hardware is missing or broken, the target is not within reach or is the wrong kind of entity, there is not enough charge, matter, cargo space or storage space, the battery is already full, or more entities asked for a resource on this tick than it could supply. |
| `rejected` | `invalid_action` | The action itself was wrong: an unknown action name, wrong argument keys or types, a `move` that is not exactly one step, an `amount` below 1, or more than [one physical action](#one-physical-action-per-tick) in the response. |

The reason is deliberately coarse. A controller cannot tell a wall from
an occupied cell from a lost race, and an action aimed at something it
cannot see gets the same `unavailable` whether or not the target exists.

A rejected action does not make the run fail. The response's memory is
still saved.

## Memory

Memory is one JSON value per deployed controller. The server sends it in
each request and replaces it with the `memory` from each valid response.

- It starts as `null` unless you supply an initial value or
  [retain the old memory](PLAYER.md#memory-reset-or-retain) on replacement.
- The response's value replaces the old one whole. To keep something,
  send it back.
- It is saved whenever the response is valid, even if every action in it
  is rejected.
- If the run [fails](#when-a-run-fails), the previous value is kept.
- It belongs to one entity. Two entities running the same controller have
  separate memories.
- It is discarded if the entity is destroyed.
- No player command reads it.

There is no separate size limit for memory, but it travels inside the
request and the response, and each of those is limited to 1,048,576
bytes. A response that is too large fails, and the old memory is kept.

**Warning.** A memory value can fit in a response and still be too large
for the next request, because the request also carries the observation.
The server skips the controller for that tick and keeps the old memory.
A smaller observation on the next tick can make the request fit again.
For example, the skipped controller has no action outcomes to report.

If the request stays too large, the controller cannot run to shrink its
memory. You can [deploy again](PLAYER.md#where-you-can-deploy) with a
reset only while the entity is in reach of the home base. Keep memory
far below the limit. Cap lists such as visited cells or received messages.

## Diagnostics

A response may include `diagnostics`, a list of strings, and a controller
may write to standard error. Neither affects the game. This response from
the starter unit's controller carries one message (`memory` is omitted
here):

```json
{
  "actions": [{"action": "move", "arguments": {"dx": -1, "dy": 0}}],
  "diagnostics": ["Returning to home charging reach."],
  "protocol_version": 5
}
```

The server stores both, along with the reason for any failed run, but no
player command can read them yet. For now the way to find out why a
controller misbehaves is to run it yourself against a saved request. See
[Debugging](WRITING_CONTROLLERS.md#debugging).

Never print debugging text to standard output. Anything there besides the
one response object makes the run fail.

## JSON rules

The response must be UTF-8 JSON that satisfies these rules, and the
request is guaranteed to satisfy them:

- Integers lie between -9007199254740991 and 9007199254740991.
- Numbers are finite. `NaN` and `Infinity` are not allowed.
- No object has the same key twice.
- Values are nested at most 64 levels deep, counting the top-level object
  as level 0.
- A boolean is not accepted where an integer is required.

These apply to `memory` as well.

## Hardware not in the starter world

The rules also implement radios, weapons, recovery tools and repair
tools. Nothing in the starter world carries them, so a starter-world
controller never sees the keys, capabilities and actions in this
section. They are documented here because the protocol already includes
them. The examples were captured from the radio and combat example
programs in the repository's `examples/` directory, where entity IDs and
positions differ from the starter world's. [Radio](COMMUNICATIONS.md)
and [Damage and repair](COMBAT.md) have the rules.

### Radio and combat capabilities

| Capability | Hardware | Allows | Adds to the observation |
| --- | --- | --- | --- |
| `radio.transmit` | Radio | `transmit` | `radio` |
| `combat.attack` | Weapon | `attack` | `weapon` |
| `combat.recover` | Recovery tool | `recover` | |
| `combat.repair` | Repair tool | `repair` | |

### radio

An observation key, present when `radio.transmit` is in `capabilities`.

```json
"radio": {
  "messages": [
    {
      "payload": {
        "acknowledged_report": null,
        "instruction": "gather",
        "kind": "heartbeat"
      },
      "sender": 1,
      "sent_tick": 0
    }
  ],
  "range": 3
}
```

| Field | Contents |
| --- | --- |
| `range` | The radio's reach in cells along each axis. |
| `messages` | Messages addressed to this entity that arrive on this tick. Empty when there are none. |
| `messages[].sender` | ID of the entity that sent the message. At most one message per sender arrives on a tick. |
| `messages[].sent_tick` | The tick on which it was sent, always two less than the request's `tick`. |
| `messages[].payload` | The JSON value the sender supplied. |

The example was received in a request with `tick` 2. A message appears in
one request only. A controller that needs it later has to copy it into
memory.

### weapon

An observation key, present when `combat.attack` is in `capabilities`.

```json
"weapon": {"damage": 1, "energy_cost": 2, "range": 2}
```

The entity's own weapon: how far it reaches in cells along each axis,
how much integrity one hit removes, and the charge each attack spends.

### Additions to camera, nearby and hardware

**In `camera`.** An entity's `services` list can also contain `recovery`,
which marks wreckage whether or not it still holds matter, and `repair`. Its
`hardware` list covers the five externally visible components: `camera`,
`radio`, `structure`, `walking` and `weapon`. This is how a unit in the
combat example sees another unit:

```json
{
  "entity_id": 3,
  "hardware": [
    {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
    {"component": "radio", "functional": true, "integrity": 1, "maximum": 1},
    {"component": "structure", "functional": true, "integrity": 2, "maximum": 2},
    {"component": "walking", "functional": true, "integrity": 1, "maximum": 1},
    {"component": "weapon", "functional": true, "integrity": 1, "maximum": 1}
  ],
  "position": {"x": 5, "y": 3}
}
```

**In `nearby`.** An item can carry two more fields:

| Field | Contents | Needs in `capabilities` |
| --- | --- | --- |
| `recovery` | `{"amount": n}`: matter left in wreckage. | `combat.recover` and `resource.deliver` |
| `repair` | `{"hardware": [...]}`: condition of the other entity's five externally visible components. | `combat.repair`, and own working storage |

A unit within one step of wreckage, and a base with a repair tool within
one step of a damaged unit:

```json
"nearby": [
  {"entity_id": 3, "position": {"x": 5, "y": 3}, "recovery": {"amount": 2}}
]
```

```json
"nearby": [
  {
    "entity_id": 2,
    "position": {"x": 1, "y": 4},
    "repair": {
      "hardware": [
        {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
        {"component": "radio", "functional": false, "integrity": 0, "maximum": 1},
        {"component": "structure", "functional": true, "integrity": 3, "maximum": 3},
        {"component": "walking", "functional": true, "integrity": 1, "maximum": 1},
        {"component": "weapon", "functional": true, "integrity": 1, "maximum": 1}
      ]
    }
  }
]
```

**In own `hardware`.** The `component` value can also be `deposit`,
`radio`, `recovery`, `repair`, `weapon` or `wreckage`. Damage lowers
`integrity` and repair raises it. A component at integrity 0 stays in the
list with `functional: false`, but its capability and its observation key
disappear until it is repaired. In the combat example this unit's radio
has been shot out, so `radio.transmit` is missing from its `capabilities`
and its request has no `radio` key (the list is cut to three entries
here):

```json
"hardware": [
  {"component": "position", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "radio", "functional": false, "integrity": 0, "maximum": 1},
  {"component": "recovery", "functional": true, "integrity": 1, "maximum": 1}
]
```

### Radio and combat actions

| Action | Arguments | Needs | What it does |
| --- | --- | --- | --- |
| `transmit` | `recipient`: entity ID; `payload`: any JSON value | `radio.transmit` | Sends the payload by radio. |
| `attack` | `target`: ID of an entity in the camera view; `component`: one of `camera`, `radio`, `structure`, `walking`, `weapon` | `combat.attack` | Damages that component. Costs the weapon's `energy_cost` in charge. The attacker's own camera must be working and must show the target. |
| `recover` | `target`: ID of wreckage within one step; `amount`: integer of 1 or more | `combat.recover`, and cargo, which shows as `resource.deliver` | Moves `amount` matter from the wreckage into cargo. |
| `repair` | `target`: own ID or the ID of an entity within one step; `component`: as for `attack` | `combat.repair` | Spends 1 matter from the entity's own storage and restores 1 integrity. |

As sent in the captured runs:

```json
{"action": "transmit", "arguments": {"payload": {"acknowledged_report": 0, "instruction": "gather", "kind": "heartbeat"}, "recipient": 2}}
{"action": "attack", "arguments": {"component": "weapon", "target": 3}}
{"action": "recover", "arguments": {"amount": 2, "target": 3}}
{"action": "repair", "arguments": {"component": "radio", "target": 2}}
```

`attack`, `recover` and `repair` are physical actions and count toward
the limit of [one per tick](#one-physical-action-per-tick). `transmit`
does not. It has its own limit of one per tick, applied the same way,
and can be sent alongside one physical action.

About `transmit`:

- The payload may be at most 1,024 bytes when written as compact JSON,
  and nested at most 8 levels deep. A larger payload gets the outcome
  `invalid_action`.
- `applied` means the message was sent. A message to a recipient that is
  out of range, has no working radio or does not exist is lost, and the
  sender is not told.
- A message sent in the request for tick n appears in the recipient's
  request for tick n + 2.

## Publishing and deploying

A controller reaches an entity in two steps. You publish the file to the
server under a name and version, then deploy that version to your home
base or to a unit within one step of it, choosing whether the entity's
memory is reset or retained.
[Player commands and API](PLAYER.md#publishing-controllers) is the
reference for both steps, for
[where you can deploy](PLAYER.md#where-you-can-deploy) and for the
[memory modes](PLAYER.md#memory-reset-or-retain).
[What exists today](STATUS.md) lists the current limits.
