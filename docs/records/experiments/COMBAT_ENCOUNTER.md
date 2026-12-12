# Combat encounter experiment record

This page records four runs of the example program
`examples/combat_grid.py`: an armed unit sent to a deposit that another
armed unit is guarding, under three different instructions, plus one run
in which the guard is strong enough to destroy it. It is the evidence
behind the "See it run" section of
[Damage and repair](../../COMBAT.md), which explains the rules
themselves. This page is for maintainers and reviewers.

The numbers below were reproduced on December 11, 2026 with Python
3.12.12 on macOS. A fresh run starts controller processes that can miss
their deadlines even with the same seeds. [Replay](../../PERSISTENCE.md#authoritative-state-and-controller-continuation)
uses the same starting state, rules and recorded inputs.

## What was run

From the root of a development checkout, set up as in
[Development setup](../../DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.combat_grid
```

The program builds one world, runs it four times, and prints a block of
measurements for each run and a line saying its checks passed. It writes
no results to disk.

| Setting | Value |
| --- | --- |
| Scenario names printed by the program | `guarded-deposit-v1` for the first three runs, `guarded-deposit-lethal-v1` for the fourth |
| Ruleset | `combat-v1`: movement, cameras, resources, radio and damage |
| Controller protocol | Version 5 |
| Simulation seed | 11. Nothing in these rules draws random numbers, so the seed does not affect the result |
| Map | A fixed 9 by 9 grid. The floor is an open room, `x` from 1 to 7 and `y` from 1 to 5. No terrain seed is involved |
| Length | 32 ticks per run. Each controller is run on ticks 0 to 31, and the last actions produce tick 32 |
| Runs | Four. No repeats |

The world holds four entities:

| Entity | Where | Hardware |
| --- | --- | --- |
| 1, the base | `(1, 3)` | Radio of range 8, storage for 50 matter starting with 6, charger giving 6 energy per charge, repair tool, protection, structure 4 of 4. No camera. It does not block its cell |
| 2, the expedition | `(3, 3)` | Walking, camera of range 4, radio of range 8, battery of 30 starting full, cargo of 4 starting empty, extractor, weapon, recovery tool, structure 3 of 3 |
| 3, the guard | `(6, 3)` | Walking, camera of range 4, radio of range 8, battery of 20 starting full, cargo of 4 holding 2 matter, weapon, structure 2 of 2. No extractor |
| 4, the deposit | `(6, 3)`, under the guard | 6 matter |

Both weapons have range 2 and cost 2 energy per shot. Both do 1 damage
per shot, except that the guard's does 3 in the fourth run. Every part
other than structure has a maximum integrity of 1, so one hit disables
it. The room is 7 cells wide, so with a radio range of 8 the expedition
is never out of range of the base. The world starts with 14 matter: 6 in
the base, 6 in the deposit and 2 in the guard's cargo.

All three controllers are in
[`combat_controller.py`](../../../examples/controllers/combat_controller.py),
labelled version 2, with memory layout version 1. Each entity runs it as
a separate process with its own memory.

- **The base** is deployed knowing the expedition's ID. It keeps the
  newest report the expedition has radioed, and when the expedition is
  within one step and damaged, it repairs one part per tick, in the
  order radio, camera, walking, weapon, structure.
- **The guard** is deployed knowing its post, `(6, 3)`, and an order in
  which to shoot at parts. When its camera shows an entity that has a
  weapon within 3 cells of the post, it shoots the first part in its
  order that is still working, or steps toward the entity if it is out of
  weapon range, without going more than 1 cell from the post. It is not
  told who the expedition is.
- **The expedition** is deployed knowing the base's ID and position, and
  a policy. It remembers floor, deposits and wreckage seen through
  its camera and `nearby`. Only currently visible units count as
  blockers. It reports to the base every tick while its radio works
  and returns when its cargo is full or its energy is down to the
  cost of the walk home plus 2.

The first three runs start from the same world and differ only in the
expedition's policy:

- **Avoid.** On seeing an armed entity it returns to the base.
- **Incapacitate.** It shoots an armed entity's weapon, then its walking,
  and then goes on to the deposit.
- **Destroy.** It shoots an armed entity's structure until it is
  destroyed, then collects from the wreckage and the deposit.

In these three runs the guard's shooting order is radio, camera, weapon,
walking, structure.

The fourth run is not part of the comparison. The expedition has the
destroy policy, the guard's weapon does 3 damage, and the guard's order
is structure only. It is there to show what happens when a unit with a
controller is destroyed.

No controller is given the map, another entity's state or any of the
measurements below.

## Result

| Run | Expedition has structure at end | Guard has structure at end | Matter delivered | Recovered from wreckage | Extracted from deposit | Energy spent by the expedition | Matter spent on repair | Net delivered matter |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Avoid | Yes | Yes | 0 | 0 | 0 | 1 | 0 | 0 |
| Incapacitate | Yes | Yes | 4 | 0 | 4 | 21 | 1 | 3 |
| Destroy | Yes | No | 4 | 2 | 2 | 13 | 2 | 2 |
| Lethal | No | Yes | 0 | 0 | 0 | 3 | 0 | 0 |

The program prints these as `survived`, `guard_intact`, `delivered`,
`recovered`, `extracted`, `expedition_energy_spent` and `repair_matter`.
Net delivered matter is not printed. It is delivered matter minus matter
spent on repair, worked out here: 0 - 0, 4 - 1, 4 - 2 and 0 - 0.

| Run | Energy spent by all entities | Energy lost in destroyed batteries | Parts the expedition lost at some point | Parts the guard lost | Physical actions by the expedition with no radio | With no camera | Controllers retired |
| --- | ---: | ---: | --- | --- | ---: | ---: | --- |
| Avoid | 2 | 0 | None | None | 0 | 0 | None |
| Incapacitate | 24 | 0 | Radio | Walking, weapon | 14 | 0 | None |
| Destroy | 18 | 15 | Camera, radio | Structure | 9 | 8 | Entity 3 |
| Lethal | 6 | 27 | Structure | None | 0 | 0 | Entity 2 |

## What each number means

The program computes every measurement from the world's event log and
the true world state. No controller sees them, and the game has no idea
of winning or losing an encounter.

- **Has structure at end** says whether the entity still has a structure
  part at tick 32. An entity without one has become wreckage.
- **Matter delivered** is the total `amount` of applied `deliver`
  actions. **Recovered** is the same for `recover`, and **extracted**
  counts applied `extract` actions, which move 1 matter each.
- **Energy spent** is the total cost of applied `move` (1 each),
  `extract` (2 each) and `attack` (2 each) actions, for the expedition
  alone and for all entities.
- **Matter spent on repair** counts applied `repair` actions, which cost
  1 matter each.
- **Net delivered matter** is matter delivered minus matter spent on
  repair. It is what the base's storage gained over the run.
- **Energy lost in destroyed batteries** is the charge that was in an
  entity's battery when it was destroyed. That charge is not passed on to
  anything.
- **Parts lost** lists parts that were at integrity 0 after some tick,
  whether or not they were repaired later.
- **Physical actions with no radio** and **with no camera** count the
  expedition's applied actions other than `transmit` on ticks it began
  with that part at 0.
- **Controllers retired** lists entities that had a controller at the
  start and not at the end, because they were destroyed.

The program also prints a line headed `damage applied`. Its triples are
entity, part and the total points of integrity removed from that part
over the run, not the integrity left.

## How the numbers arise

In every run the guard steps west to `(5, 3)` on tick 0, toward the
expedition, which is 3 cells from the post.

**Avoid.** At tick 0 the expedition's camera, with range 4, shows the
guard 3 cells away. It steps west to `(2, 3)`, beside the base, and stays
there. Nobody shoots. The expedition spends 1 energy and the guard 1.

**Incapacitate.**

| Tick | What happened |
| --- | --- |
| 0 | The expedition steps east to `(4, 3)`. The guard steps west to `(5, 3)`. |
| 1 | The expedition shoots the guard's weapon. The guard shoots the expedition's radio. Both shots land. |
| 2 | The expedition, now without a radio, shoots the guard's walking. The guard has no working weapon and does nothing. From tick 3 it cannot move either. |
| 3 to 5 | The expedition walks round the guard to `(6, 4)`, beside the deposit. |
| 6 to 9 | It extracts 4 matter, filling its cargo. The deposit drops from 6 to 2. |
| 10 to 14 | It walks back to `(1, 4)`, beside the base. |
| 15 | It delivers 4. On the same tick the base repairs its radio for 1 matter. |
| 16 on | It reports to the base every tick. |

The expedition's 14 physical actions on ticks 2 to 15 were taken with no
radio. Its energy: 9 moves, 2 shots and 4 extractions cost 9 + 4 + 8 =
21, leaving 9 of 30. The guard spent 3 (one move, one shot), which makes
24 for all entities. The base ends with 6 + 4 - 1 = 9 matter. The guard
keeps its structure, camera, radio, battery and cargo, and the 2 matter
it was carrying.

**Destroy.**

| Tick | What happened |
| --- | --- |
| 0 | As above. |
| 1 | The expedition shoots the guard's structure, which drops to 1 of 2. The guard shoots the expedition's radio. |
| 2 | The expedition shoots the guard's structure again. The guard shoots the expedition's camera. Both shots land: the guard is destroyed, and the shot it sent on its last tick still disables the camera. |
| 3 | The expedition, now with no camera and no radio, recovers the 2 matter in the guard's wreckage, which it can read in `nearby`. |
| 4 | It steps onto the remembered floor at `(5, 3)`, the cell the guard used to block. |
| 5, 6 | It extracts 2 matter, filling its cargo. The deposit drops from 6 to 4. |
| 7 to 9 | It walks back to `(2, 3)`. |
| 10 | It delivers 4. The base repairs its radio. |
| 11 | The base repairs its camera. |

The expedition took 9 physical actions without radio on ticks 2 to 10,
including 8 without a camera on ticks 3 to 10. Its 5 moves, 2 shots
and 2 extractions cost 5 + 4 + 4 = 13 energy, leaving 17. The guard
spent 5 (one move, two shots), which makes 18, and the 15 left in its
battery was lost when it was destroyed. The base ends with 6 + 4 - 2 = 8
matter. The wreckage ends holding 0.

**Lethal.** At tick 1 the expedition shoots the guard's structure, which
drops to 1 of 2, and the guard's shot removes all 3 points of the
expedition's structure. The expedition is destroyed. Its wreckage holds
0 matter, because its cargo was empty, and the 27 energy left in its
battery is lost. Its controller is not run again. The report it sent at
tick 1 arrives at the base at tick 3, after the expedition is gone. That
is the last report the base ever holds: at tick 31 it describes tick 1
and is 30 ticks old. The base is told nothing else. In the other three
runs the base's last report describes tick 29 and is 2 ticks old.

## Checks the program makes

The program raises an error, instead of printing its final lines, if any
of these fails in any run:

- **A controller run fails.** Every controller run has to return a valid
  response.
- **Matter is not conserved.** After every tick, the matter in deposits,
  cargo, storage and wreckage plus the matter spent on repair has to
  equal the 14 the world started with.
- **Energy is not conserved.** After every tick, the energy in batteries
  plus the energy spent plus the energy lost in destroyed batteries has
  to equal the energy at the start plus the energy supplied by charging.
- **Replay differs.** The program keeps the actions the rules accepted on
  each tick. It feeds them to the rules again from the starting world,
  without running any controller, and requires the same final world. It
  then does the same starting from the world after the first tick, when
  a radio message is in transit.

All of them passed in the run recorded here.

## What this shows and what it does not

It shows the damage rules producing the behaviour the Damage and repair
page describes: shots exchanged on one tick both landing, a destroyed
unit's last shot and last message still taking effect, parts failing
while the unit carries on with what is left, wreckage holding what the
unit carried, repair at a base, and a base left with an old report and
no notice when its unit is destroyed.

It does not show which policy is better. This is one room, one guard
whose behaviour is fixed, and one run per policy, and the costs of
weapons, repairs and units were chosen for the example. The net figures
of 0, 3 and 2 describe these runs only. Nothing here involves more than
two armed units, units belonging to different players, or a world kept
by the server.
