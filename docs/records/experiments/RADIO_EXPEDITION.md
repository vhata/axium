# Radio expedition experiment record

This page records one comparison made with the example program
`examples/communication_grid.py`: a unit that walks out of radio range of
its base, run once with a controller that turns for home when it stops
hearing from the base and once with a controller that waits. It is the
evidence behind the "See it run" section of [Radio](../../COMMUNICATIONS.md),
which explains the rules themselves. This page is for maintainers and
reviewers.

The numbers below were reproduced on December 10, 2026 with Python
3.12.12 on macOS. A fresh run starts controller processes that can miss
their deadlines even with the same seeds. [Replay](../../PERSISTENCE.md#authoritative-state-and-controller-continuation)
uses the same starting state, rules and recorded inputs.

## What was run

From the root of a development checkout, set up as in
[Development setup](../../DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.communication_grid
```

The program builds one world, runs it twice, and prints a results table,
a timeline of the first run, a map, the base controller's memory at the
end of the first run and a line saying its checks passed. It took about
5 seconds and writes nothing to disk.

| Setting | Value |
| --- | --- |
| Scenario name printed by the program | `communication-expedition-v1` |
| Ruleset | `radio-v1`: movement, cameras, resources and radio. No damage rules |
| Controller protocol | Version 5 |
| Simulation seed | 11. Nothing in these rules draws random numbers, so the seed does not affect the result |
| Map | A fixed 15 by 15 grid. The only floor is a corridor from `(1, 7)` to `(12, 7)`. No terrain seed is involved |
| Base | Entity 1 at `(1, 7)`. Radio of range 3, storage for 40 matter starting empty, and a charger giving 6 energy per charge. It has no camera |
| Unit | Entity 2, starting on the base's cell. The starter unit's hardware (walking, camera of range 2, battery of 24 starting full, cargo of 4 starting empty, extractor) plus a radio of range 3 |
| Deposits | Entity 3 at `(4, 7)` with 1 matter, and entity 4 at `(11, 7)` with 30 |
| Length | 40 ticks per run. Each controller is run 40 times, on ticks 0 to 39, and the last actions produce tick 40 |
| Runs | Two, one per policy. No repeats |

Radio range is measured as the larger of the east-west and north-south
distances, so in this corridor the unit is in range of the base at
`x` = 1 to 4 and out of range from `x` = 5 eastward. The near deposit is
in range and the far one is not.

The two controllers are
[`base.py`](../../../examples/controllers/base.py) and
[`expedition.py`](../../../examples/controllers/expedition.py), both
labelled version 2, with memory layout version 1.

- **The base** is deployed knowing the unit's ID. Every tick it sends
  the unit a message of kind `heartbeat` carrying an instruction:
  `gather` while its own storage is empty, `return` once it holds
  anything. It keeps the newest report received from the unit together
  with the tick that report describes and the tick it arrived. When the
  newest report describes a tick more than 6 ticks in the past, it marks
  the unit `missing`.
- **The unit** is deployed knowing the base's ID and position. It
  explores with its camera, gathers from deposits it finds, and every
  tick sends the base a message of kind `telemetry` describing its
  position, energy, cargo and one deposit it remembers. Before each step
  outward and each extraction it checks that its energy covers the
  shortest route it knows back to within one step of the base, plus a
  reserve of 2. It records the `sent_tick` of the newest heartbeat it has
  received. When that is more than 6 ticks in the past, it treats
  contact as lost.

The two runs differ only in what the unit's controller does once it
treats contact as lost:

- **Resilient.** It commits to walking home over the floor it remembers.
  A heartbeat that arrives later does not cancel the return.
- **Wait.** It stops where it is, keeps transmitting, and resumes only
  when a heartbeat arrives.

The 6-tick thresholds are constants in the two controllers. Neither
controller is given the map, the other entity's state, whether it is in
range, or any of the metrics below.

## Result

| Metric | Resilient | Wait |
| --- | --- | --- |
| Matter delivered | 2 | 0 |
| Energy spent | 21 | 13 |
| Ticks out of range | 12 | 32 |
| Physical actions while treating contact as lost | 8 | 0 |
| Tick the base first marked the unit missing | 14 | 14 |
| Tick the unit first treated contact as lost | 14 | 14 |
| Times the unit regained contact | 1 | 0 |
| Final cargo | 0 | 2 |
| Final energy | 24 | 12 |
| Unit controller's final mode | `complete` | `wait_contact` |

The program prints these as `delivered`, `energy`, `out_of_range`,
`disconnected_actions`, `missing`, `loss`, `recontacts`, `cargo` and
`final_mode`. It computes final energy but does not print it. The values
here were read from the final world state of the same two runs, built
with the program's own `make_session` function.

## What each number means

The program computes every metric from the world's event log, the true
positions and the controllers' saved memories. No controller sees them.

- **Matter delivered** is the total `amount` of all applied `deliver`
  actions.
- **Energy spent** is the total cost of all applied `move` (1 each) and
  `extract` (2 each) actions. Transmitting costs nothing.
- **Ticks out of range** counts the ticks, of the 40, at whose start the
  unit was more than 3 cells from the base.
- **Physical actions while treating contact as lost** counts the unit's
  applied actions other than `transmit` on ticks where its own memory
  said contact was lost.
- **Tick the base first marked the unit missing** and **tick the unit
  first treated contact as lost** are read from the two controllers'
  memories. They are decisions made by player code from message ages.
  The game does not report a loss of contact.
- **Times the unit regained contact** is a counter the unit's controller
  keeps: it goes up when a heartbeat arrives after contact was treated as
  lost.
- **Final cargo** and **final energy** are the unit's cargo and battery
  at tick 40.

## How the numbers arise

Both runs are identical up to tick 14.

| Tick | What happened |
| --- | --- |
| 0, 1 | Both controllers transmit. The unit waits for its first instruction. |
| 2 | The messages sent at tick 0 arrive. The unit reads `gather` and steps east to `x` = 2. |
| 3 | The unit, having spent 1 energy and still within one step of the base, charges back to 24. |
| 5 | At `x` = 3 it extracts the 1 matter in the near deposit. |
| 7 | At `x` = 4, its last tick in range. The report it sends now is the last one the base receives for some time, and the heartbeat the base sends now is the last one the unit receives. Both arrive at tick 9. |
| 8 | At `x` = 5, out of range. Messages sent from here on, in either direction, are lost. |
| 13 | At `x` = 10 it extracts 1 matter from the far deposit, which drops to 29. |
| 14 | The base's newest report describes tick 7 and is 7 ticks old, so the base marks the unit missing. The unit's newest heartbeat was sent at tick 7, so the unit treats contact as lost on the same tick. |

**Resilient run.** From tick 14 the unit walks west, one cell per tick.
Its eight moves on ticks 14 to 21 are the 8 physical actions taken while
treating contact as lost. It starts tick 20 at `x` = 4, in range again,
after 12 ticks out of range (ticks 8 to 19). The base still holds the
report describing tick 7, now 13 ticks old: being back in range does not
by itself update anything. The report and heartbeat sent at tick 20
arrive at tick 22, when the unit is at `x` = 2. The unit counts one
regained contact and delivers its 2 matter. At tick 23 its mode becomes
`complete`, and it charges on ticks 23 to 26 back to 24.

Energy: 17 moves (9 east, 8 west) and 2 extractions cost 17 + 4 = 21.
The charge at tick 3 supplied 1 and the four charges at the end supplied
20, so the battery ends at 24 - 21 + 21 = 24.

At the end the base's memory holds a report describing tick 37, received
at tick 39. That report repeats what the unit remembers of the far
deposit: 29 matter, measured at tick 14 and last seen at tick 15. The
report is 2 ticks old, and the deposit reading inside it is 23 ticks
older than the report.

**Wait run.** From tick 14 the unit stays at `x` = 10 with 2 matter in
cargo. It is out of range from tick 8 to the end, which is 32 ticks. It
transmits on every one of them, every transmit has the outcome `applied`,
and none is delivered. It takes no physical action after tick 13.

Energy: 9 moves and 2 extractions cost 9 + 4 = 13. The one charge at
tick 3 supplied 1, so the battery ends at 24 - 13 + 1 = 12. An earlier
review of this experiment recorded 11 for this value. The program gives
12, and the arithmetic agrees with 12.

The waiting unit is not stranded by the rules. It has 12 energy and a
clear corridor, and the walk to within one step of the base is 8 cells.
It does not move because its controller is waiting for a message that
cannot reach it where it stands.

## Checks the program makes

The program raises an error, instead of printing its final lines, if any
of these fails in either run:

- **A controller run fails.** Every controller run has to return a valid
  response.
- **Matter is not conserved.** The matter in deposits, cargo and storage
  at the end has to equal the total at the start (31).
- **Energy is not conserved.** The energy in batteries at the end plus
  the energy spent has to equal the energy at the start plus the energy
  supplied by charging.
- **Replay differs.** The program keeps the actions the rules accepted on
  each tick. It feeds them to the rules again from the starting world,
  without running any controller, and requires the same final world. It
  then does the same starting from the world after the first tick, when
  the first two messages are in transit, to check that messages in
  transit are part of the saved world.

All four passed in the run recorded here.

## What this shows and what it does not

It shows the radio rules producing the behaviour the Radio page
describes: delivery two ticks after sending, silent loss out of range,
`applied` outcomes for messages that never arrive, a base whose
information about a unit goes stale, and a unit that keeps acting on its
own. It shows one case in which a fallback written into the unit's
controller brings cargo home and waiting does not.

It does not show that returning is the better policy in general. This is
one map, one unit, one base and one run per policy. The route home was
clear; a unit without a known clear route, or without the energy for it,
can still fail. The 6-tick thresholds suit a base talking to one unit
every tick. A base taking turns among several units would reach each
one less often, and the thresholds would have to grow to match. Nothing
here measures many units sharing one base's attention.

## Departure reports

The December 10 reproduction covers only the two policies above. The
departure report results below come from separate runs on December 11,
2026 with Python 3.12.12 on macOS.

The [retry example](../../COMMUNICATIONS.md#retry-a-report-without-counting-it-twice)
reuses the `communication-expedition-v1` map, seed 11 and `radio-v1`
rules above. Both actors run `reliable-report` version 1 under
protocol 5 for 16 ticks, with one trip ID and separate memories. The unit walks
east on ticks 0 to 3 and west on ticks 5 to 8. Each injected failure
exits the controller process before it returns a response.

From the repository root, `uv run --no-sync python -m examples.reliable_radio`
prints the middle case below. Run
`uv run --no-sync pytest -q examples/test_reliable_radio.py` for all
three cases. The tests run the middle case twice to compare every turn
and the others once each. Every run replays the accepted inputs to check
world state and events. ACK stands for acknowledgement.

| Controller failures | Departure send ticks | ACK send ticks | Unit's final status | Trips counted |
| --- | --- | --- | --- | --- |
| None | 0 | 2 | confirmed | 1 |
| Unit at tick 4 | 0, 5, 9 | 2, 11 | confirmed | 1 |
| Unit at tick 4 and base at tick 11 | 0, 5, 9 | 2 | unconfirmed | 1 |

The first ACK expires at tick 4 in both failure cases. The unit's
transmission at tick 5 is `applied` at a distance of four cells with
range three. It never enters transit. The report sent from home on
tick 9 arrives at tick 11. If the base answers, its ACK arrives on the
last deadline at tick 13. These runs cover one trip with intact memory.
They give no delivery guarantee under persistent loss or protection
against counting a trip again after the base forgets its ID.
