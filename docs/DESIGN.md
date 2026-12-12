# Game design

This page sets out the intended design of Axium, system by system. It is
for contributors, and for anyone who wants more detail than the
[vision](VISION.md) gives. It describes intent: much of it is not built,
and [What exists today](STATUS.md) is the list of what is.

[Gameplay scenarios](GAMEPLAY_SCENARIOS.md) shows the same design as
experiences a player might have.

## How to read the labels

The design is still changing. Most paragraphs carry one of three labels
that say how settled they are:

| Label | Meaning |
| --- | --- |
| **Agreed** | The project has settled on this direction. The [decision log](DECISIONS.md) records it as accepted. |
| **Proposed** | A candidate way of doing it, or a refinement. It has not been chosen. |
| **Future** | An ambition that the first release does not need. Its details are not settled. |

The labels are about agreement on the design. They say nothing about
whether a thing is built, and an agreed feature may not exist yet. Each
section ends with a "Built today" line for that.

## Terms used below

- A **gate** is what connects the home world to an expedition world.
  Section 1 says what is agreed and what is only proposed about gates.
- An **expedition world** is a separate, short-lived world that units are
  sent into from the home world.
- **Roguelite** describes a game played as repeated risky runs in which
  some progress carries over from one run to the next.

## 1. World and gates

**Agreed:** Axium is a continuous persistent world, ticking on a server
whether the player is present or not. The base physically exists within
it. Gates will connect it to ephemeral roguelite expedition worlds, while
the home world remains persistent and consequential.

**Proposed:** resources deplete, enemies move, infrastructure can be
damaged, and previous expeditions leave physical traces. Gates are world
objects, not merely menu entries. They may have
different destinations, opening windows, energy costs, traversal
restrictions or communication properties. A gate closing behind a squad
may leave it missing rather than necessarily dead. Some destinations could
themselves persist. Exact lifecycle rules remain open.

**Future:** independently operating AI civilizations, evolving ecology,
competing players, player-authored environments and worlds with different
fundamental rules.

**Built today:** one persistent world that ticks on a server without the
player, with a base in it and a deposit that runs out. There are no gates,
no expedition worlds and no enemies in the starter world.

## 2. Civilization and base

**Agreed:** a central base is indestructible by default; optional
vulnerability allows a higher-stakes civilization. The player need not be
online to keep the simulation running.

**Agreed:** an in-game archive, called the Obelisk, will periodically
save civilization progress. It permits recovery after destruction or a new
game, or an entirely fresh start at the player's discretion.

**Proposed:** peripheral installations, units, relays (things that pass
radio messages on) and outposts remain vulnerable even with a protected
core. The base supports manufacturing, energy, storage, research,
communications and deployment. Players can choose conservative policies
before absences rather than being forced to monitor it.

**Proposed:** an archive preserves knowledge, source versions, technology
and records, not necessarily physical inventories, units or territory. The
exact archived fields, cadence and recovery economy are open. Old
civilizations may leave ruins or still-running units in the same world,
rather than rewinding time.

**Built today:** a home base that cannot be attacked, stores matter,
recharges units and manufactures new ones. The world keeps ticking with
the player offline. There is no Obelisk, no optional vulnerability, no
research and no outposts.

## 3. Units and capabilities

**Agreed:** units are assembled from components rather than fixed
character classes. Components expose APIs; a unit without a sensor cannot
invoke its sensing capability. Hardware and software design reinforce each
other. Avoid constraints that only make coding unpleasant, particularly
source-code size caps.

**Proposed:** the components below. The built ones are the hardware in the
current rules, with the names and actions a
[controller](CONCEPTS.md#controllers) uses. The proposed ones are
examples and do not fix any API.

| Component | What it gives an entity | Status |
| --- | --- | --- |
| `walking` | `move` one cell in one of four directions | Built |
| `camera` | sight of nearby terrain and entities | Built |
| `radio` | `transmit` a message, and receive messages sent to it | Built |
| `weapon` | `attack` one part of a visible target | Built |
| `extractor` | `extract` matter from a deposit | Built |
| `cargo` | carry matter and `deliver` it to storage | Built |
| `battery` | hold energy, and `charge` from a charger | Built |
| `storage` | hold delivered matter | Built |
| `charger` | recharge units that ask | Built |
| `fabricator` | `manufacture` a new unit from stored matter | Built |
| `repair` | `repair` a damaged part using stored matter | Built |
| `recovery` | `recover` matter from wreckage | Built |
| `structure` | holds the entity together; at zero the entity is destroyed | Built |
| `protection` | the entity cannot be attacked | Built |
| Radar | scan at range | Proposed |
| Manipulator | pick up, drop, interact | Proposed |
| Energy transfer | pass energy between entities | Proposed |

"Built" means the rules implement it. The starter world installs only
some of these: nothing in it has a radio, a weapon, a repair tool or a
recovery tool. See [What exists today](STATUS.md).

**Proposed:** compatible component variants can implement the same
interface with different characteristics. Damage may disable an API at
runtime; controllers should be able to discover capabilities dynamically.
Physical slots, mass, action rates, energy, sensor and radio ranges create
useful trade-offs. Data storage and compute budgets are open; don't
introduce them purely for realism or encourage minification. Scouts,
combat and support units should emerge from configurations and should not
be hard-coded classes.

**Agreed:** computational hardware can itself be a physical capability.
Losing the ability to execute software may leave an otherwise intact
entity inert; loss of communications alone must not stop its local
controller. This is not a reason to impose source-code limits or require
players to manage CPU cycles. The implementation and timing of computation
damage, recovery and data retention remain open.

**Future:** as a proposed direction, recoverable hardware may become
individually identifiable physical items with condition and provenance,
transferable between entities. Possessing one recovered component need not
imply knowing how to manufacture another. Avoid a premature general
inventory or component-identity redesign before gameplay needs it.

**Built today:** entities are sets of components, and a controller is told
which capabilities its entity has. A part whose integrity reaches zero
stops providing its capability until it is repaired. Radio loss does not
stop a controller.
There is no computational hardware, and parts cannot be moved between
entities.

## 4. Software, communications and resilience

**Agreed:** player-written or agent-assisted software autonomously directs
units. Communication loss and onboard fallback are central to the
experience. A disconnected unit cannot go on receiving remote commands or
expose live telemetry by magic.

**Proposed:** base-side orchestration and unit-local controllers may
coexist. A unit has last-known instructions and locally available
observations. Communication can have range, latency or bandwidth limits.
Relays extend coverage; units can exchange messages or store-and-forward
reports (reports that a unit holds and passes on when it next has
contact). A player may implement survival, rendezvous, retreat or rescue
protocols. Damaged sensors and intermittent links produce real operational
consequences. Software versions and deployments should be traceable.
Remote software updates should respect simulated connectivity.

**Built today:** an entity with a deployment runs its own controller under the
[controller protocol](CONTROLLERS.md). The [radio rules](COMMUNICATIONS.md)
give direct, delayed, addressed messages within range, and the example
controllers use them for heartbeats and a return-home fallback. Published
controller versions are kept and named. A controller can be deployed only
to the base and to visible units you own on the base's cell or one
step north, south, east or west. Newly built units start without a
controller. Relays, store-and-forward and remote software updates are
planned.

## 5. Expeditions, risk and combat

**Agreed:** expeditions into the home world and through gates provide
combat, exploration, resources and discovery. Failure should be meaningful
rather than a complete reset.

**Proposed:** units may retreat, become stranded, lose equipment, be
damaged or destroyed. A surviving unit may recover a teammate's cargo.
Telemetry already transmitted can outlive a squad. Failed missions may
create rescue objectives or leave physical evidence. Objectives can
include mapping, mining, investigating anomalies and recovery as well as
fighting. Combat should challenge player software through imperfect
knowledge, risk assessment and graceful degradation rather than through
larger damage statistics.

**Agreed:** the central base is protected by default. The rules implement
this with an explicit `protection` component, which the starter world's
base has.

**Agreed:** the world defines interactions and consequences; player
software defines objectives and success. Destruction is not the purpose of
combat. Removing locomotion might suffice to secure access to a deposit,
even if the immobilized entity can still observe, communicate or attack.
Do not require a universal defeated flag, kill counter or victory
condition for interactions to be useful.

**Proposed:** damage, disabling, dismantling, repair and recovery can
operate on component-built entities without requiring a predefined combat
class or a prior kill. Interaction-specific capabilities, proximity,
condition and access rules determine eligibility. Recoverable value may
include cargo and energy, intact hardware and unfamiliar technology,
stored observations and software artifacts. Inspecting or capturing an
entity may be more useful than destroying it. Hardware inspection,
software scanning, interception, reverse engineering and laboratory
analysis of recovered software are future possibilities, not requirements
for the first combat increment. Recovered in-game software is untrusted
data; any actual execution must respect the real host's security boundary.
Never expose arbitrary host files, executable paths, secrets or other
controllers' private memory through a gameplay scan.

**Built today:** the rules for [movement](SPATIAL.md),
[resources](RESOURCES.md), [radio](COMMUNICATIONS.md) and
[damage and repair](COMBAT.md). A part either works or does not. A weapon
damages one named part, an entity whose structure fails becomes wreckage,
matter can be recovered from wreckage, and a base can repair. Hostile
behaviour exists only as an example controller. Richer hostile behaviour
and recovery are among the [open questions](OPEN_QUESTIONS.md).

## 6. Resources and progression

**Agreed:** progression combines discovery and invention, increasingly
favouring invention as the player advances.

**Proposed:** four reward categories provide a useful starting model:

- Matter: manufacture, build and repair.
- Energy: operate units, facilities and gates.
- Information: maps, observations, experimental evidence and enemy models.
- Technology: recovered components, blueprints and capabilities.

Prefer useful new APIs and qualitatively different challenges over endless
numeric upgrades. Automating a solved problem should free time for new
problems, and should not increase the grind.

**Proposed:** early progression recovers existing components; midgame
combines and specializes them; advanced research invents new capabilities.
Information can arrive by transmission without a physical return.
Distinguish observations, hypotheses, estimates and experimentally
verified claims. Exact economy, research rules and resource accounting
remain open.

**Built today:** matter and energy. Units gather matter, spend energy to
move and extract, and the base turns matter into new units from one fixed
recipe. Information and technology are not modelled as rewards, and there
is no research.

## 7. Laboratory

The laboratory is the part of the game where a player tests software
against simulated worlds instead of the live one.

**Agreed:** run large batches of experiments, compare controllers and
iterate. Simulation and replay are core gameplay.

**Proposed:** benchmark candidates against matched seeds and starting
states; compare survival, resource recovery, discoveries, time and energy
rather than assuming one metric is universally best. Laboratory models may
be incomplete, so an accelerated experiment need not reveal undiscovered
facts about the live world. Research and exploration improve model
fidelity. Avoid making laboratory capacity an arbitrary waiting mechanic.
Live world truth and experimental world state must remain separate.

**Built today:** the rules replay deterministically from the same
starting state and recorded inputs. The repository's example programs
compare controllers under matched conditions. These are developer tools.
There is no player laboratory yet.

## 8. Engineering backlog

**Agreed:** the player can flag a problem or idea for later investigation,
especially during quick check-ins. Treat this as useful workflow support
and keep it secondary to the game's main mechanics.

**Proposed:** tasks link to incidents, logs, expedition IDs, controller
versions and experiment results. Agents can investigate, propose changes
and benchmark them. Later, programmatic monitoring could file tasks. A
simple list is sufficient initially; no external issue tracker is
required.

**Built today:** a list of notes stored with the world, managed with
`axium backlog`. A note has a title, a description, an open or closed
state and free-text references. See
[Backlog notes](PLAYER.md#backlog-notes).

## 9. Extensibility and evolution

**Agreed:** as a long-term ambition, code may eventually change the game
dynamics themselves. We want a world capable of developing beyond its
original authored mechanics. The inspiration is extensible languages and
metaprogramming, including Perl 6/Raku; this is not a requirement to use
Raku.

**Proposed:** distinguish behaviour (what entities do), capabilities (what
they can do), and metarules (what interactions are possible). The game's
own components should exercise the same extension model we might
eventually expose to players. A trusted [kernel](KERNEL.md), the small
core that advances the world one tick at a time, enforces isolation and
invariants; arbitrary player code must not gain unrestricted engine
authority. Gates could provide contained experimental worlds for novel
mechanics before any migration to the home world. Selection, validation
and governance of rules are unresolved.

**Built today:** the game's own rules are defined as components and
actions in a trusted registry, and the kernel runs that registry's
transition function. Players cannot add or change rules.

## 10. Time and player availability

**Agreed:** the world continues independently of the player; the game
should respect player time. No artificial need for constant attention.

**Proposed:** distinguish real-world scheduling, logical simulation ticks,
expedition time and accelerated laboratory time. A quick check-in can flag
an incident, while a long session can build a new controller. Avoid
arbitrary construction delays. World pacing, offline policies and server
resource budgets are open.

**Built today:** the server ticks the world at an interval the operator
sets, with or without the player. World time stops while the server is
stopped and does not catch up afterwards. There is no expedition time or
laboratory time.

## 11. Principles to keep

The world defines capabilities and consequences; players define success.
The interesting failures are engineering problems: a stranded unit can be
powered but waiting for impossible contact, a blind expedition can return
using remembered terrain, and an intact hostile can be immobilized without
being destroyed. Do not impose arbitrary code-size restrictions, mandatory
kill conditions or omniscient player UI.

Software development belongs in an independent civilization repository.
The game owns authoritative state. Player knowledge is an observation, a
report, a remembered fact or an explicit management receipt (the server's
acknowledgement of a deployment or other management request); it is never
world truth. Host execution limits are not gameplay limits or security
isolation.

The initial policies are deliberately small. Conservative contention,
fixed recipes, fixed radio payloads and binary damage thresholds are
revisable ruleset choices and are not laws of the generic kernel. Keep
evidence of trade-offs rather than optimizing or generalizing prematurely.
