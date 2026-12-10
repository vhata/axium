# Your starter world

Every new world is created from the same scenario, called `starter-v1`.
This page describes what is in it: the map, your base, your first unit,
the deposit, and the numbers that decide how fast things happen. Read it
when you want to plan a controller.
[Your first controller](GETTING_STARTED.md) walks through the same world
step by step.

A controller in the game cannot see any of this in advance. It has to
discover the corridor and the deposit through its camera, as the example
gatherer does. This page is for you, the player.

## The map

The world is a 15 by 15 grid. Positions are written `(x, y)`, with `x`
growing to the east and `y` growing to the south. Most cells are
impassable. The floor is a room three cells square around your base, and a
corridor one cell wide running east from it to the deposit.

```text
      x  0  1  2  3  4  5  6  7  8  9 10 11 12 13
y = 6    #  .  .  .  #  #  #  #  #  #  #  #  #  #
y = 7    #  B  .  .  .  .  .  .  .  .  .  .  D  #
y = 8    #  .  .  .  #  #  #  #  #  #  #  #  #  #
```

`B` is the base at `(1, 7)`, `D` is the deposit at `(12, 7)`, `.` is floor
and `#` is impassable. Every cell not shown is impassable too.

The corridor is the only route, and two units cannot share a cell, so a
second unit that wanders into it can hold up the first.

## What starts in it

Entity IDs are handed out in order of creation, so they are the same in
every fresh starter world.

| ID | What | Where | Controller it starts with |
| --- | --- | --- | --- |
| 1 | Your home base | `(1, 7)` | `starter-manufacture` version 3 |
| 2 | Your first unit | `(1, 7)`, on the base | `starter-gather` version 3 |
| 3 | A deposit of 30 matter | `(12, 7)` | None. It is not yours and does nothing |

The next entity created gets ID 4. In practice that is the first unit your
base manufactures.

The base and the deposit do not block movement. A unit can stand on the
same cell as either of them.

On this page "next to" means one of the four cells that share an edge
with a cell. Diagonal cells do not count.

### The base

- Stores up to 40 matter, and starts with none.
- Has a camera that sees 2 cells around it. This is the only view of the
  world you get as a player.
- Recharges a unit on or next to it by 6 energy each time the unit asks.
- Manufactures a new unit for 6 matter, placing it on a free floor cell
  next to itself.
- Cannot move, and cannot be attacked.

### Units

The starting unit and every unit the base manufactures have the same
hardware.

| Hardware | What it gives the unit |
| --- | --- |
| Walking | Move one cell north, south, east or west per tick, for 1 energy |
| Camera | See terrain and entities within 2 cells |
| Battery | Hold up to 24 energy |
| Cargo | Carry up to 4 matter |
| Extractor | Take 1 matter from a deposit on or next to its cell, for 2 energy |

Each unit's observation also lists a `structure` entry under `hardware`:
1 out of 1 for the starting unit, 3 out of 3 for a manufactured one, and
4 out of 4 for the base. Structure is how much damage an entity can take.
Nothing in this world can deal damage, so the difference has no effect
here. [Damage and repair](COMBAT.md) explains it.

The starting unit begins with a full battery. A newly manufactured unit
begins with an empty one, so the first thing its controller has to do is
ask the base to charge it. Four charges fill it.

A unit with no energy cannot move or extract. It can still charge if it is
on or next to the base. Away from the base, nothing can recharge it.

### The deposit

The deposit holds 30 matter and never refills. Manufacturing a unit costs
6, so the whole deposit is worth five units if every bit of it gets home.

## The two example controllers

Both are ordinary controllers, published and deployed the same way yours
will be. You can replace either one.

**`starter-gather`** runs on the starting unit. It explores floor it has
not seen, remembers what its camera shows, and walks to the deposit when
it finds one. It works out the energy it needs to walk home and keeps 2 in
reserve, so it turns back before its battery gets too low. At the base it
delivers its cargo and recharges before setting out again. Its source is
[`examples/controllers/gather.py`](../examples/controllers/gather.py).

With these numbers each trip brings home 2 matter. The first delivery
arrives on tick 23, and after that one arrives every 25 ticks.
The walk is 9 or 10 cells each way, which leaves the battery enough for
only two extractions.

**`starter-manufacture`** runs on the base. Once the base holds 6 matter
it manufactures one unit, then stops for good because it was deployed with
a limit of one. Its source is
[`examples/controllers/manufacture.py`](../examples/controllers/manufacture.py).

Left alone, the world goes like this: the third delivery arrives on tick
73, the base builds entity 4 on the next tick, and entity 4 sits next to
the base with an empty battery and no controller. The gatherer keeps
making trips until the deposit is empty.

## Which rules apply here

The starter world uses these parts of the rules:

- [Movement](SPATIAL.md): cells, blocking and what happens when two units
  want the same cell.
- [Cameras](SENSORS.md): what a camera reports.
- [Resources](RESOURCES.md): energy, extracting, delivering, charging and
  manufacturing.

[Radio](COMMUNICATIONS.md) and [damage](COMBAT.md) are part of the game's
rules, but nothing in the starter world has a radio, a weapon or a repair
tool, and units cannot be built with them yet. Your controllers will not
receive radio messages or take damage here.

## Things to try

- Replace the base's controller with one that keeps building units, and
  give each new unit something to do.
- Write a gatherer that brings home 3 matter per trip. The example keeps
  2 energy in reserve; a full battery covers nine cells out, three
  extractions and nine cells back with nothing to spare.
- Empty the deposit without leaving a unit stranded in the corridor.

Next: [Write your own controller](WRITING_CONTROLLERS.md).
