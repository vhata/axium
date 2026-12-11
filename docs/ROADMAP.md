# Roadmap

This page gives the order in which Axium is meant to be built: what is
done, what comes next and what is far off. It is for anyone following the
project and for contributors choosing where to help. It describes intent
and the order may change. [What exists today](STATUS.md) describes the
current state from a player's point of view.

The roadmap sets direction and is not a list of tasks to pick up.
Contributors will find the queue of concrete deferred work in
[TODO.md](../TODO.md).

## The stages

| Stage | What it is | Status |
| --- | --- | --- |
| [First Contact](#first-contact) | The first playable version: deploy a unit, watch it fail, improve its controller, compare the change and redeploy. | In progress |
| [Consolidation](#consolidation) | Play what exists, and deal with the problems that play and operation turn up. | Later |
| [Through the Gate](#through-the-gate) | A gate to one temporary expedition world, and an archive of civilization progress. | Later |
| [Beyond](#beyond) | Directions that depend on what playtesting shows. | Later |

## First Contact

First Contact is the name of the first playable version. The project's
records also call it Milestone Zero. They are the same thing.

Its goal is the smallest playable loop in which a player deploys a unit,
observes a failure, improves the
[controller](CONCEPTS.md#controllers), benchmarks the change and
redeploys. Avoid building a generalized game engine, an MMO or an
extensive content library first.

The work is divided into numbered increments, each a reviewed step that
leaves the game working. This table lists them in order.
[Development history](DEVELOPMENT_HISTORY.md) has an entry for each
finished one, with what was built and how it was checked.

| Increment | What it adds | Status | Read more |
| --- | --- | --- | --- |
| 0.1 | A simulation core with logical ticks, seeded randomness and replay of recorded inputs | Done | [Simulation kernel](KERNEL.md) |
| 0.2 | Entities made of components, and registered actions | Done | [Trusted rules](RULES.md) |
| 0.3 | A grid world with terrain and movement | Done | [Movement](SPATIAL.md) |
| 0.4 | Controllers as separate programs with their own memory | Done | [Controller protocol](CONTROLLERS.md) |
| 0.5 | Cameras, so that a controller sees only what is in view | Done | [Cameras](SENSORS.md) |
| 0.6 | A base, energy, gathering and manufacturing | Done | [Resources](RESOURCES.md) |
| 0.7 | Radio, and units that act on their own when out of contact | Done | [Radio](COMMUNICATIONS.md) |
| 0.8 | Damage to parts, destruction, wreckage and repair | Done | [Damage and repair](COMBAT.md) |
| 0.9a | A world saved to disk that survives a restart | Done | [Persistence internals](PERSISTENCE.md) |
| 0.9b | A server that ticks the world on a schedule | Done | [Install and run a world](SERVER.md) |
| 0.9c | Player commands: publish and deploy controllers, read what the base sees, keep backlog notes | Done | [Player commands and API](PLAYER.md) |
| 0.9d | A record of what the player's civilization observed and did on earlier ticks, and replay of a chosen failure | Next | |
| 0.9e | A laboratory: run controllers across many matched scenarios, apart from the live world, and compare them | Later | |
| 0.10 | A browser view of what the player knows, and playing the whole loop to judge it | Later | |

Two pieces of work outside the numbering are also done: the
documentation site, and a procedure for moving a world from one older
build to the current code
([Upgrade from an older world](UPGRADING.md)).

One item from the early First Contact work is not done: define
mutable-terrain interactions as those mechanics arrive.

### What the remaining increments must do

The order of 0.9d, 0.9e and 0.10 is a proposal. It should change if play
shows a better one. The increments organize the work and do not replace
the exit criteria below, and a smaller playable test need not wait for all
of them.

**0.9d, history for the player.** Record structured events that the
player is entitled to see, with controller versions and replay data. Show
the player what was recorded without exposing the server's full state or
anything the player's units never observed.

**0.9e, laboratory.** Run matched-seed controller comparisons with no
display (1,500 trials, for example, where practical). Keep them isolated
from the live world and from knowledge the player does not have. Report
survival, loot, resource use and failure modes.

**0.10, browser view.** A minimal spectator page with a map filtered to
what the player knows, unit and communication status, outcomes, logs and
experiment reports. Then play the full loop ourselves and identify what
is enjoyable or frustrating.

### Exit criteria

First Contact is finished when all seven hold:

1. A player changes actual controller code, not only configuration sliders.
2. An expedition can succeed or fail, and outcomes affect persistent
   progress.
3. A disconnected controller has no magical remote information or commands.
4. Two strategies can be evaluated against identical starting scenarios
   without modifying live state.
5. A recorded action trace can reproduce an authoritative outcome under
   its original ruleset.
6. The world survives a normal server restart.
7. The player can identify a concrete improvement and wants to try another
   iteration.

The seventh criterion is subjective and essential; the others do not
guarantee a fun game.

No assessment of the current build against these criteria has been
recorded yet.

## Consolidation

With player commands in place, the plan is to start experimental play
now: a civilization kept in its own source repository, against a
disposable world on the player's own machine. The
[starter civilization](../civilization-starter/README.md) is the template
for such a repository.

Before Through the Gate begins, the project will make a deliberate
consolidation pass:

- go through the deferred-work queue, and possibly review the whole
  codebase;
- order what is found by what actual play and operational measurements
  show to matter;
- retire concerns that no longer apply, with reasons.

Reliability or correctness problems that block play are pulled forward
and not left for the pass. The pass does not commit the project to
exhausting every future gameplay idea. It is repeated between major
stages so that the queue does not grow without limit. It leaves the seven
exit criteria unchanged.

## Through the Gate

Through the Gate is the working name for the stage after First Contact.
It is a proposal and none of it is built.

Introduce a physical gate (a doorway in the home world) and one transient
seeded realm beyond it. Define entry, extraction, closure, communication
and missing-unit semantics. Bring back a new capability or blueprint, and
demonstrate a small archive and recovery flow for the Obelisk, the
in-game archive of a civilization's progress described in
[Game design](DESIGN.md#2-civilization-and-base). Validate the roguelite
loop against the persistent home-world loop.

## Beyond

These depend on playtesting. They are directions and carry no delivery
commitment.

- Richer ecology, logistics and communication networks.
- Improved laboratory models.
- Additional component families, and invention.
- Recoverable ruins.
- Safe execution of controllers from untrusted authors.
- Other civilizations.
- Player-authored rule extensions and controlled experimental worlds.

[Open questions](OPEN_QUESTIONS.md) lists the design choices these stages
still have to make.
