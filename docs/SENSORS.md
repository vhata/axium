# Cameras and fog of war

A camera is hardware that shows an entity the terrain and the other
entities close to it. Everything out of a camera's view is hidden from
the controller, which is what "fog of war" means here. A controller
knows the world only as far as its own entity can see, plus whatever it
chose to remember. In the starter world your base and every unit have a
camera that reaches 2 cells.

## What a camera sees

A camera works on its own. There is no action to look, looking costs no
energy, and a unit with an empty battery still sees. On every tick the
controller's request carries a fresh view of the world as it stood at the
start of that tick.

**Range.** A camera has a `range`, a whole number of cells. A cell is in
range when it is at most `range` cells away along x and at most `range`
cells away along y. That makes the area a square centred on the entity,
with the diagonals included. A range of 2 covers up to 5 by 5 cells, 25
in all, counting the entity's own cell.

**Line of sight.** A cell in range is seen only if a straight line from
the middle of the camera's cell to the middle of that cell crosses
nothing but floor on the way. Walls ([impassable cells](SPATIAL.md#the-grid))
stop the line. The wall that stops it is seen, and whatever lies behind
it is hidden. Where the line passes exactly through the corner between
four cells, as it does on a diagonal, the two cells on either side of
that corner must both be floor. A camera cannot look diagonally past the
corner of a wall.

**Entities.** The camera reports every other entity standing on a cell it
can see, including one that shares the camera's own cell. Entities do not
hide anything. A unit standing in a corridor does not stop the camera
seeing the cells and units beyond it.

**What is left out.** A cell that is out of range, behind a wall or
beyond the edge of the world does not appear in the view at all. There is
no placeholder for it, and nothing says which of the three reasons
applies. The view never includes the size of the world.

**What a camera does not show.** It gives no quantities. It shows that an
entity is a deposit, but the matter left in it is reported only to a unit
on or next to the deposit, in a different part of the observation. The
same goes for a base's storage. See [Resources](RESOURCES.md). A camera
also says nothing about who owns an entity, which controller it runs or
what is in its memory.

### The game keeps no map for you

A camera view is the present and nothing else. The server does not
record what an entity has seen before, and a cell the entity saw last
tick is gone from the next view if it is no longer in sight. A controller
that wants a map has to build one. It copies the cells it wants to keep
into its memory and sends that memory back each tick.
[Write your own controller](WRITING_CONTROLLERS.md#what-it-sends-back)
shows how memory is returned, and
[Controller protocol](CONTROLLERS.md#memory) has its rules and limits.

What a controller remembers is its own copy. Terrain never changes, so a
remembered wall is still a wall. A remembered unit is only where it was
when it was last seen.

## What your controller observes

A working camera adds a `camera` key to the observation and `grid.camera`
to `capabilities`. This is the base's view in a new starter world before
the first tick, as printed by `.venv/bin/axium observe`. The base is
entity 1 at
`(1, 7)` and the first unit, entity 2, is standing on the same cell.

```json
"camera": {
  "cells": [
    {"position": {"x": 1, "y": 5}, "traversable": false},
    {"position": {"x": 2, "y": 5}, "traversable": false},
    {"position": {"x": 1, "y": 6}, "traversable": true},
    {"position": {"x": 2, "y": 6}, "traversable": true},
    {"position": {"x": 3, "y": 6}, "traversable": true},
    {"position": {"x": 0, "y": 7}, "traversable": false},
    {"position": {"x": 1, "y": 7}, "traversable": true},
    {"position": {"x": 2, "y": 7}, "traversable": true},
    {"position": {"x": 3, "y": 7}, "traversable": true},
    {"position": {"x": 1, "y": 8}, "traversable": true},
    {"position": {"x": 2, "y": 8}, "traversable": true},
    {"position": {"x": 3, "y": 8}, "traversable": true},
    {"position": {"x": 1, "y": 9}, "traversable": false},
    {"position": {"x": 2, "y": 9}, "traversable": false}
  ],
  "entities": [
    {
      "entity_id": 2,
      "hardware": [
        {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
        {"component": "structure", "functional": true, "integrity": 1, "maximum": 1},
        {"component": "walking", "functional": true, "integrity": 1, "maximum": 1}
      ],
      "position": {"x": 1, "y": 7}
    }
  ],
  "range": 2
}
```

`range` is this camera's own range. `cells` lists each visible cell with
`traversable` set to `true` for floor and `false` for a wall, ordered by
`y` and then `x`. `entities` lists the other entities in view, ordered by
ID. The entity that owns the camera is not in the list.

Drawn as a map, the 14 cells look like this. `B` is the base, `.` is
floor, `#` is a wall, and a blank is a cell in range that the view does
not mention.

```text
      x  0  1  2  3
y = 5       #  #
y = 6       .  .  .
y = 7    #  B  .  .
y = 8       .  .  .
y = 9       #  #
```

With range 2 the square runs from x = -1 to x = 3 and from y = 5 to
y = 9. The column at x = -1 is off the edge of the world, which leaves 20
cells, and 6 of those are missing. `(0, 6)`, `(0, 8)`, `(3, 5)` and
`(3, 9)` lie on diagonals from the base, and each is hidden because a
wall sits beside a corner the line would pass through. `(0, 5)` and
`(0, 9)` are behind the walls at `(0, 6)` and `(0, 8)`. The view does
not mark the edge. The column at x = -1 is left out in the same way as
the other missing cells. The controller can still work out why it is
missing from its own `position`, because coordinates start at 0.

Each item in `entities` has these fields.

| Field | Contents |
| --- | --- |
| `entity_id` | The entity's ID. Use it as the `target` of an action. |
| `position` | The cell it stands on. |
| `blocking` | Present only as `false`, on an entity that does not [block movement](SPATIAL.md#what-blocks-a-cell). When the field is absent, the entity blocks its cell. |
| `services` | Present when the entity offers something: in the starter world `charging`, `deposit`, `manufacturing` or `storage`. A sorted list. |
| `hardware` | Present when the entity has any of the components that can be seen from outside: `camera`, `radio`, `structure`, `walking` and `weapon`. Each entry gives the component's condition. |

This is the `entities` list a unit received later in the same world,
standing at `(2, 7)` with the base to its west and a second unit, entity
4, to its south:

```json
"entities": [
  {
    "blocking": false,
    "entity_id": 1,
    "hardware": [
      {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "structure", "functional": true, "integrity": 4, "maximum": 4}
    ],
    "position": {"x": 1, "y": 7},
    "services": ["charging", "manufacturing", "storage"]
  },
  {
    "entity_id": 4,
    "hardware": [
      {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
      {"component": "structure", "functional": true, "integrity": 3, "maximum": 3},
      {"component": "walking", "functional": true, "integrity": 1, "maximum": 1}
    ],
    "position": {"x": 2, "y": 8}
  }
]
```

The base does not block and offers three services. Entity 4 has no
`blocking` field, so it blocks its cell, and no `services`. Its
`walking` entry is how a controller can tell a unit from a fixed object.
The starter world's deposit has none of the five visible components, so
it appears with `services` and no `hardware`. `integrity` and `maximum`
matter only where something can cause damage, which nothing in the
starter world can; [Damage and repair](COMBAT.md) explains them.

[Controller protocol](CONTROLLERS.md#camera) is the field-by-field
reference.

### Entity IDs can be guessed

IDs are handed out in the order entities are created: 1, 2, 3 and so on.
An ID therefore hints at when an entity was created, and a controller can
name an ID it has never seen. Doing so gains little. An action aimed at
an entity that is out of reach gets `unavailable` whether or not that
entity exists.

## What it can send

Nothing. A camera has no action and no cost. A controller uses the view
to choose its other actions, for example a [move](SPATIAL.md) toward
floor it has not visited or an `extract` aimed at a deposit's
`entity_id`.

## What can come back

A camera produces no outcomes, and having one does not add detail to
other outcomes. A rejected move is still reported as `blocked` and no
more, whether or not the unit could see what was in the way.

If an entity has no working camera, its observation has no `camera` key
and its `capabilities` have no `grid.camera`. The starter world's base
and units have cameras. The deposit has none. Nothing there can break a
camera.

## Timing

Every controller is shown the same moment, the start of the tick, before
any action on that tick takes effect. So the view can be out of date by
the time the controller's own action is resolved. A unit seen two cells
away may step next to you, and a cell seen empty may be asked for by
another unit on the same tick. The result of your own move shows up in
the next request, with a view from the new position.

## Planning notes

- **A missing cell is unknown.** Do not treat it as floor, and do not
  treat it as a wall. The example controllers only route through cells
  they have seen to be floor.
- **Check for the `camera` key before reading it.** It is absent when
  the camera does not work.
- **Coordinates start at 0.** A cell with a negative `x` or `y` cannot
  exist, so a controller whose own `position` has `x` = 1 knows why the
  column at x = -1 is missing, though the view does not say so. That
  works for the west and north edges only. It cannot know where the east
  and south edges are without walking toward them.
- **Remember terrain, and treat remembered units as stale.** Walls and
  floor never change. A unit seen last tick may have moved, so route
  around units that are in view now and forget them once they are out of
  sight.
- **Memory has a size limit.** A controller that stores every cell it
  has seen sends that list back on every tick. Read the warning under
  [Memory](CONTROLLERS.md#memory) before storing anything that grows
  without bound.
- **To learn an amount, go there.** The camera tells a unit where a
  deposit is. How much matter it holds is known only on or next to it.
- **Your own view is the base's camera.** As a player you see the world
  through your base, which reaches 2 cells. A unit that walks 3 cells
  away disappears from `.venv/bin/axium observe` until it comes back.

## See it run

Two example controllers use a camera.

[`examples/controllers/gather.py`](../examples/controllers/gather.py) is
the controller on the starter world's first unit. It keeps the terrain
its camera has shown in memory, explores until a deposit comes into view,
and from then on walks between the deposit and the base over the floor it
remembers.

[`examples/controllers/explore.py`](../examples/controllers/explore.py)
does only the exploring. Each tick it adds the cells in view to a map in
its memory and marks its own cell as visited. It then searches the floor
it knows for the nearest cell it has not stood on and takes one step
toward it, going back through visited cells when that is the way round a
wall. It never steps into a cell it has not seen. A unit in view is
avoided for that tick and is not written into the map. When no unvisited
floor can be reached it stops moving. Without a camera it stays where it
is.

A demonstration program shows `explore.py` at work.

Run it from the root of an Axium checkout whose dependencies are
installed. The checkout the [tutorial](GETTING_STARTED.md) made at
`$AXIUM_TUTORIAL/server` works, and [Development setup](DEVELOPMENT.md)
covers setting one up otherwise.

```bash
uv run --no-sync python -m examples.exploration_grid
```

The program changes nothing on disk. It starts a real controller process
for every tick, so it takes ten to fifteen seconds. It builds three small
random maps, each from a fixed seed number so that every run is the same,
and runs one unit on each for 64 ticks. It does this once with
`explore.py` and a camera of range 2, and twice without a camera for
comparison. It prints a table of how far each unit got,
then three pictures from the camera run on the first map. The first
picture is the whole map, which only the program can see. The other two
are what the controller had on its last tick: the cells its camera
showed at that moment, and the map it had built in its memory.

```text
CONTROLLER currently visible terrain: . floor, # wall, ? unknown, @ self
extent x=0..3, y=0..3
...#
?...
#@..
?#?.
CONTROLLER remembered terrain after that invocation (own memory only):
extent x=0..8, y=0..8
...#..???
.....#?#?
#@....#.#
.#....#..
.........
#.##.....
#.......#
#...#..#?
...#....#
```

The unit is at `@`. Its camera shows 13 cells at that moment, and its
memory holds 75 of the map's 81 cells, pieced together from 64 such
views. The `?` cells are ones no view ever included.

The set-up, the table and what the numbers mean are in the
[exploration experiment record](records/experiments/EXPLORATION.md).

Next: [Resources](RESOURCES.md) covers what a unit learns when it is next
to a deposit or a base.
