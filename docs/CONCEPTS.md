# How Axium works

Axium is a game you play by writing programs. A server runs a small world.
Units in that world are each driven by a Python program you supply. You
watch what your units do, change the programs and try again.

This page explains the ideas the rest of the documentation relies on. Read
it once before [Your first controller](GETTING_STARTED.md).

## The world and its clock

A **world** is a grid of cells. Some cells are floor that units can cross
and the rest are impassable. Everything that exists in the world is an
**entity** with a numeric ID: your home base, your units, a resource
deposit.

Time moves in **ticks**. On each tick the server asks every controlled
entity what it wants to do, works out the results and saves the new state.
By default a running world ticks every five seconds. A world can also be
**paused**, and while paused you can advance it one tick at a time, which
is how the tutorial works.

The world keeps ticking whether or not you are connected. Nothing in the
game waits for you.

## Your home base and your units

You start with a **home base** and one unit. The base stores matter,
charges units that stand next to it and can manufacture new units. Units
move around, gather matter from deposits and bring it back.

What an entity can do depends on the **hardware** installed on it. A unit
with legs can move, one with a camera can see nearby cells, one with an
extractor can mine a deposit. Hardware also uses **energy**: moving and
extracting drain a unit's battery, and a unit with an empty battery stays
where it is until something recharges it.

## Controllers

A **controller** is a Python program attached to one entity. Each tick the
server runs it once. The program reads a JSON **observation** from standard
input, and writes back the **actions** it wants to take:

```json
{"protocol_version": 5,
 "actions": [{"action": "move", "arguments": {"dx": 1, "dy": 0}}],
 "memory": {"heading": "east"}}
```

The program then exits. It does not stay running between ticks, so
anything it wants to remember goes in **memory**, a JSON value the server
hands back to it on the next tick. Each entity's controller has its own
memory.

Actions are requests. A move into a wall or an occupied cell fails, and
the controller finds out in its next observation, under
`previous_outcomes`.

## What a controller can know

A controller sees only what its own entity could plausibly know: its
position, its battery and cargo, what its camera shows within a few cells,
and any radio messages that reached it. It does not get a map of the
world, a list of all units or the state of anything out of view.

The same limit applies to you. Through the client you can read what your
home base observes, and nothing else. If a unit is out of sight of home,
you do not know where it is unless it tells you.

This is the point of the game. A unit far from home has to decide for
itself whether it has enough energy to get back.

## Publishing and deploying

Changing what a unit does takes two steps.

1. **Publish** a controller source file to the server under a name and a
   version, for example `my-gatherer` version `2`. A published version
   never changes; to fix a bug you publish version `3`.
2. **Deploy** a published version to a specific entity. A unit can only be
   re-programmed while it is within reach of your home base, so a unit in
   the field keeps running whatever it left with.

When you deploy you choose what happens to the unit's memory. **Reset**
starts the new controller with fresh memory. **Retain** keeps the old
memory, which is allowed only if both versions declare the same **memory
schema**, a label you choose that means "these versions understand each
other's memory".

```mermaid
flowchart LR
    write["Write or edit<br/>a controller"] --> publish["Publish<br/>name + version"]
    publish --> deploy["Deploy to a unit<br/>near home"]
    deploy --> run["Unit runs it<br/>every tick"]
    run --> observe["Observe from home"]
    observe --> write
```

## The server and the client

Two programs are involved.

- The **server** (`axium-server`) owns the world. It stores everything in
  a **data directory** on disk, runs the controllers and advances the
  clock. Whoever runs it is the **operator**.
- The **client** (`axium`) is a command-line tool and Python library that
  talks to the server over HTTP. The **player** uses it to observe,
  publish and deploy.

Today one person usually plays both roles on one machine. There are no
accounts. The server creates one secret, the **management token**, in its
data directory, and the client needs that token for everything.

## Trust and safety

Controllers are ordinary Python programs that the server runs with the
permissions of the user who started it. Axium does not sandbox them.
Anyone who holds the management token can publish a controller, which
means they can run code on the server's machine.

So for now: run the server on your own computer, keep it bound to
`127.0.0.1`, keep the token private and only publish code you trust.

## Terms

| Term | Meaning |
| --- | --- |
| Action | Something a controller asks its entity to do this tick, such as `move` or `extract`. |
| Controller | A Python program that decides one entity's actions each tick. |
| Data directory | The folder where the server keeps a world: its database, token and published controllers. |
| Deploy | Attach a published controller version to an entity. |
| Entity | Anything in the world with an ID: a base, a unit, a deposit. |
| Hardware | The components installed on an entity, which determine what it can do and see. |
| Home base | Your starting entity. It stores matter, charges units and manufactures new ones. |
| Management token | The single secret that authorizes the client to talk to the server. |
| Matter | The resource units gather from deposits. Manufacturing a unit costs matter. |
| Memory | A JSON value a controller returns each tick and receives back on the next. |
| Memory schema | A label on a published controller saying which memory format it understands. |
| Observation | The JSON a controller receives each tick describing what its entity knows. |
| Operator | The person running the server. |
| Outcome | The result of an action, reported in the next tick's observation. |
| Player | The person writing controllers and using the client. |
| Publish | Store a controller source file on the server under a name and version. |
| Tick | One step of world time. |

Next: [Your first controller](GETTING_STARTED.md) walks through all of
this on a real world. [What exists today](STATUS.md) lists what is built
and what is planned.
