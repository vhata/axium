# Exploration experiment record

This page records one comparison made with the example program
`examples/exploration_grid.py`: a unit exploring small random maps with
and without a camera. It is the evidence behind the description of the
example explorer on [Cameras and fog of war](../../SENSORS.md), which
explains the rules themselves. This page is for maintainers and
reviewers.

The numbers below were reproduced on December 10, 2026 with Python
3.12.12 on macOS. A fresh run starts controller processes that can miss
their deadlines even with the same seeds. [Replay](../../PERSISTENCE.md#authoritative-state-and-controller-continuation)
uses the same starting state, rules and recorded inputs.

## What was run

From the root of a development checkout, set up as in
[Development setup](../../DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.exploration_grid
```

The program builds three maps, runs three units on each one after
another, and prints a table, three pictures of the first map and a line
saying its replay check passed. It took about 15 seconds and writes
nothing to disk.

| Setting | Value |
| --- | --- |
| Scenario name printed by the program | `camera-exploration-v2` |
| Ruleset | `grid-v3`: movement and cameras only. There are no batteries, so moving is free |
| Controller protocol | Version 5 |
| Simulation seed | 11. Nothing in these rules draws random numbers, so the seed does not affect the result |
| Maps | Three 9 by 9 grids generated from terrain seeds 0, 1 and 2. Each cell is independently a wall with probability 25%. Nothing guarantees that the floor is connected |
| Unit | One per run, placed on the first floor cell found reading the map row by row from the north-west corner. It has Walking hardware and, in the camera run, a camera of range 2 |
| Length | 64 ticks per run. The controller is run 64 times, on ticks 0 to 63, and its last action produces tick 64 |
| Runs | Nine: three per map. No repeats. No seed was discarded or replaced |

On each map the three runs start from the same map, the same starting
cell and the same number of ticks. They differ in the unit's hardware and
controller:

| Label in the table | Controller | Camera |
| --- | --- | --- |
| Wander, no camera | [`wander.py`](../../../examples/controllers/wander.py), labelled version 5. It walks in a straight line and turns clockwise when a move is rejected or when it comes back to a cell it visited recently. It remembers its last 8 positions and no terrain | None |
| Explore, no camera | [`explore.py`](../../../examples/controllers/explore.py), labelled version 4, with memory layout version 1 | None |
| Explore, camera | The same `explore.py` | Range 2 |

`explore.py` keeps every cell its camera has shown in memory, and each
tick steps toward the nearest remembered floor cell it has not stood on.
It only moves through cells it has seen, so without a camera it never
moves. That run is in the table to show exactly that: the controller's
exploring comes entirely from camera views, and it does not fall back to
feeling its way.

No controller is given the map, its size, or any of the metrics below.

## What was measured

| Column | Meaning |
| --- | --- |
| Cells visited / reachable | Visited: the number of different cells the unit stood on, counting its starting cell. Reachable: the number of floor cells that can be reached from the starting cell by steps north, south, east and west. The program works this out from the full map, which the controllers never see |
| Coverage | Visited divided by reachable |
| Failed moves | How many `move` actions were rejected over the run |
| Cells seen | The number of different cells that appeared in any of the 64 camera views, walls included. This counts cells seen, which is more than cells reachable when the camera sees walls or floor cut off from the unit. It is 0 without a camera |

## Results

| Terrain seed | Run | Cells visited / reachable | Coverage | Failed moves | Cells seen |
| --- | --- | --- | --- | --- | --- |
| 0 | Wander, no camera | 10 / 62 | 16.1% | 30 | 0 |
| 0 | Explore, no camera | 1 / 62 | 1.6% | 0 | 0 |
| 0 | Explore, camera | 52 / 62 | 83.9% | 0 | 75 |
| 1 | Wander, no camera | 15 / 63 | 23.8% | 9 | 0 |
| 1 | Explore, no camera | 1 / 63 | 1.6% | 0 | 0 |
| 1 | Explore, camera | 50 / 63 | 79.4% | 0 | 69 |
| 2 | Wander, no camera | 1 / 1 | 100.0% | 64 | 0 |
| 2 | Explore, no camera | 1 / 1 | 100.0% | 0 | 0 |
| 2 | Explore, camera | 1 / 1 | 100.0% | 0 | 4 |

On seeds 0 and 1 the camera explorer stood on 52 and 50 cells in 64
ticks and never had a move rejected, because it only steps onto cells it
has seen to be floor and nothing else on the map moves. The wanderer
reached 10 and 15 cells and had 30 and 9 moves rejected by walls and map
edges it could not see.

On seed 2 the starting cell is walled in on every side that is inside
the map, so one cell is all that can be reached and every run scores
100%. The wanderer tried to move on all 64 ticks and failed each time.
The camera explorer saw its own cell and three walls and did not try to
move.

## The printed pictures

After the table the program prints three pictures from the camera run on
seed 0. All three belong to the controller's last run, on tick 63:

1. The whole map, labelled as a developer view. It is never sent to a
   controller.
2. The cells in the camera view on that tick.
3. The cells in the controller's memory after that run.

In pictures 2 and 3, `?` marks a cell the controller has no information
about, and the printed `extent` is the smallest rectangle that holds the
known cells. The program draws both from the cells alone and does not
use the real size of the map. Picture 3 has 75 known cells, which is the
"Cells seen" figure for that run. The table's "visited" figure also
includes the move from tick 63 to tick 64, which happens after the
pictures.

## Replay check

For every run the program keeps the accepted actions of each tick and
the result the rules produced. After the run it starts again from the
starting state and applies the recorded actions without running any
controller. It checks that every tick gives the same result and that the
final world, its events and the state of the random number generator are
the same as in the original run. All nine runs passed, and the program
prints `All runs replayed without controllers; world, events and RNG
match.`

The check is done in memory within one process. It does not exercise the
server's saved worlds.

## What this shows and does not show

It shows that, on these three maps, a controller that builds a map from
range-2 camera views visits several times as many cells in 64 ticks as
one that feels its way, and wastes no moves on walls.

It is nine runs on three small maps with one unit each. Nothing else
moves on the map, moving costs no energy, and there is nothing to find.
It says nothing about exploring among other units, about the starter
world where each step costs charge, or about how the two controllers
compare on other maps.
