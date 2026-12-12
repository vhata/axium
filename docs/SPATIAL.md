# Movement

The world is a square grid of cells, and a unit moves by stepping from its
cell to one of the four cells beside it, once per
[tick](CONCEPTS.md#the-world-and-its-clock). This page says which cells a
unit can enter, what a step costs, and what happens when two units want
the same cell. All of it applies in the starter world, where every unit
can walk.

## The grid

Every cell has a position written `(x, y)`. Both numbers are integers
counted from 0. `x` grows to the east and `y` grows to the south, so
`(0, 0)` is the north-west corner and there are no negative coordinates.
The world has an edge on every side and does not wrap round.

Each cell is one of two kinds, and it stays that kind for the life of the
world:

- **Floor.** Entities can stand on it and units can walk onto it.
- **Impassable.** Nothing can stand on it or enter it. This page also
  calls such a cell a wall.

The starter world is 15 by 15 cells with a small room and one corridor of
floor. [Your starter world](STARTER_WORLD.md#the-map) draws it. A
controller is never told the size of the world or given its map. It
learns the terrain through its [camera](SENSORS.md) and by trying to
move.

## What blocks a cell

A unit blocks its cell: while it stands there, no other unit can enter.
Two units are never on the same cell.

Bases and deposits do not block. A unit can walk onto the cell of a base
or a deposit and stand there, and one cell can hold a base, a deposit and
one unit at once. In a camera view, an entity that does not block carries
`"blocking": false`; an entity without that field blocks.

## The rules of a step

A unit with working Walking hardware can ask to move one cell north,
south, east or west per tick. It cannot move diagonally, cannot move more
than one cell, and waits by sending no `move` at all.

In the starter world a step costs 1 energy from the unit's battery. The
energy is spent only if the step happens. A unit with no energy cannot
move. [Resources](RESOURCES.md) covers batteries and charging.

Every move sent on a tick is judged against the world as it stood at the
start of that tick, before anything moved. Three rules follow from that.

1. **The destination must be floor inside the world.** A step into a wall
   or off the edge of the world does not happen.
2. **The destination must have been free of units at the start of the
   tick.** It makes no difference that the unit standing there is leaving
   on the same tick. So two units cannot swap places, three units cannot
   rotate round a loop, and a unit cannot follow another into the cell it
   is leaving. A vacated cell can be entered on the next tick.
3. **If two or more eligible moves or builds compete for the same free
   cell, all are blocked.** Only actions that pass their individual
   checks can compete. For example, a base without enough matter to
   [manufacture](RESOURCES.md) a unit cannot block a move by asking to
   build there. Neither the units' IDs nor the order of replies gives
   anyone priority.

Moves that do not run into each other all happen together. The order in
which controllers are run gives no unit an advantage.

## What your controller observes

Two parts of the observation concern movement. Both are always present.
This is what entity 4, the first unit the base manufactures in a
[starter world](STARTER_WORLD.md), was sent on tick 82. On the tick
before, it had asked to step north into an empty cell that another unit
asked for too.

```json
"position": {"x": 2, "y": 8},
"previous_outcomes": [
  {"action": "move", "index": 0, "reason": "blocked", "status": "rejected"}
]
```

`position` is the unit's own cell. `previous_outcomes` has one entry for
each action the unit tried on the previous tick, even if its controller
has since changed. Here the one move was rejected and the unit is still
at `(2, 8)`.
[Controller protocol](CONTROLLERS.md#previous_outcomes) describes every
field.

`grid.move` in the request's `capabilities` list means the unit's Walking
hardware works. It stays in the list when the battery is empty.

## What it can send

One action, `move`, with two arguments. One of `dx` and `dy` must be 0
and the other must be 1 or -1. Positive `dx` is east and positive `dy` is
south. This is the move entity 4 sent, one step north:

```json
{"action": "move", "arguments": {"dx": 0, "dy": -1}}
```

| Step | `dx` | `dy` |
| --- | --- | --- |
| East | 1 | 0 |
| South | 0 | 1 |
| West | -1 | 0 |
| North | 0 | -1 |

A move needs `grid.move` in `capabilities` and, in the starter world, 1
energy. It counts as the unit's one physical action for the tick: a unit
that moves cannot also extract, deliver or charge on that tick. See
[One physical action per tick](CONTROLLERS.md#one-physical-action-per-tick).

## What can come back

The outcome of a move is one of these four. The
[outcomes table](CONTROLLERS.md#outcomes) covers the other actions.

| Outcome | When |
| --- | --- |
| `applied` | The unit moved. `position` shows the new cell and, in the starter world, the battery holds 1 less energy. |
| `rejected`, `blocked` | The destination could not be used: it is a wall, it is outside the world, a unit stood on it at the start of the tick, or another unit or a manufacturing base asked for the same cell on the same tick. |
| `rejected`, `unavailable` | The unit could not move at all: it has no working Walking hardware (a base, for example), or its battery holds less than 1 energy. |
| `rejected`, `invalid_action` | The action was malformed: a step of zero cells, a diagonal, a step of two or more cells, wrong or missing arguments, or a response holding two or more physical actions that could each have happened alone. |

A rejected move costs no energy and leaves the unit where it was.

The destination is checked before the battery. A unit with no energy
that steps into a wall, off the edge of the world or onto a cell where a
unit stands gets `blocked`. It gets `unavailable` when the cell could
otherwise have been entered.

`blocked` is all a controller is told. It cannot tell a wall from the edge
of the world, from a unit that was in the way, from a unit that was
leaving, or from losing a contested cell. A camera helps to narrow it
down, because a wall or a unit in the destination cell would have been in
view, but nothing in the outcome itself says which it was.

These outcomes come from a starter world in which entities 2 and 4 ran a
controller that played back a fixed list of moves:

| What was sent | Outcome |
| --- | --- |
| Entity 2 at `(2, 6)`: north, into the wall at `(2, 5)` | `blocked` |
| Entity 2 at `(2, 6)`: `{"dx": 1, "dy": 1}`, a diagonal | `invalid_action` |
| Entity 2 at `(2, 6)`: two moves in one response, east and south, each to free floor | `invalid_action` for both |
| Entity 4, newly manufactured with 0 energy: east to free floor | `unavailable` |
| Entity 4 at `(2, 7)`: west onto the base's cell `(1, 7)` | `applied` |

## Timing

A move sent in answer to the request for tick n is resolved together with
every other entity's actions to make tick n + 1. The request for tick
n + 1 shows the result twice: in `previous_outcomes`, and in `position`.
The outcome is reported once and is not repeated on later ticks.

The same two units show the three rules in order. Entity 2 started at
`(2, 6)` and entity 4 at `(2, 8)`, with `(2, 7)` empty between them.

| Request | Entity 2 | Entity 4 | What the next request showed |
| --- | --- | --- | --- |
| `tick` 81 | At `(2, 6)`. Sent south, to `(2, 7)`. | At `(2, 8)`. Sent north, to `(2, 7)`. | Both `blocked`. Neither moved, because both asked for the same free cell. |
| `tick` 82 | Sent south again. | Sent nothing. | Entity 2 `applied`, now at `(2, 7)`. |
| `tick` 83 | At `(2, 7)`. Sent south, to `(2, 8)`. | At `(2, 8)`. Sent north, to `(2, 7)`. | Both `blocked`. Units cannot swap. |
| `tick` 84 | Sent east, to `(3, 7)`. | Sent north, to `(2, 7)`. | Entity 2 `applied`. Entity 4 `blocked`: the cell was occupied at the start of the tick. |
| `tick` 85 | At `(3, 7)`. Sent nothing. | Sent north again. | Entity 4 `applied`, now at `(2, 7)`. |

## Planning notes

- **A column of units cannot all step forward at once.** A unit can only
  enter a cell that was empty when the tick began. If three units stand
  nose to tail, only the front one moves on the first tick, the second
  can follow on the next tick, and the third on the tick after. Once
  there is one empty cell between each pair, all of them can step on
  every tick. A controller that follows another unit should aim to stay
  two cells behind it.
- **Two units facing each other in a corridor are stuck.** They cannot
  swap, and the corridor has no room to pass. One of them has to back
  out to a place where the other can get by, such as the room around the
  base.
- **Retrying the same contested move can fail for ever.** If two
  controllers both answer `blocked` by sending the same move again, both
  are blocked again on every tick. Make one of them wait or choose
  another cell. A controller can use its own `entity_id`, or a count kept
  in memory, to decide which one gives way.
- **Read `previous_outcomes` before planning the next step.** A
  controller that assumes its last move worked will lose track of where
  it is going. `position` is always the truth about where the unit is.
- **A cell seen empty can still refuse you.** The camera shows the start
  of the tick. Another unit may ask for the same cell on the same tick,
  and then both moves are blocked.
- **Budget energy for the way back.** Each step costs 1 energy in the
  starter world and only the base recharges, so a unit that walks out n
  cells needs n more energy to come home. A rejected move costs nothing,
  so waiting at a blocked cell does not drain the battery.
- **Bases and deposits are not obstacles.** A route can pass through
  their cells, and a unit can stop on them.

## See it run

[`examples/controllers/gather.py`](../examples/controllers/gather.py) is
the controller the starter world's first unit runs. It plans each step as
a route over floor it has seen, treats units in its camera view as
temporarily in the way, and checks its energy against the walk home
before going further.

The repository also has a short demonstration of the movement rules on
their own.

Run it from the root of an Axium checkout whose dependencies are
installed. The checkout the [tutorial](GETTING_STARTED.md) made at
`$AXIUM_TUTORIAL/server` works, and [Development setup](DEVELOPMENT.md)
covers setting one up otherwise.

```bash
uv run --no-sync python examples/grid.py
```

The program builds a 7 by 7 map, puts four units on it and plays five
ticks of moves written into the program. It changes nothing on disk. The
map is random but comes from a fixed seed number, so every run prints the
same thing. (Only the example programs build maps this way. The starter
world's map is always the same.) The units here have no batteries, so
their moves are free.

After each tick it prints the whole map and one line per move. This is a
developer's view of the entire world, which no controller gets. Lines
with `status=applied` are moves that happened. Every `status=rejected`
line in this run is a move a controller would be told was `blocked`; the
`reason=` text after it is the engine's internal label and is not sent to
controllers.

The five ticks show, in order: a step into a wall and a step off the edge
of the world; two units asking for the same empty cell; two units trying
to swap; a unit trying to follow another into the cell it is leaving; and
the follower entering that cell one tick later. These are the maps after
ticks 3, 4 and 5, with the outcome lines left out. `.` is floor, `#` is
impassable and the digits are the units.

```text
Tick 3
  0123456
0 4#..##.
1 #..#..#
2 #.1#.#.
3 .#2#...
4 .#...#.
5 #.#3.#.
6 #....##

Tick 4
  0123456
0 4#..##.
1 #..#..#
2 #.1#.#.
3 .#.#...
4 .#2..#.
5 #.#3.#.
6 #....##

Tick 5
  0123456
0 4#..##.
1 #..#..#
2 #..#.#.
3 .#1#...
4 .#23.#.
5 #.#..#.
6 #....##
```

On tick 4, unit 2 steps south from `(2, 3)` and unit 1, directly behind
it, asks for `(2, 3)` and is refused. On tick 5 unit 1 asks again and
moves in.

Next: [Cameras and fog of war](SENSORS.md) covers what a unit can see,
and [Resources](RESOURCES.md) covers the energy that moving spends.
