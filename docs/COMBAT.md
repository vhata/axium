# Damage and repair

Hardware can be damaged. A unit with a weapon can shoot at one part of
another entity it can see, and a part that is shot down to nothing stops
working. An entity that loses its structure is destroyed and leaves
wreckage. A repair tool mends damaged parts at the cost of matter, and a
recovery tool collects the matter left in wreckage.

Nothing in the starter world has a weapon, a recovery tool or a repair
tool, and units cannot yet be built with them. Manufacturing always
produces the same [unit](STARTER_WORLD.md#units). So nothing in a starter
world can be damaged, and a
starter-world controller never needs the actions on this page. The rules
are implemented all the same, and the [example program](#see-it-run) at
the end shows them running.

One part of these rules does show up in a starter world. Every
controller's observation has a [`hardware`](CONTROLLERS.md#hardware)
list giving the condition of each of its entity's parts, and one of
those parts is `structure`. The starter scenario gives your base a
structure of 4 and your first unit a structure of 1, and every unit the
base manufactures gets a structure of 3. Your base also lists
`protection`, which means it cannot be attacked. Since nothing in the
starter world can do damage, none of these values ever changes there.

## Parts and their condition

Each part installed on an entity has a condition, written as two whole
numbers: `integrity`, which is what it has left, and `maximum`, which is
what it has when undamaged. Most parts have a maximum of 1.

A part works fully while its integrity is above 0. A structure at 1 of 3
is as good as one at 3 of 3; the number only says how much more damage
it can take. At 0 the part stops working. It stays installed, it is still
listed, and it can be repaired.

Five parts can be damaged. Batteries, cargo holds, extractors, storage,
chargers and fabricators are never hit.

| Part | What the entity loses when it reaches 0 |
| --- | --- |
| `camera` | The `camera` key and the `grid.camera` capability. The unit no longer sees terrain or other entities. It also cannot attack, because a target has to be in its own camera view. |
| `radio` | The `radio` key and the `radio.transmit` capability. The unit cannot send, and a message due to arrive while the radio is at 0 is [lost](#messages-to-and-from-damaged-entities). |
| `walking` | The `grid.move` capability. The unit cannot move. It still occupies its cell and still blocks it. |
| `weapon` | The `weapon` key and the `combat.attack` capability. |
| `structure` | Everything. The entity is [destroyed](#destruction-and-wreckage). |

Losing a camera or a radio does not stop the controller. It is still run
every tick, with whatever the remaining hardware provides. `position`,
`hardware`, `nearby` and its own battery and cargo readings do not depend
on the camera.

## Attacking

An `attack` names a target entity and one of the five parts. All of these
must hold at the start of the tick:

- The attacker has a working weapon, and enough energy to fire it. In the
  example program a shot costs 2 energy.
- The attacker has a working camera and the target is in its view this
  tick. Remembering where something was is not enough.
- The target is within the weapon's range, measured as a camera's range
  is: the larger of the east-west and north-south distances. A weapon of
  range 2 reaches anything in the 5 by 5 square around the attacker.
- The target has that part, and the part is still working. A part already
  at 0 cannot be shot again.
- The target is not protected.

An attack that meets them always hits. It removes the weapon's `damage`
from the part's integrity, which is 1 point per shot for the weapons in
the example program. If several attackers hit the same part on the same
tick, their damage is added together. Integrity never goes below 0.

The energy is spent only when the attack happens. A refused attack costs
nothing.

The rules have no idea of sides. A weapon can be aimed at any entity that
meets the conditions, including one of your own units. Deposits and
wreckage have none of the five parts, so there is nothing on them to aim
at.

### Protection

An entity with the `protection` part cannot be attacked at all. Every
attack on it is refused, whichever part is named. Your home base in the
starter world has it, and so does the base in the example program.
Protection belongs to that one entity. It does not cover units standing
on or beside it.

## When damage lands

Everything sent on one tick is judged against the world as it stood at
the start of that tick, and damage is applied last.

```mermaid
flowchart TD
  A["Every controller is shown the same moment, tick n"] --> B["All accepted actions take effect: moves, deliveries, repairs, recoveries, radio sends. Attackers pay their energy"]
  B --> C["The damage from every attack is added up and applied"]
  C --> D["Each entity whose structure is now 0 becomes wreckage"]
  D --> E["Radio messages due this tick go to recipients that still have a working radio"]
  E --> F["Tick n + 1: controllers see the result"]
```

Notice that damage comes after the actions. An entity that is destroyed
on a tick still completes the action it sent on that tick. Three things
follow.

- Two units that shoot each other on the same tick both hit. Shooting a
  weapon does not stop the shot that weapon fired on the same tick.
- A unit can move, deliver its cargo or send a last radio message on the
  tick it is destroyed.
- An attack is aimed at where the target was when the tick began. A
  target that steps out of range on that tick is hit anyway, and if it is
  destroyed, its wreckage lies in the cell it stepped into.

A repair sent on the same tick as an attack on the same part is applied
first, and the damage after it.

## Destruction and wreckage

When an entity's structure reaches 0, the entity is destroyed. It does
not vanish. It becomes wreckage: an entity with the same ID, in the cell
where it ended the tick, with no hardware left. Wreckage does not block
movement, cannot act, cannot be attacked and cannot be repaired.

Wreckage holds matter, and only the matter the entity was holding when it
was destroyed: what was in its cargo, plus what was in its own storage if
it had one. The hardware is not turned into matter, so a unit destroyed
with empty cargo leaves wreckage holding 0. The energy in its battery is
lost.

The destroyed entity's controller is never run again, and its memory is
discarded. Nothing can read that memory afterwards. It is not shown the
outcome of the last actions it sent. You can no longer
[deploy](PLAYER.md#where-you-can-deploy) to it.

Nobody is told. Other controllers find out that an entity was destroyed
only by seeing its wreckage, or by no longer hearing from it.

### Messages to and from damaged entities

Radio messages take two ticks to arrive (see [Radio](COMMUNICATIONS.md)),
so damage can land while one is on its way.

- **The sender's fate does not matter.** A message that has been sent
  still arrives if the sender's radio is broken afterwards, or the
  sender is destroyed.
- **The recipient needs a working radio twice:** at the start of the tick
  the message is sent and at delivery. For a message sent on tick 0, the
  second check follows the repairs and damage from actions sent on tick 1,
  before the tick 2 request. A radio can break in between. If it works
  again at delivery, the message gets through. If it is still broken or
  the recipient was destroyed, the message is lost without telling the
  sender. A later repair cannot bring it back.

## Recovering matter from wreckage

`recover` moves matter from wreckage into the unit's cargo.

- The unit needs a working recovery tool and working cargo.
- The wreckage must be within one step: on the same cell or one of the
  four cells sharing an edge with it.
- The action names an amount of 1 or more. The wreckage must hold at
  least that much and the cargo must have room for all of it. Otherwise
  nothing is moved.
- It costs no energy.
- If several units ask on the same tick for more than the wreckage holds
  in total, none of them gets anything.
- Wreckage made on this tick can be recovered from the next tick on.

## Repairing

`repair` restores 1 point of integrity to one part.

- The repairer needs a working repair tool. Only a stationary entity with
  its own storage, such as a base, can carry one.
- The target is the repairer itself or an entity within one step.
- The part must be one of the five that can be damaged, and below its
  maximum. A part at 0 can be repaired, and works again from the next
  tick.
- Each point costs 1 matter, taken from the repairer's own storage. This
  is the same store that units deliver into. Matter delivered on this
  tick cannot be spent until the next.
- It costs no energy.
- One repair is one point, and a repair is a physical action, so a
  repairer restores at most one point per tick.
- If more repairs are aimed at one part on one tick than it has points
  missing, all of them are refused.

A destroyed entity cannot be repaired. Repair has to reach a unit before
its structure runs out.

## What your controller observes

**Own condition.** `hardware` lists every part recorded for the entity,
with its condition. This is the example program's unit one tick after its
radio was shot:

```json
"hardware": [
  {"component": "battery", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "cargo", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "extractor", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "position", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "radio", "functional": false, "integrity": 0, "maximum": 1},
  {"component": "recovery", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "structure", "functional": true, "integrity": 3, "maximum": 3},
  {"component": "walking", "functional": true, "integrity": 1, "maximum": 1},
  {"component": "weapon", "functional": true, "integrity": 1, "maximum": 1}
]
```

`functional` is `true` while `integrity` is above 0. In the same request
`radio.transmit` was missing from `capabilities` and the observation had
no `radio` key.

Not every entry is a piece of equipment. The list holds everything the
game records about how the entity is made up, and that includes
`position` (the entity has a place on the map), `nonblocking` (other
entities can share its cell) and `protection`. These are listed in the
same form as real hardware, but only `camera`, `radio`, `structure`,
`walking` and `weapon` can be damaged, so every other entry always reads
1 of 1 and `functional: true`.

**Own weapon.** An entity with a working weapon has a `weapon` key:

```json
"weapon": {"damage": 1, "energy_cost": 2, "range": 2}
```

**Other entities.** A camera shows the condition of the five parts that
can be damaged, for each entity in view that has any of them. This is how
the example's unit saw the unit guarding the deposit, after shooting out
its weapon and its walking:

```json
{
  "entity_id": 3,
  "hardware": [
    {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
    {"component": "radio", "functional": true, "integrity": 1, "maximum": 1},
    {"component": "structure", "functional": true, "integrity": 2, "maximum": 2},
    {"component": "walking", "functional": false, "integrity": 0, "maximum": 1},
    {"component": "weapon", "functional": false, "integrity": 0, "maximum": 1}
  ],
  "position": {"x": 5, "y": 3}
}
```

That is all a camera tells you about another entity's equipment. It does
not show its energy, its cargo, its other parts or anything about its
controller. A part that is not installed is left out, so an entity with
no `weapon` entry is unarmed.

Wreckage appears in a camera view with `"blocking": false`, with
`"services": ["recovery"]` and with no `hardware` list. It keeps the
`recovery` label after its matter is gone. An entity with a repair tool
has `repair` in its `services`.

**Within one step.** `nearby` does not need a camera. A unit with a
recovery tool and cargo sees how much matter wreckage holds, and an
entity with a repair tool and storage sees the condition of the five
parts on each neighbour. From the example program:

```json
"nearby": [
  {"entity_id": 3, "position": {"x": 5, "y": 3}, "recovery": {"amount": 2}}
]
```

```json
"nearby": [
  {
    "entity_id": 2,
    "position": {"x": 1, "y": 4},
    "repair": {
      "hardware": [
        {"component": "camera", "functional": true, "integrity": 1, "maximum": 1},
        {"component": "radio", "functional": false, "integrity": 0, "maximum": 1},
        {"component": "structure", "functional": true, "integrity": 3, "maximum": 3},
        {"component": "walking", "functional": true, "integrity": 1, "maximum": 1},
        {"component": "weapon", "functional": true, "integrity": 1, "maximum": 1}
      ]
    }
  }
]
```

[Controller protocol](CONTROLLERS.md#hardware-not-in-the-starter-world)
has the field-by-field reference for all of these.

## What it can send

The three actions as the example controllers sent them:

```json
{"action": "attack", "arguments": {"component": "weapon", "target": 3}}
{"action": "recover", "arguments": {"amount": 2, "target": 3}}
{"action": "repair", "arguments": {"component": "radio", "target": 2}}
```

| Action | Needs in `capabilities` | Cost | Reach |
| --- | --- | --- | --- |
| `attack` | `combat.attack` | The weapon's `energy_cost` in energy | In the attacker's camera view and within the weapon's `range` |
| `recover` | `combat.recover`, and cargo, which shows as `resource.deliver` | Nothing | Within one step |
| `repair` | `combat.repair` | 1 matter from own storage | Itself, or within one step |

All three are physical actions and count toward the limit of
[one per tick](CONTROLLERS.md#one-physical-action-per-tick). A radio
`transmit` can go in the same response.

## What can come back

| Outcome | When |
| --- | --- |
| `applied` | The action happened. For an attack, the shot hit and its damage was counted. |
| `unavailable` | The world did not allow it. Every case in the list below. |
| `invalid_action` | The action was malformed: wrong argument keys or types, a `target` that is not a whole number of 1 or more, a `recover` amount below 1, or more than one physical action in the response. |

These actions are never `blocked`.

Every refusal that depends on the state of the world is `unavailable`:

- `attack`: no working weapon; not enough energy; the target is not in
  the attacker's camera view (which covers a broken camera, an ID that
  does not exist and the attacker's own ID); the target is out of weapon
  range; the named part is not one of the five, is not installed on the
  target or is already at 0; the target is protected.
- `recover`: no working recovery tool or cargo; the target is not
  wreckage or is not within one step; the amount is more than the
  wreckage holds or more than the cargo has room for; several units asked
  for more than was there.
- `repair`: no working repair tool; the target is not within one step;
  the part is not one of the five, is not installed or is already at its
  maximum; the storage is empty; more repairs were aimed at the part than
  it had points missing.

A controller cannot tell these apart from the outcome. An attack on an
entity it cannot see gets the same answer whether that entity is hidden
behind a wall, is protected, or never existed.

`applied` on an attack does not report the result. It does not say what
condition the part is in now, or whether the target was destroyed. To
find out, look at the target in the next camera view.

## Timing

An action sent in the response to the request for tick n shows its
effects in the request for tick n + 1. These rows are from the example
program. Entity 2 is the visiting unit and entity 3 is the guard, one
cell apart.

| Request | Entity 2 | Entity 3 |
| --- | --- | --- |
| `tick` 1 | `charge` 29, radio working. Sent `attack` on entity 3's `weapon`, and a `transmit` to its base. | Weapon working. Sent `attack` on entity 2's `radio`. |
| `tick` 2 | Both actions `applied`. `charge` 27. Own `hardware` shows `radio` at 0, and the `radio` key and `radio.transmit` are gone. The camera shows entity 3's `weapon` at 0. | The attack `applied`. Own `hardware` shows `weapon` at 0, and the `weapon` key and `combat.attack` are gone. |

Both shots landed, though each was aimed at the other's means of
replying. The message entity 2 sent at tick 1 went out before its radio
failed, and its base received it at tick 3.

## Planning notes

- **Check what you have on every tick.** Keys disappear when parts fail.
  A controller that reads `observation["camera"]` without checking for it
  will crash on the first tick after its camera is shot, and a
  controller whose run fails does nothing at all. Read `capabilities` and
  `hardware`, and have a plan for each missing part.
- **A blind unit can still get home.** `position`, `nearby` and memory
  keep working without a camera. A unit that has stored the floor it has
  seen can walk back over it. In the example, the unit loses its camera
  and its radio, then recovers matter, extracts, walks home and delivers
  using its remembered map and `nearby`. It avoids occupied cells only
  while it can see them. If the path is still blocked when the unit
  tries a move, the move can fail.
- **`combat.attack` in `capabilities` is not enough to attack.** The
  capability says the weapon works. An attack also needs a working
  camera with the target in view, and the energy for the shot.
- **Disarming does not protect you this tick.** A shot at a weapon stops
  the shots after this tick's. If the other unit fired on the same tick,
  that shot lands too.
- **Send what matters before you might be destroyed.** A destroyed
  unit's memory is gone for good. Anything it learned that the base
  should know has to go by radio first, and a message sent on the unit's
  last tick still arrives.
- **Silence is all the base gets.** There is no notice of destruction. A
  destroyed unit, a unit with a broken radio and a unit that has walked
  out of range all look the same from the base. The reports stop.
  [Radio](COMMUNICATIONS.md#planning-notes) covers how to work with old
  reports.
- **Repairs compete with building.** Repair matter comes out of the same
  storage that manufacturing draws on, one point and one tick at a time,
  and the damaged unit has to be within one step of the repairer the
  whole time.
- **Wreckage is worth what its owner was carrying.** Destroying a unit
  with empty cargo yields nothing, and what it was carrying only helps if
  the recovering unit has cargo room for it.
- **Wreckage does not block.** A corridor is not closed by a destroyed
  unit. A unit that has only lost its walking is a different matter. It
  blocks its cell until it is repaired.

## See it run

[`examples/controllers/combat_controller.py`](../examples/controllers/combat_controller.py)
holds three small controllers in one file, chosen by a command-line
argument: a visiting unit, a guard that shoots at armed units coming near
its post, and a base that repairs. Each role needs instructions in
memory. With `null` memory it idles and returns a diagnostic.

A demonstration program runs them against each other.

Run it from the root of an Axium checkout whose dependencies are
installed. The checkout the [tutorial](GETTING_STARTED.md) made at
`$AXIUM_TUTORIAL/server` works, and [Development setup](DEVELOPMENT.md)
covers setting one up otherwise.

```bash
uv run --no-sync python -m examples.combat_grid
```

The program builds a small room of its own with a protected base, an
armed visiting unit, and an armed guard standing on a deposit. It plays
the same 32 ticks four times and prints what happened in each. It takes
about ten seconds and changes nothing on disk. In the first three runs
only the visiting unit's instructions differ: `avoid` turns back on
seeing the guard, `incapacitate` shoots out the guard's weapon and
walking and then mines the deposit, and `destroy` shoots the guard's
structure and then collects from its wreckage. The fourth run, `lethal`,
gives the guard a weapon that does 3 damage and has it aim at structure.

Everything printed is the program's own view of the whole world, which no
controller gets. Each run prints a summary line and some detail. These
are the four summary lines:

```text
avoid         survived=True guard_intact=True delivered=0 recovered=0 extracted=0 expedition_energy_spent=1 repair_matter=0
incapacitate  survived=True guard_intact=True delivered=4 recovered=0 extracted=4 expedition_energy_spent=21 repair_matter=1
destroy       survived=True guard_intact=False delivered=4 recovered=2 extracted=2 expedition_energy_spent=13 repair_matter=2
lethal        survived=False guard_intact=True delivered=0 recovered=0 extracted=0 expedition_energy_spent=3 repair_matter=0
```

`survived` and `guard_intact` say whether the visiting unit and the guard
still had their structure at the end. `delivered` is matter brought back
to the base, `recovered` is matter taken from wreckage, `extracted` is
matter taken from the deposit, and `repair_matter` is what the base spent
on repairs.

In the `destroy` run, the detail lines show the rules above at work:

```text
  expedition losses=('camera', 'radio'); final capabilities=('combat.attack', 'combat.recover', 'grid.camera', 'grid.move', 'radio.transmit', 'resource.charge', 'resource.deliver', 'resource.extract')
  physical actions without radio=9, without camera=8; retired deployments=(3,)
```

The visiting unit lost its camera and its radio on the way, carried out
8 actions with no camera, and ends with every capability back because
the base repaired both parts. `retired deployments=(3,)` is the guard's
controller, which stopped being run when the guard was destroyed.

In the `lethal` run the visiting unit is destroyed by the guard's first
shot.
The last line of that run shows what its base knows at the end: one
report, describing tick 1, by then 30 ticks old.

The [combat encounter experiment record](records/experiments/COMBAT_ENCOUNTER.md)
has the full set-up, every measurement and the checks behind them.
