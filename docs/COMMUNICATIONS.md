# Radio

A radio lets an entity send a small JSON message to one other entity that
is close enough. The message arrives two
[ticks](CONCEPTS.md#the-world-and-its-clock) later. Controllers do not
share [memory](CONTROLLERS.md#memory), so radio is the one channel the
game gives them for passing data to each other.

Nothing in the starter world has a radio, and units cannot yet be built
with one. Manufacturing always produces the same
[unit](STARTER_WORLD.md#units). So a controller in a starter world never
has `radio` in its observation and never receives a message.
The rules on this page are implemented all the same, and the
[example program](#see-it-run) at the end shows them running.

## Who can reach whom

Both ends need a working radio. Each radio has a range, counted in cells.

The distance between two entities is counted the way a camera's range is:
take how far apart they are east to west and how far apart they are north
to south, and use the larger of the two. A diagonal neighbour is at
distance 1, and two entities on the same cell are at distance 0. A radio
of range 3 therefore covers a 7 by 7 square centred on its entity.

A message can be delivered when that distance is no more than the
*smaller* of the two radios' ranges. A radio of range 5 cannot reach a
radio of range 3 that is 4 cells away, in either direction. Walls and
other entities do not get in the way.

Range is judged once, from where the two entities stood at the start of
the tick in which the message was sent. If either of them moves after
that, it makes no difference: a message sent in range still arrives after
the recipient has walked out of range, and a message sent out of range is
lost even if the two are side by side by the time it would have arrived.

## Addressing

A message goes to one entity, named by its ID. There is no broadcast, no
list of who has a radio and no way to ask who is in range. A controller
learns IDs from its camera view, from `nearby`, from the `sender` of a
message it received, or from the memory it was deployed with.

The recipient can be any other entity with a working radio. An entity
cannot send to itself.

[Entity IDs can be guessed](SENSORS.md#entity-ids-can-be-guessed). A
message can be addressed to an ID the sender has never seen, and it
arrives if an entity with that ID has a working radio in range. Do not
treat an ID as a secret, and do not assume that a message is friendly
because it arrived.

## What a message can hold

The payload is any JSON value: an object, a list, a string, a number,
`true`, `false` or `null`. Two limits apply.

- **Size.** At most 1,024 bytes, measured on the payload written as
  compact JSON (no spaces, UTF-8).
- **Nesting.** At most 8 levels deep, counting the payload itself as
  level 0. Eight lists inside one another around a string is the deepest
  shape allowed.

The payload must also follow the protocol's
[JSON rules](CONTROLLERS.md#json-rules).

## Sending does not use up the unit's action

An entity can carry out [one physical action per
tick](CONTROLLERS.md#one-physical-action-per-tick). `transmit` is the one
action that does not count toward that limit. A response can hold one
physical action and one `transmit`, and both take effect, so a unit can
report while it walks, extracts or delivers.

`transmit` has its own limit of one per tick. If a response holds two or
more transmits that would each have been accepted alone, all of them are
rejected with `invalid_action` and nothing is sent. The physical action in
the same response is not affected. So an entity can speak to one
recipient per tick.

Sending costs no energy. A unit with an empty battery can still transmit.

## Messages that do not arrive

A message is lost when, at the start of the tick it was sent in, any of
these is true:

- no entity has the recipient's ID;
- the recipient is the sender;
- the recipient has no working radio;
- the recipient is out of range.

At delivery the game checks the recipient again. It must still exist
and have a working radio. A radio that broke in transit can receive the
message if repaired in time for that check. See
[Damage and repair](COMBAT.md#messages-to-and-from-damaged-entities).

If either check fails, the message disappears without trace. The sender
is not told, the game does not try again, and the recipient never learns
that anything was sent.

A delivered message is shown to the recipient's controller once. If the
entity has no controller, or its controller's run
[fails](CONTROLLERS.md#when-a-run-fails) on that tick, the message is
gone all the same.

## What your controller observes

An entity with a working radio has `radio.transmit` in its `capabilities`
and a `radio` key in its observation. This is what the unit in the
example program received in its request for tick 2. Entity 1 is the
example's base.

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

`range` is the entity's own radio range. `messages` holds what arrived on
this tick, at most one message from each sender, in order of sender ID.
`sender` and `sent_tick` are filled in by the game and cannot be faked.
`payload` is exactly what the sender wrote, and the game does not check
that anything in it is true.

When nothing arrived, the list is empty. The same unit, out of range at
tick 10:

```json
"radio": {"messages": [], "range": 3}
```

A controller is shown its own inbox only. It cannot see another entity's
messages, another radio's range, or whether anyone is in range.
[Controller protocol](CONTROLLERS.md#radio) has the field-by-field
reference.

## What it can send

`transmit` takes a `recipient` (an entity ID) and a `payload`. This is
the whole `actions` list the example's unit sent at tick 2: one step east
and one report to its base in the same response.

```json
[
  {"action": "move", "arguments": {"dx": 1, "dy": 0}},
  {
    "action": "transmit",
    "arguments": {
      "payload": {
        "cargo": 0,
        "contact_lost": false,
        "discovery": null,
        "energy": 24,
        "kind": "telemetry",
        "known_cells": 6,
        "losses": 0,
        "mode": "gather",
        "observed_tick": 2,
        "position": {"x": 1, "y": 7},
        "recontacts": 0
      },
      "recipient": 1
    }
  }
]
```

The keys inside `payload` are this controller's own invention. The game
gives them no meaning.

A `transmit` needs `radio.transmit` in `capabilities`, which means a
working radio. It costs no energy and no matter. The limit is one per
tick, in addition to one physical action.

## What can come back

The outcome appears in the sender's next `previous_outcomes`, like any
other action's. The unit above saw this at tick 3:

```json
"previous_outcomes": [
  {"action": "move", "index": 0, "reason": null, "status": "applied"},
  {"action": "transmit", "index": 1, "reason": null, "status": "applied"}
]
```

| Outcome | When |
| --- | --- |
| `applied` | The message was accepted for sending. |
| `unavailable` | The entity has no working radio. |
| `invalid_action` | The action was malformed: `recipient` is not a whole number of 1 or more, the payload is too large or too deeply nested, the argument keys are wrong, or the response held more than one acceptable `transmit`. |

`applied` says nothing about delivery. A transmit to an ID that does not
exist, to an entity with no radio, or to a recipient far out of range is
`applied` too. This is deliberate: if the outcome differed, a controller
could find out which IDs exist and who has a radio by sending messages
and reading the results. A controller cannot tell a delivered message
from a lost one, and cannot tell the kinds of loss apart.

`transmit` is never `blocked`.

## Timing

A message sent in the response to the request for tick n is in the
recipient's request for tick n + 2, and in no other request. These rows
follow the first report the example's unit (entity 2) sent to its base
(entity 1).

| Request | What happened |
| --- | --- |
| `tick` 0 | Entity 2 sent `transmit` to entity 1. |
| `tick` 1 | Entity 2's `previous_outcomes` reported the transmit as `applied`. The message was on its way and nobody could read it. |
| `tick` 2 | Entity 1's `radio.messages` held the message, with `sent_tick` 0. |
| `tick` 3 | The message was no longer in entity 1's list. |

So everything a controller learns by radio is at least two ticks old when
it arrives, and a question and its answer take at least four ticks.

## Planning notes

- **Give every unit something to do when it hears nothing.** Out of range
  means no orders reach the unit and no reports reach the base, for as
  long as it lasts. A unit whose controller waits for instructions will
  wait for ever if it has to move to get back in range. Decide in advance
  what a unit does alone: finish the job, or turn for home after a set
  number of silent ticks.
- **What the receiver knows is as old as the last message.** A report
  describes the sender as it was when the report was written. While
  reports keep arriving, that is two ticks ago. Once they stop, the
  base's picture of the unit stops with them and gets older every tick,
  while the unit goes on moving and spending energy. Store the tick with
  each report you keep (`sent_tick` gives it), and work out its age from
  the current `tick` before acting on it. Walking back into range changes
  nothing at the base by itself. Its picture of the unit stays old until
  a message sent from inside range arrives. The
  [example program](#see-it-run) prints one such trip.
- **Do not read `applied` as "received".** If a controller needs to know
  that a message got through, the recipient has to say so in a message
  of its own. The example's base does this by putting the tick of the
  newest report it holds into `acknowledged_report` in every message it
  sends. Even then, silence does not say why: out of range, a broken
  radio and a destroyed recipient all look the same.
- **Copy what you need into memory.** A message is in one request only.
  Keep the list you store short, because memory has to fit inside the
  request and the response (see [Memory](CONTROLLERS.md#memory)).
- **Check what you receive.** Anyone in range who guesses your ID can
  send to you. The example controllers ignore messages whose `sender` is
  not the entity they expect, and ignore payloads that are not shaped
  the way they expect.
- **One recipient per tick.** A base with several units in the field can
  speak to only one of them each tick. If it takes turns, each unit hears
  from it once every few ticks, and a unit's "I have heard nothing"
  timeout has to be longer than that gap.
- **The last message sent before leaving range still arrives.** Range is
  judged when the message is sent, so a unit that reports and steps out
  of range on the same tick is heard.

## See it run

Two example controllers use radio.
[`examples/controllers/base.py`](../examples/controllers/base.py) runs on
a base: every tick it sends one unit an instruction, and it keeps each
unit's newest report together with the tick the report describes.
[`examples/controllers/expedition.py`](../examples/controllers/expedition.py)
runs on a unit. It gathers matter, reports home every tick and measures
the age of the latest heartbeat from the base using its `sent_tick`.

A demonstration program runs the two together.

Run it from the root of an Axium checkout whose dependencies are
installed. The checkout the [tutorial](GETTING_STARTED.md) made at
`$AXIUM_TUTORIAL/server` works, and [Development setup](DEVELOPMENT.md)
covers setting one up otherwise.

```bash
uv run --no-sync python -m examples.communication_grid
```

The program builds a small world of its own, runs it twice for 40 ticks
and prints a comparison. It takes a few seconds and changes nothing on
disk. The world is a corridor with a base at its west end and a unit
starting on the base. Both have a radio of range 3. One deposit is in
range of the base and another, much larger, is 10 cells away, far out of
range. The two runs differ in one setting of the unit's controller: what
to do when the latest heartbeat is more than 6 ticks old. The heartbeat
sent at tick 7 arrives at tick 9 and is already 2 ticks old. At tick 14
its age reaches 7. In the `resilient` run the unit turns for home. In
the `wait` run it stays where it is until it hears from the base again.

The lines marked `DEVELOPER` show the whole world, which no controller
gets. The first block compares the two runs:

```text
policy delivered energy out_of_range disconnected_actions missing loss recontacts cargo final_mode
resilient         2     21           12                    8 14      14            1     0 complete
wait              0     13           32                    0 14      14            0     2 wait_contact
```

`delivered` is matter that reached the base, `energy` is energy the unit
spent, `out_of_range` is the number of ticks it began out of the base's
radio range, and `cargo` is what it was carrying at the end.
`disconnected_actions` counts the physical actions the unit carried out
after its controller had decided contact was lost. `missing` is the first
tick at which the base's controller marked the unit's reports as missing,
and `loss` is the first tick at which the unit's controller decided it
had lost contact. `recontacts` counts the times the unit heard from the
base again after that. `final_mode` is the name the unit's controller
gave to what it was doing at the end.

The resilient unit spent 12 ticks out of range, came back and delivered 2
matter. The waiting unit stopped beside the far deposit with 2 matter in
its cargo, and was still there, out of range, when the run ended. Nothing
was wrong with it. It was waiting for a message that could not reach it.
It sent a report on each of its 32 ticks out of range. Every one was
`applied`, and none arrived.

The second block follows the resilient run. A line is printed whenever
something changes. These are four of its seven lines. `developer_x` is where the unit really was,
`report_tick` is the tick described by the newest report the base held,
and `age` is how old that report was.

```text
tick= 8 developer_x= 5 developer_in_range=False | report_tick=6    age=2    recent_report   | gather
tick=14 developer_x=10 developer_in_range=False | report_tick=7    age=7    missing         | fallback_return
tick=20 developer_x= 4 developer_in_range=True  | report_tick=7    age=13   missing         | fallback_return
tick=22 developer_x= 2 developer_in_range=True  | report_tick=20   age=2    recent_report   | fallback_return
```

At tick 14 the base's newest report still put the unit where it had been
at tick 7, while the unit was 6 cells further east and about to turn
round. At tick 20 the unit was back in range, and the base's report was
13 ticks old. The base caught up at tick 22, when the report sent at tick
20 arrived.

The [radio expedition experiment record](records/experiments/RADIO_EXPEDITION.md)
has the full set-up, every measurement and the checks behind them.

## Retry a report without counting it twice

Suppose a unit reports each departure so its base can count trips. If the
base counts a trip and its reply goes missing, sending the same report
again could inflate the count. Give each trip an ID and keep that ID
across retries.

The [report controller](../examples/controllers/reliable_report.py)
handles one trip. Each end starts with its peer's entity ID and the trip
ID `trip-1` in its own memory. The unit sends
`{"kind":"departure","id":"trip-1"}`. The base remembers the ID when
it increments its count. It replies with an acknowledgement (ACK),
`{"kind":"ack","id":"trip-1"}`, even when it has already counted that
trip. Both ends check the sender and the message before acting.

The unit allows four ticks for a reply, two each way. It checks for an
ACK before retrying, even on the last tick of the wait. This controller
stops after three sends to limit radio use. If the last wait ends in
silence, the unit records `unconfirmed`. The base may still have counted
the trip. For more trips, use a fresh ID each time and remember every
ID that could still be retried.

From the root of a [development checkout](DEVELOPMENT.md), run the
example to see what happens when the unit's controller crashes on the
tick its ACK arrives.

```bash
uv run --no-sync python -m examples.reliable_radio
```

The developer trace shows the base as actor 1 and the unit as actor 2.
Only the developer can see whether the game queued a message.
The unit retries while out of range, so you see `queued=False`
even though the unit moves closer on that tick. The second retry reaches
the base. The final line shows that the unit received an ACK and the
base counted one departure.

```text
sends=3 status=confirmed departures=1
```

The [radio experiment record](records/experiments/RADIO_EXPEDITION.md#departure-reports)
also covers a run where the last reply never comes.
