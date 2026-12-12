# Resource expedition experiment record

This page records one comparison made with the example program
`examples/resource_grid.py`: the same gathering controller run twice on
the same map, once keeping an energy reserve for the walk home and once
ignoring it. It is evidence for the planning advice on
[Resources and manufacturing](../../RESOURCES.md), which explains the
rules themselves. This page is for maintainers and reviewers.

The numbers below were reproduced on December 10, 2026 with Python
3.12.12 on macOS. A fresh run starts controller processes that can miss
their deadlines even with the same seeds. [Replay](../../PERSISTENCE.md#authoritative-state-and-controller-continuation)
uses the same starting state, rules and recorded inputs.

## What was run

From the root of a development checkout, set up as in
[Development setup](../../DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.resource_grid
```

The program builds one world, runs it twice from identical starting
states, and prints a table, three maps and a line saying its checks
passed. It writes nothing to disk.

| Setting | Value |
| --- | --- |
| Scenario name printed by the program | `resource-expedition-v1` |
| Ruleset | `resource-v1`: movement, cameras, energy, matter and manufacturing, with no radio and no damage |
| Controller protocol | Version 5 |
| Simulation seed | 11. Nothing in these rules draws random numbers, so the seed does not affect the result |
| Map | A fixed 15 by 15 grid drawn by hand, with no terrain seed: a room three cells square around the base and a corridor one cell wide running east to the deposit |
| Base | Entity 1 at `(1, 7)`: storage 0 of 40, a charger with rate 6, a fabricator and a camera of range 2 |
| First unit | Entity 2, starting on the base's cell: battery 24 of 24, cargo 0 of 4, camera of range 2, an extractor |
| Deposit | Entity 3 at `(12, 7)`, holding 30 matter |
| Controllers | `examples/controllers/gather.py` on the unit and `examples/controllers/manufacture.py` on the base, both labelled version 3. The gatherer's memory layout is its version 1 |
| Length | 100 ticks per run |
| Runs | Two, one per policy. No repeats |

The map, base, unit and deposit are the same as the
[starter world's](../../STARTER_WORLD.md). The starter world runs a later
ruleset, `combat-v1`, in which units also carry a structure component.
That does not change any energy or matter rule, and the first 74 ticks of
a starter world produce the same deliveries and the same build as the
safe run here.

The two runs differ in one value. Each gatherer is started with memory
naming its home base and a `policy` of `safe` or `reckless`.

- **Safe.** Before each move away from home and before each extraction,
  the gatherer checks that its charge covers the shortest route it knows
  back to within one step of the base, at 1 energy per cell, plus a
  reserve of 2. If not, it turns back with whatever it is carrying.
- **Reckless.** The same controller with that check switched off. It
  fills its cargo and then starts for home.

Neither controller is given the map, the deposit's position or amount, or
any of the metrics below. Each starts knowing only the base's ID and
position.

One part of the program is not a game rule. After a tick in which the
base builds a unit, the program itself attaches a new copy of the
gatherer to that unit, with the same home and policy, so that the new
unit acts from the next tick. In the game a manufactured unit has no
controller until the player deploys one.

## Result

| Policy | Matter delivered | Energy spent | Deliveries | Rejected actions | Stranded units | Units built | Applied actions by built units |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Safe | 6 | 108 | 3 | 0 | 0 | 1 | 26 |
| Reckless | 0 | 25 | 0 | 0 | 1 | 0 | 0 |

The program prints these columns as `delivered`, `consumed`, `returns`,
`failed`, `stranded`, `manufactured` and `child_actions`.

## What each number means

All metrics are computed by the program from the world's event log. No
controller sees them.

- **Matter delivered** is the total `amount` of all applied `deliver`
  actions.
- **Energy spent** is the total cost of all applied `move` (1 each) and
  `extract` (2 each) actions, by every unit including one built during
  the run.
- **Deliveries** counts applied `deliver` actions. In this scenario each
  one ends a round trip, which is why the program calls them returns.
- **Rejected actions** counts actions with a `rejected` outcome, for any
  reason, by any entity.
- **Stranded units** counts units that, at the end of the run, have a
  battery at 0 and are more than one step from every charger. A unit at 0
  beside the base is not counted, because it can still charge. The count
  is taken once, at tick 100, and does not predict later deadlocks.
- **Units built** counts applied `manufacture` actions.
- **Applied actions by built units** counts applied actions of any kind
  whose actor was built during the run.

## How the numbers arise

**Safe run.** The gatherer delivered 2 matter on each of ticks 23, 48 and
73. A trip yields 2 because the walk is 9 cells each way from the cell
where it charges, which costs 18 of its 24 energy. The remaining 6 would
pay for three extractions, and keeping 2 in reserve leaves room for two.
The third delivery brought the base's storage to 6, and the base built
entity 4 on tick 74, which returned storage to 0.

Over 100 ticks entity 2 made 70 moves and 8 extractions, spending
70 + 16 = 86 energy, and took 13 charge actions that supplied 67. Entity
4 took 4 charge actions that supplied 24, then made 22 moves, spending
22. That accounts for 86 + 22 = 108 energy spent and for the 26 applied
actions by the built unit (4 + 22).

Entity 4 delivered nothing. In the 26 ticks it had, it charged for four
ticks, walked east along the corridor as far as `(10, 7)` on tick 88
while entity 2 was at the deposit ahead of it, stepped back and forth
between `(8, 7)` and `(9, 7)`, and then walked home. It never came within
one step of the deposit, and finished at `(2, 7)` with 2 energy and empty
cargo. The run therefore shows that a built unit can be charged and set
moving. It does not show a second unit adding to the matter delivered.

At tick 100 entity 2 was at `(5, 7)` on its way home with 2 matter in
cargo and 5 energy, and the deposit held 22.

**Reckless run.** The gatherer walked to the deposit, extracted 4 times
to fill its cargo, and started back. It made 17 moves and 4 extractions,
spending 17 + 8 = 25 energy: the 24 it started with plus 1 from a single
charge action taken beside the base on tick 2, after its first step. Its
last move was on tick 22. It stopped at `(4, 7)`, three cells from the
base, with 0 energy and 4 matter in cargo, and stayed there for the
remaining 78 ticks.

It has no rejected actions because the controller stops proposing moves
once its battery reads 0. Being stranded and having no rejected actions
are compatible.

## Checks the program makes

The program raises an error, instead of printing its final line, if any
of these fail. All passed.

- **Matter is conserved.** For each run, matter in deposits, cargo and
  storage at the end, plus matter spent on manufacturing, equals the
  matter in the world at the start. Safe: 22 + 2 + 0 + 6 = 30. Reckless:
  26 + 4 + 0 + 0 = 30.
- **Energy is accounted for.** For each run, energy in all batteries at
  the end plus energy spent equals the energy in batteries at the start
  plus the energy supplied by applied `charge` actions. Safe:
  7 + 108 = 24 + 91. Reckless: 0 + 25 = 24 + 1. A built unit's battery
  starts at 0, so building adds no energy.
- **The run replays.** The actions the world accepted on each tick are
  recorded as the run goes. Afterwards the program starts again from the
  initial state and applies those recorded actions without running any
  controller. Every tick must produce the same events, and the final
  world, including the state of its random number generator, must equal
  the original. This shows that the world's history depends only on the
  starting state and the accepted actions.
- **No controller failed.** A controller that exits with an error, times
  out or returns an invalid response stops the program.

## The maps

The program prints three maps for the safe run's first gatherer, taken at
the start of tick 99, the last tick whose observation a controller
received: the whole world as the program knows it, the cells in the
gatherer's camera view, and the terrain stored in the gatherer's memory.
Only the second and third are built from what the controller was given.
The table's totals include the final tick, 100.

## What this does and does not show

It shows that on this map, with these numbers, a gatherer that checks its
route home before spending energy keeps delivering, and that the same
gatherer without the check strands itself on its first trip with a full
cargo. It also shows the full loop working end to end: extraction,
delivery, charging and a build paid for by deliveries.

It is one map and one pair of runs. It says nothing about other maps,
other distances or other reserve sizes, and it does not measure whether
several gatherers help or hinder each other in a corridor. The reserve
check assumes the remembered route stays open; a route blocked by another
unit can still leave a careful gatherer waiting.
