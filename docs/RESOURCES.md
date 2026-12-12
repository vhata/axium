# Resources and manufacturing

A unit runs on the energy in its battery, and a base builds new units out
of matter. This page has the rules for both: what moving and extracting
cost, how a unit takes matter from a deposit, carries it home and
recharges, and how a base turns stored matter into another unit.

The starter world uses every rule on this page. Its whole economy is this
loop: spend energy to reach the deposit, extract, walk back, deliver,
charge, and manufacture when the base has enough.
[Your starter world](STARTER_WORLD.md) gives that world's own numbers,
which the examples here also use: a unit's battery holds 24 energy and
its cargo 4 matter, the base stores up to 40 matter and charges 6 energy
at a time, and the deposit starts with 30 matter.

## Energy and matter

**Energy** is what a unit's battery holds. Only two actions spend it.

| Action | Energy cost |
| --- | --- |
| `move` | 1 |
| `extract` | 2 |
| `deliver`, `charge`, `manufacture` | 0 |

Waiting costs nothing, and so do looking through the camera and running
the controller. A battery never drains by itself, so a unit that stands
still keeps its energy for as long as it likes. An action that is
rejected costs nothing either.

Energy enters the world in one way: a unit asks a charger for it. In the
starter world the only charger is your home base. A unit cannot pass
energy to another unit.

**Matter** is the one material in the game. It is counted in whole units
and exists in three places: in a deposit, in a unit's cargo, and in a
base's storage. Extracting moves 1 matter from a deposit to cargo,
delivering moves it from cargo to storage, and manufacturing uses up 6
matter from storage. A deposit never refills.

## Reach

Extracting, delivering and charging all need the other entity to be
**within one step**: in the same cell as the acting entity, or in one of
the four cells that share an edge with it. A diagonal cell is too far.

A camera does not extend reach. A unit whose camera shows a deposit two
cells away still has to walk next to it before it can extract.

Deposits and bases do not block movement, so a unit may stand on the
same cell as one or beside it. Either position is within one step.
[Movement](SPATIAL.md) has the rules for which cells a unit can enter.

## What your controller observes

Three keys of the observation report the entity's own resources. Each is
present only if the entity has that hardware. These come from the starter
world, the first two from the unit and the third from the base:

```json
"battery": {"capacity": 24, "charge": 13}
```

```json
"cargo": {"amount": 1, "capacity": 4}
```

```json
"storage": {"amount": 2, "capacity": 40}
```

`charge` is the energy the battery holds at the moment, and `capacity` is
the most it can hold.

A fourth key, `nearby`, lists the entities within one step that this
entity can do something with. It is how a controller learns the ID to aim
an action at, and it is the only place another entity's quantities ever
appear. This is what the starter unit is given when it is within one step
of the home base, and then of the deposit:

```json
"nearby": [
  {
    "charger": {"rate": 6},
    "entity_id": 1,
    "position": {"x": 1, "y": 7},
    "storage": {"amount": 0, "capacity": 40}
  }
]
```

```json
"nearby": [
  {"deposit": {"amount": 29}, "entity_id": 3, "position": {"x": 12, "y": 7}}
]
```

What a unit is told about a neighbour depends on the unit's own hardware:

| Part | What it says | The observing entity needs |
| --- | --- | --- |
| `deposit` | Matter left in the deposit | An extractor |
| `storage` | Matter in the other entity's store, and its capacity | Cargo |
| `charger` | Energy one `charge` action gives | A battery |

`nearby` does not need a camera. It is absent when nothing within one
step qualifies, so read it with a default of an empty list.

The camera reports less. It shows that an entity offers something, in a
`services` list, and never how much. This is the deposit as the starter
unit's camera reports it:

```json
{
  "blocking": false,
  "entity_id": 3,
  "position": {"x": 12, "y": 7},
  "services": ["deposit"]
}
```

The service names are `deposit`, `storage`, `charging` and
`manufacturing`. To find out how much matter the deposit holds, the unit
has to go and stand within one step of it.

Nothing reports quantities at a distance. Once a unit walks away from the
deposit or the base, the last amount it saw is all it knows, and it stays
that way until the unit comes back. Save what you need in memory.

The [observation reference](CONTROLLERS.md#observation) describes every
field.

## What it can send

Each action below is one physical action, and an entity can carry out
[one physical action per tick](CONTROLLERS.md#one-physical-action-per-tick).
A unit cannot extract and step away in the same tick.

Moving is covered on [Movement](SPATIAL.md). The one resource rule about
it is the cost: each step takes 1 energy, and a unit with no energy
cannot move.

### extract

```json
{"action": "extract", "arguments": {"target": 3}}
```

Takes 1 matter from a deposit and puts it in the unit's cargo. It costs 2
energy. `target` is the deposit's entity ID, taken from `nearby` or the
camera.

It works when all of these are true at the start of the tick: the unit
has an extractor, the deposit is within one step, the deposit has at
least 1 matter, the cargo has room for 1 more, and the battery holds at
least 2 energy.

One action extracts one unit of matter. Filling a cargo of 4 takes four
ticks and 8 energy.

### deliver

```json
{"action": "deliver", "arguments": {"amount": 2, "target": 1}}
```

Moves `amount` matter from the unit's cargo into another entity's
storage. It costs no energy. `target` is the ID of the entity with the
storage, which in the starter world is your home base, entity 1.

It works when the storage is within one step, the unit is carrying at
least `amount`, and the storage has room for all of `amount`. `amount`
must be a whole number of 1 or more. A delivery is all or nothing: if the
store has room for 1 and you send 2, nothing moves. To deliver part of a
load, send the smaller number.

### charge

```json
{"action": "charge", "arguments": {"target": 1}}
```

Adds energy to the unit's battery from a charger. It costs nothing.
`target` is the ID of the entity with the charger.

It works when the charger is within one step and the battery is not
already full. One action adds the charger's `rate`, or less if that would
overfill the battery. With a rate of 6, a battery at 3 goes to 9, and a
battery at 20 goes to 24 and stops there. An empty battery of 24 takes
four actions, so four ticks, to fill.

Charging a battery that is already full is rejected. A charger has no
limit on how many units it serves: several units can charge from it on
the same tick and each gets the full rate.

### manufacture

```json
{"action": "manufacture", "arguments": {"dx": 0, "dy": 1}}
```

Spends 6 matter from the acting entity's own storage and creates a new
unit one step away. It costs no energy. Only an entity with a fabricator
can do it, which in the starter world means your home base.

`dx` and `dy` say where the new unit appears, relative to the base, and
follow the same rule as a `move`: one of them is 0 and the other is 1 or
-1. The example puts the unit one cell south of the base. The chosen cell
has to be floor that a unit could step into, with nothing blocking it at
the start of the tick.

The new unit always has the same hardware: walking, a camera with a range
of 2, a battery that holds 24, cargo for 4, and an extractor. There is no
choice of design. Its `hardware` list also has a `structure` entry, which
[Damage and repair](COMBAT.md) explains and which has no effect in the
starter world.

The new unit starts with an empty battery, empty cargo and **no
controller**. It does nothing until you deploy a controller to it, and
that controller's first job is to charge. This is what a controller
deployed to the starter world's first manufactured unit is given, apart
from its camera view and hardware list:

```json
"battery": {"capacity": 24, "charge": 0},
"cargo": {"amount": 0, "capacity": 4},
"nearby": [
  {
    "charger": {"rate": 6},
    "entity_id": 1,
    "position": {"x": 1, "y": 7},
    "storage": {"amount": 0, "capacity": 40}
  }
],
"position": {"x": 1, "y": 8}
```

[Give the new unit a controller](GETTING_STARTED.md#give-the-new-unit-a-controller)
walks through deploying to it, and
[Where you can deploy](PLAYER.md#where-you-can-deploy) has the conditions.
A new unit meets them for as long as it stays beside the base.

### A unit with no energy

A unit at 0 energy still exists, still sees, and its controller still
runs. It can `charge` and it can `deliver`, because neither costs energy.
It cannot `move` or `extract`. If it is within one step of a charger it
can recover. If it is anywhere else it stays where it is.

## What can come back

The result of each action arrives on the next tick in
[`previous_outcomes`](CONTROLLERS.md#previous_outcomes). An action that
worked has `status` `applied`. One that did not has `status` `rejected`
and one of three reasons, which [Outcomes](CONTROLLERS.md#outcomes)
defines. For the actions on this page:

| Situation | Outcome |
| --- | --- |
| `extract`, `deliver` or `charge` aimed at an entity that is more than one step away, does not exist, is the acting entity, or is the wrong kind of entity | `unavailable` |
| `extract` with full cargo | `unavailable` |
| `extract` from a deposit with nothing left | `unavailable` |
| `extract` with less than 2 energy, or `move` with none | `unavailable` |
| `deliver` of more than the unit is carrying | `unavailable` |
| `deliver` of more than the store has room for | `unavailable` |
| `charge` with a full battery | `unavailable` |
| `manufacture` with less than 6 matter in storage | `unavailable` |
| Any action the entity has no hardware for, such as a unit sending `manufacture` | `unavailable` |
| More asked of a deposit or a store on one tick than it can give or take (see the next section) | `unavailable`, for every entity involved |
| `manufacture` into a cell that is outside the world, is not floor, had a unit on it at the start of the tick, or is also wanted by a moving unit or another build on the same tick | `blocked` |
| `extract`, `deliver` or `charge` with a `target` below 1 | `invalid_action` |
| `deliver` with an `amount` of 0 or less | `invalid_action` |
| `manufacture` with `dx` and `dy` that are not exactly one step | `invalid_action` |
| Missing or extra argument keys, or a value that is not a JSON integer | `invalid_action` |
| Two physical actions in one response that would each have worked alone | `invalid_action`, for both |

Every refusal that concerns energy, matter, space or reach is the same
`unavailable`. From the outcome alone a controller cannot tell an empty
deposit from a full cargo from a target that is out of reach from a lost
contest with another unit. The server does this on purpose, so that an
outcome never reveals anything about an entity the controller could not
otherwise observe.

The observation that arrives with the outcome usually settles it. The
controller can read its own `battery` and `cargo`, and if the target is
within one step, `nearby` gives the deposit's amount or the store's room.
If all of those look fine, the likely cause is another entity asking for
the same thing on the same tick.

A `manufacture` is checked for its destination before its matter. A base
with too little matter that also aims at a wall gets `blocked`.

A rejected action changes nothing. No energy is spent and no matter
moves.

## When several entities want the same thing

All controllers act on the same tick at once, so two units can ask one
deposit for its last unit of matter. Only actions that pass their
individual checks count in a contest. For example, a unit with full
cargo cannot take part in a contest for that last unit of matter.

- **Extracting.** If the units extracting from one deposit on a tick ask
  for more matter in total than it held at the start of the tick, every
  one of those extractions is rejected. Two units extracting from a
  deposit that holds 1 both get `unavailable` and the deposit keeps its 1.
  If it holds 2 or more, both succeed.
- **Delivering.** If the deliveries to one store on a tick add up to more
  than the room it had at the start of the tick, every one of them is
  rejected. Two units each delivering 2 to a store with room for 3 both
  keep their cargo. With room for 4, both deliveries go in.
- **Building.** A build and a move into the same cell, or two builds into
  the same cell, are all `blocked`. [Movement](SPATIAL.md) states the rule
  for contested cells.
- **Charging.** There is no contest. Every eligible unit gets its charge.

Nothing is filled partly and nobody gets priority from a lower ID or from
answering first. Requests that fit together all succeed.

Everything is judged against the amounts at the start of the tick.
Matter delivered on a tick cannot pay for a `manufacture` on that same
tick: a base holding 4 that receives 2 and tries to build has its build
rejected and holds 6 afterwards. In the same way, a build does not make
room in the store for a delivery arriving on the same tick.

## Timing

An action sent in the request for tick n takes effect in tick n + 1, and
that request shows both the outcome and the new amounts.
[Timing](CONTROLLERS.md#timing) has a worked example with `extract`.

For a base this means a delay of one tick between matter arriving and
being spent. In the starter world the third delivery takes effect on tick
73, which brings the store to 6. The base's controller sees 6 in its
request for tick 73 and sends `manufacture`, and the new unit exists from
tick 74.

## Planning notes

**Budget the trip before you leave.** Energy only comes from the charger,
so a trip has to be paid for in advance. In the starter world a unit that
charges one step east of the base and extracts one step west of the
deposit walks 9 cells each way. That is 18 energy out of 24, which leaves
6: three extractions with nothing to spare, or two with 2 left over.

**Keep enough to get home, and check before every step.** The example
gatherer works out the shortest route it knows back to within one step
of the charger, counts 1 energy per cell, and adds a reserve of 2. It
makes that check before each move away from home and before each
extraction, and it turns back with a part-filled cargo if one more
extraction would eat into the reserve. Home is any cell within one step
of the charger. The unit does not need to stand on it.

**A reserve only covers what it covers.** The route home is the one the
unit remembers. If another unit is standing in the corridor, waiting
costs nothing, so a blocked unit loses no energy. A detour costs 1 per
extra cell, and a reserve of 2 pays for two.

**A unit that runs out away from a charger is stuck for good.** Nothing
can carry energy to it, and you cannot deploy a new controller to it,
because deploying only reaches units beside the base. It keeps whatever
is in its cargo. It also goes on blocking its cell, which in a corridor
one cell wide closes the route for every other unit.

**Charging takes ticks.** At 6 per action a nearly empty battery of 24
needs four ticks at the base before the unit can leave again. A
controller that leaves with a part-charged battery gets a shorter trip.

**Do not retry a contested request blindly.** If two of your units each
ask a deposit for its last unit of matter, both are refused. If both
controllers respond by sending the same action again, both are refused
again, every tick, for as long as they keep it up. Give units a way to
take turns: for example, read the deposit's amount from `nearby` and let
only one unit extract when it is low, or have a refused unit wait a
number of ticks based on its own ID. The same applies to deliveries when
the store is nearly full.

**Deliver what fits.** Read the store's `amount` and `capacity` from
`nearby` and send the smaller of your cargo and the room left. Asking for
more than fits moves nothing.

**Choose the build cell from the camera.** A build is blocked by a unit
that stood on the chosen cell at the start of the tick, even one that
walks away during it, and by a unit that tries to step into the cell on
the same tick. The example base controller looks at its camera and picks
the first cell beside it that is floor with no unit on it.

**A new unit is not ready to work.** It has no energy and no controller.
Plan for someone to deploy to it while it is still beside the base, and
for its first four ticks to go on charging.

## See it run

Two example controllers use these rules, and the starter world runs both
of them.

- [`examples/controllers/gather.py`](../examples/controllers/gather.py)
  runs on a unit. It finds a deposit with its camera, walks there,
  extracts while it can still afford the walk home, returns, delivers and
  recharges. Its energy check is the one described under planning.
- [`examples/controllers/manufacture.py`](../examples/controllers/manufacture.py)
  runs on a base. When its own storage holds 6 matter it builds a unit on
  a free cell beside it, and it counts its builds so that it stops at a
  limit.

A demo program runs both on the starter world's map and compares the
gatherer with and without its energy reserve.

Run it from the root of an Axium checkout whose dependencies are
installed. The checkout the [tutorial](GETTING_STARTED.md) made at
`$AXIUM_TUTORIAL/server` works, and [Development setup](DEVELOPMENT.md)
covers setting one up otherwise.

```bash
uv run --no-sync python -m examples.resource_grid
```

It runs two worlds for 100 ticks each, which takes about ten seconds, and
changes nothing on disk. In the first the gatherer keeps its reserve
(`safe`). In the second it ignores it (`reckless`): it fills its cargo
and sets off home without checking that it can get there. The program
prints a few lines describing the set-up, then one line per world:

```text
policy delivered consumed returns failed stranded manufactured child_actions
safe             6      108       3      0        0            1            26
reckless         0       25       0      0        1            0             0
```

`delivered` is matter that reached the base and `consumed` is energy
spent. `returns` counts deliveries, `failed` counts rejected actions and
`manufactured` counts units the base built. The safe gatherer made three deliveries of 2, which was enough for
the base to build one unit. The reckless gatherer extracted 4 matter and
ran out of energy three cells from the base, two short of the charger's
reach, and stayed there for the rest of the run with its cargo full.
`stranded` counts units left with no energy out of reach of a charger.

In this program, unlike the game, a newly built unit is given a copy of
the gatherer automatically. `child_actions` counts what that second unit
did.

Below the table the program draws three maps for the safe gatherer: the
whole world, the cells its camera could see on the last tick, and the
terrain it had remembered. The second and third are all the controller
ever had to work with.

The set-up, the meaning of each column and the checks the program makes
are in the
[resource expedition experiment record](records/experiments/RESOURCE_EXPEDITION.md).
