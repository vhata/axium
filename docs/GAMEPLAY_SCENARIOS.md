# Gameplay scenarios

These are eleven short stories of what playing Axium is meant to feel
like, for anyone who wants the [design](DESIGN.md) in concrete terms. They
are illustrations of intent: timings, equipment, names and outcomes are
examples, and most of what happens in them is not built. Each scenario
has a "Today" line saying how much of it is, and
[What exists today](STATUS.md) has the full list.

Each scenario also ends with a design test, which says what the scenario
is meant to check about the design. The scenarios and their tests are
illustrative. They are not mandatory requirements, balance targets or new
decisions.

## 1. The first hour

Start with a small protected base, a few resources and a rudimentary
programmable scout. Send it to gather material; it encounters a hazard and
returns damaged. Inspect the logs, change the retreat policy and compare
it with the old version. Recover enough resources to build a second unit.
Coordination becomes a new problem. A unit eventually travels beyond the
radio network and must rely on its own software.

**Design test:** the first session creates a backlog of problems the
player actually wants to solve. It is not a compulsory tutorial or a fixed
time schedule.

**Today:** the [starter world](STARTER_WORLD.md) has the protected base,
one programmable unit and a deposit, and gathering enough matter builds a
second unit. It has no hazards and no radio, and there are no logs of
earlier ticks to inspect.

## 2. Beyond the reach of home

A scout's last report shows declining energy and damage. It leaves radio
coverage; its current position and condition are unknown to the base. The
player cannot remotely fix its software or issue an emergency command.
The scout's onboard policy chooses whether to continue, seek contact,
retreat or survive independently. A relay or another unit may restore
communications. It might return with stored observations, require rescue,
or never return.

**Design test:** communication failure makes local autonomy, stale data,
store-and-forward messages and resilient software useful. Do not leak
current remote state through a convenient UI or debug API.

**Today:** the core of this runs as an example program. A unit walks out
of radio range of its base, and one onboard policy brings it home while
another leaves it waiting for a message that cannot arrive. See
[Radio: See it run](COMMUNICATIONS.md#see-it-run) and the
[radio expedition record](records/experiments/RADIO_EXPEDITION.md). Relays,
rescue and damage during the trip are not part of it, and the starter
world has no radios.

## 3. The missing expedition

A squad travels through a physical gate, a doorway from the home world
into another place. Its destination is transient or unfamiliar, and the
return window may be limited. The squad must balance loot against
extraction risk; communications may not cross the gate. The gate closes
with a unit still beyond it. If the destination persists, that unit may
survive and re-establish contact much later. Otherwise the loss may be
final. Exact gate and realm lifecycle rules are open.

**Design test:** roguelite risk exists alongside a persistent home world;
failure can leave rescue objectives and history, where a conventional
dungeon would reset.

**Today:** not built. There are no gates and only one world.

## 4. The postmortem

An expedition fails. Some telemetry reached home before the squad was lost.
During a short check-in the player files an engineering task referencing
the relevant run, observations and software version. Later an agent
investigates, proposes a retreat strategy and compares alternatives on
1,500 matched scenarios. The player considers survival, recovered matter,
rare discoveries, energy and time, reviews the change and deploys it.
The old controller remains available for comparison.

**Design test:** analyzing failure and improving code is playing the game.
Do not reduce progression to a single score. Keep the player's backlog
separate from the tracker used to develop Axium itself. Reproducible tests
should be usable without an AI model built into the game.

**Today:** the player can keep [backlog notes](PLAYER.md#backlog-notes),
publish a new controller version and deploy it, and older versions stay
published. Stored telemetry from earlier ticks and the matched comparisons
are planned.

## 5. The damaged sensor and hardware trade-offs

A lightweight scout has a camera, radio, wheels and modest energy capacity.
A heavier unit sacrifices mobility for armor and a weapon. A support unit
carries repair and transfer hardware. These are player configurations,
not predefined character classes. The scout loses its camera and must
navigate with stored observations or ask another unit for assistance.
Different locomotion components might provide the same abstract capability
with different physical characteristics.

**Design test:** hardware changes what software can observe and do, and
failure rewards graceful degradation. Encourage good readable code and
tests, not minification. Mass, slots, energy and range are candidate
trade-offs; simulated data and compute budgets require evidence of fun.

**Today:** units are built from parts, and a unit that loses its camera
keeps running its controller without sight
([Damage and repair](COMBAT.md)). The base manufactures one fixed design,
so a player cannot yet choose a configuration. Armor, wheels and transfer
hardware do not exist.

## 6. The scientific discovery

A scout observes an unfamiliar hostile behaving strangely. Movement
appears to attract it, but the observation is not proof. The player
records a hypothesis, models competing explanations in the laboratory (the
part of the game for running simulated trials), and dispatches a
controlled experiment. New observations improve the model. The player may
choose an expedition solely to collect information, even when no material
is recovered.

**Design test:** knowledge is distinct from world truth. Benchmarking
must not reveal unknown live mechanics by granting privileged state;
model fidelity, uncertainty and held-out evaluation matter.

**Today:** not built. There is no laboratory and nothing unfamiliar to
discover.

## 7. The expanding operation

Local mining has become reliable. Instead of increasing the amount of
grinding required, new opportunities arise at greater distances, requiring
energy transfer, supply lines, communications, coordinated squads and
outposts. A previously safe deposit may deplete; enemies or ecological
changes may invalidate old assumptions. Other independently acting
civilizations could eventually introduce further challenges.

**Design test:** solving a problem frees attention for a different problem.
The world does not exist only to wait for the player's next command.
Independent AI civilizations remain future scope.

**Today:** deposits deplete. The starter world has a single deposit and
nothing further out, so there is no expansion to manage yet.

## 8. The ancient outpost

In an optionally vulnerable world the base is destroyed. A new
civilization can recover archived knowledge, software and blueprints
from an Obelisk (the planned in-game archive of a civilization's
progress), or start afresh. Physical capacity may need rebuilding. In the
same persistent world, old structures or stranded units could remain; a
new expedition discovers a remote outpost running old code.

**Design test:** civilization-level continuity is separate from server
backup and restore. The exact archive contents, recovery cost and
coexistence of old civilizations are open. Default central base protection
remains.

**Today:** not built. The base is always protected and there is no
Obelisk.

## 9. The invention

A player combines existing hardware and later proposes a new capability or
interaction. A gated experimental world provides a place to explore
unfamiliar rules without immediately changing the home world. If we
eventually support player-authored mechanics, validation, resource
constraints, versioning and governance must decide what can persist or
migrate. The game's trusted mechanics should exercise a coherent extension
interface rather than privileged special cases wherever practical.

**Design test:** progression can eventually move beyond a fixed technology
tree. This is an ambition. It does not authorize executing arbitrary
player rule code, and the first playable version does not need it.

**Today:** not built. Players cannot add or change rules.

## 10. The holiday

The player deploys conservative operating policies, recalls vulnerable
units or accepts deliberate expedition risk, and leaves for two weeks.
The server keeps ticking independently; on return there are meaningful
reports, discoveries and incidents to inspect. A quick check-in can flag
a problem without demanding immediate attention. A server outage, unlike
player absence, pauses world time.

**Design test:** the game respects both brief check-ins and long engineering
sessions. Risk is something software can manage, not a demand that the
human be constantly available.

**Today:** the server ticks the world while the player is away, and world
time stops while the server is stopped. On return the player sees the
present state only: there is no record of what happened in between.

## 11. The intact prize

An autonomous entity obstructs access to a deposit. Rather than destroy
it, a player chooses to disable its locomotion. The remaining hardware
still determines what it can do; a stationary unit might still attack
or send messages. Another expedition could recover material or useful
hardware through an appropriate interaction. In a future version, a
captured unfamiliar sensor or software artifact might become a research
opportunity. The player may instead avoid the encounter entirely.

**Design test:** useful outcomes emerge from physical capabilities,
their loss and legitimate recovery interactions, not a mandatory kill
or engine-declared victory.

**Today:** this runs as an example program. An armed unit reaches a
guarded deposit and, under different instructions, turns back, shoots out
the guard's weapon and walking and then mines, or destroys the guard and
collects matter from its wreckage. See
[Damage and repair: See it run](COMBAT.md#see-it-run) and the
[combat encounter record](records/experiments/COMBAT_ENCOUNTER.md). The
rules cover the loss of a part and the recovery of matter. Recovering
hardware, technology or software is a future possibility.
