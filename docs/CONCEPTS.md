# How Axium works

This page explains the ideas the rest of the documentation relies on. Read
it once before [Your first controller](GETTING_STARTED.md).

## The world and its clock

A **world** is a grid of cells. Some cells are floor that can be walked on
and the rest are impassable. Everything that exists in the world is an
**entity** with a numeric ID: your home base, a resource deposit, and your
**units**, which are the entities you own that can move around.

Time moves in **ticks**. On each tick the server works out what every
entity does, applies the results and saves the new state. A running world
ticks every five seconds by default.

A new world starts **paused**. While it is paused you can advance it one
tick at a time, which is how the tutorial works. Once you resume it, it
keeps ticking whether or not you are connected.

## Your home base and your units

You start with a **home base**, one unit and a deposit of **matter**
some distance away. The base stores matter and can manufacture new units
from it. A unit standing on or next to the base can deliver matter to it
and recharge its battery from it.

What an entity can do depends on the **hardware** installed on it. The
starting unit can walk, see two cells around itself with its camera,
carry a little matter and extract matter from a deposit. Moving and
extracting use **energy** from the unit's battery. A unit whose battery
runs out away from the base is stranded, and nothing can rescue it yet.

## Controllers

None of this happens by itself. Each entity acts only when a
**controller** tells it to. A controller is a single Python file attached
to one entity. The home base has one too.

Once per tick, the server starts the controller as a fresh process and
writes one JSON request to its standard input. Trimmed, a request looks
like this:

```json
{"protocol_version": 5,
 "tick": 12,
 "entity_id": 2,
 "observation": {
   "position": {"x": 4, "y": 7},
   "previous_outcomes": [{"action": "move", "status": "applied"}]
 },
 "capabilities": ["grid.move", "resource.extract"],
 "memory": {"heading": "east"}}
```

The **observation** is what the entity knows right now. A real one also
carries the battery level, cargo and camera view. `capabilities` lists
what the entity's hardware allows. `protocol_version` identifies the
request format, which is currently version 5.

The controller prints one JSON response and exits:

```json
{"protocol_version": 5,
 "actions": [{"action": "move", "arguments": {"dx": 1, "dy": 0}}],
 "memory": {"heading": "east"}}
```

**Actions** are what the entity should try to do this tick. An entity can
take one physical action per tick, such as a move or an extraction.
Actions are requests: a move into a wall fails, and the controller finds
out from `previous_outcomes` in its next request.

Because the program exits every tick, anything it wants to remember goes
in **memory**, a JSON value it returns and receives back next time. Each
entity has its own memory.

A controller has one second to answer and may use only the Python standard
library. If it crashes, takes too long or prints something invalid, its
entity does nothing that tick and its memory is left as it was.

The starter world comes with two example controllers already deployed, one
on the base and one on the unit, so things happen as soon as the clock
moves. Playing means replacing them with your own.

## What a controller can know

A controller sees only what its own entity could know: its position, its
battery and cargo, and what its camera shows within a few cells. It does
not get a map of the world, a list of all units or the state of anything
out of view.

The same limit applies to you. About the world, you can read only what
your home base observes. If a unit is out of the base's sight, you do not
know where it is. A unit far from home has to decide for itself whether it
has enough energy to get back, and writing controllers that make such
decisions well is the game.

## Publishing and deploying

You keep your controller source files in a directory of your own, outside
the Axium code. Changing what an entity does takes two steps.

1. **Publish** a source file to the server under a name and a version,
   for example `my-gatherer` version `2`. A published version never
   changes; to fix a bug you publish version `3`.
2. **Deploy** a published version to an entity. You can only deploy to
   your home base, or to a unit that is on or directly next to it. A unit
   out in the field keeps running whatever it left with.

When you deploy over an existing controller you choose what happens to its
memory. **Reset** starts the new version with empty memory, or with a
value you supply. **Retain** keeps the old memory. Retain is allowed only
if both versions were published with the same **memory schema**, a label
you choose that means "these versions understand each other's memory".

```mermaid
flowchart LR
    write["Write or edit<br/>a controller"] --> publish["Publish<br/>name + version"]
    publish --> deploy["Deploy to a unit<br/>at home"]
    deploy --> run["Unit runs it<br/>every tick"]
    run --> observe["Observe from home"]
    observe --> write
```

Both ends of this loop happen at home. You deploy to a unit while it is
at the base and you learn what it did from what the base can see, so a
controller has to be right before its unit leaves.

## The server and the client

Two programs are involved.

- The **server** (`axium-server`) owns the world. It stores everything in
  a **data directory** on disk, runs the controllers and advances the
  clock. Whoever runs it is the **operator**.
- The **client** (`axium`) is a command-line tool and Python library that
  talks to the server over HTTP. The **player** uses it to observe,
  publish and deploy.

Today one person usually plays both roles on one machine, and a server
has one player. There are no accounts. The server creates one secret, the
**management token**, in its data directory, and the client needs that
token for everything.

## Trust and safety

The server runs controllers with the permissions of the user who started
it. Axium does not sandbox them. Anyone who holds the management token
can publish a controller, which means they can run code on the server's
machine.

So for now: run the server on your own computer, keep it bound to
`127.0.0.1`, keep the token private and only publish code you trust.

## Terms

| Term | Meaning |
| --- | --- |
| Action | Something a controller asks its entity to do this tick, such as `move` or `extract`. |
| Civilization | Your base, your units and the controllers you have written for them. |
| Controller | A single Python file that decides one entity's actions each tick. |
| Data directory | The folder where the server keeps a world: its database, token and published controllers. |
| Deploy | Attach a published controller version to an entity. |
| Entity | Anything in the world with an ID: a base, a unit, a deposit. |
| Hardware | The components installed on an entity, which determine what it can do and see. |
| Home base | Your starting entity. It stores matter, recharges units and manufactures new ones. |
| Management token | The single secret that authorizes the client to talk to the server. |
| Matter | The resource units gather from deposits. Manufacturing a unit costs matter. |
| Memory | A JSON value a controller returns each tick and receives back on the next. |
| Memory schema | A label given when publishing a controller, saying which memory format it understands. |
| Observation | The part of a controller's request that describes what its entity knows. |
| Operator | The person running the server. |
| Outcome | The result of an action, reported in the next tick's observation. |
| Player | The person writing controllers and using the client. |
| Publish | Store a controller source file on the server under a name and version. |
| Tick | One step of world time. |
| Unit | An entity you own that can move. |

Next: [Your first controller](GETTING_STARTED.md) walks through all of
this on a real world. [What exists today](STATUS.md) lists what is built
and what is planned.
