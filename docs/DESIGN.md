# Game design

See [Gameplay scenarios](GAMEPLAY_SCENARIOS.md) for illustrative experiences and design tests. This is a living design. **Agreed** denotes direction explicitly endorsed in discussion; **proposed** denotes a candidate implementation or refinement; **future** denotes an ambition not required for the initial release.

## 1. World and gates

**Agreed:** Axium is a continuous persistent world, ticking on a server whether the player is present or not. The base physically exists within it. Gates connect it to ephemeral roguelite expedition worlds, while the home world remains persistent and consequential.

**Proposed:** resources deplete, enemies move, infrastructure can be damaged, and previous expeditions leave physical traces. Gates are world objects, not merely menu entries. They may have different destinations, opening windows, energy costs, traversal restrictions or communication properties. A gate closing behind a squad may leave it missing rather than necessarily dead. Some destinations could themselves persist. Exact lifecycle rules remain open.

**Future:** independently operating AI civilizations, evolving ecology, competing players, player-authored environments and worlds with different fundamental rules.

## 2. Civilization and base

**Agreed:** a central base is indestructible by default; optional vulnerability allows a higher-stakes civilization. The player need not be online to keep the simulation running. The Obelisk periodically archives civilization progress, permitting recovery after destruction or a new game, or an entirely fresh start at the player's discretion.

**Proposed:** peripheral installations, units, relays and outposts remain vulnerable even with a protected core. The base supports manufacturing, energy, storage, research, communications and deployment. Players can choose conservative policies before absences rather than being forced to monitor it. An archive preserves knowledge, source versions, technology and records, not necessarily physical inventories, units or territory. The exact archived fields, cadence and recovery economy are open. Old civilizations may leave ruins or still-running units in the same world, rather than rewinding time.

## 3. Units and capabilities

**Agreed:** units are assembled from components rather than fixed character classes. Components expose APIs; a unit without a sensor cannot invoke its sensing capability. Hardware and software design reinforce each other. Avoid constraints that merely make coding unpleasant, particularly source-code size caps.

**Proposed example components (not API contracts):**

| Component | Example capability |
|---|---|
| Locomotion | move, stop |
| Camera | observe nearby visible features |
| Radar | scan at range |
| Radio | send and receive messages |
| Manipulator | pick up, drop, interact |
| Weapon | attack |
| Mining tool | extract |
| Repair module | repair |
| Cargo | store and retrieve material |
| Fabricator | construct |
| Energy transfer | transfer energy |

Compatible component variants can implement the same interface with different characteristics. Damage may disable an API at runtime; controllers should be able to discover capabilities dynamically. Physical slots, mass, action rates, energy, sensor and radio ranges create useful trade-offs. Data storage and compute budgets are open; don't introduce them purely for realism or encourage minification. Scouts, combat and support units should emerge from configurations, not be hard-coded classes.

**Agreed direction:** computational hardware can itself be a physical
capability. Losing the ability to execute software may leave an otherwise
intact entity inert; loss of communications alone must not stop its local
controller. This is not a reason to impose source-code limits or require
players to manage CPU cycles. The implementation and timing of computation
damage, recovery and data retention remain open.

**Proposed future direction:** recoverable hardware may become individually
identifiable physical items with condition and provenance, transferable
between entities. Possessing one recovered component need not imply
knowing how to manufacture another. Avoid a premature general inventory
or component-identity redesign before gameplay needs it.

## 4. Software, communications and resilience

**Agreed:** player-written or agent-assisted software autonomously directs units. Communication loss and onboard fallback are central to the experience. A disconnected unit cannot simply continue receiving remote commands or expose live telemetry magically.

**Proposed:** base-side orchestration and unit-local controllers may coexist. A unit has last-known instructions and locally available observations. Communication can have range, latency or bandwidth limits. Relays extend coverage; units can exchange messages or store-and-forward reports. A player may implement survival, rendezvous, retreat or rescue protocols. Damaged sensors and intermittent links produce real operational consequences. Software versions and deployments should be traceable. The implemented [controller contract](CONTROLLERS.md) and [direct radio mechanics](COMMUNICATIONS.md) support independent execution, delayed addressed messages and player-written heartbeat/return policies. Richer relays and store-and-forward protocols remain future work. Remote software updates should respect simulated connectivity; the current runtime supports trusted local deployment only.

## 5. Expeditions, risk and combat

**Agreed:** expeditions into the home world and through gates provide combat, exploration, resources and discovery. Failure should be meaningful rather than a complete reset.

**Proposed:** units may retreat, become stranded, lose equipment, be damaged or destroyed. A surviving unit may recover a teammate's cargo. Telemetry already transmitted can outlive a squad. Failed missions may create rescue objectives or leave physical evidence. Objectives can include mapping, mining, investigating anomalies and recovery as well as fighting. The initial [movement](SPATIAL.md), [resource](RESOURCES.md) and [radio](COMMUNICATIONS.md) contracts are implemented. The initial [combat and recovery](COMBAT.md) contract implements binary component availability, damage, structural failure, finite wreckage recovery and basic repair; richer hostile behaviour and recovery remain open. Combat should challenge player software through imperfect knowledge, risk assessment and graceful degradation rather than merely increasing damage statistics. The central base's default protection remains an agreed constraint; the combat scenario implements it with an explicit Protection component. See [Open questions](OPEN_QUESTIONS.md) for remaining choices beyond the initial combat contract.

**Agreed direction:** the world defines interactions and consequences;
player software defines objectives and success. Destruction is not the
purpose of combat. Removing locomotion might suffice to secure access to
a deposit, even if the immobilized entity can still observe, communicate
or attack. Do not require a universal defeated flag, kill counter or
victory condition for interactions to be useful.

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

## 6. Resources and progression

**Agreed:** progression combines discovery and invention, increasingly favouring invention as the player advances. **Proposed:** four reward categories provide a useful starting model:

- Matter: manufacture, build and repair.
- Energy: operate units, facilities and gates.
- Information: maps, observations, experimental evidence and enemy models.
- Technology: recovered components, blueprints and capabilities.

Prefer useful new APIs and qualitatively different challenges over endless numeric upgrades. Automating a solved problem should free time for new problems, not merely increase the grind.

**Proposed:** early progression recovers existing components; midgame combines and specializes them; advanced research invents new capabilities. Information can arrive by transmission without a physical return. Distinguish observations, hypotheses, estimates and experimentally verified claims. Exact economy, research rules and resource accounting remain open.

## 7. Laboratory

**Agreed:** run large batches of experiments, compare controllers and iterate. Simulation and replay are core gameplay.

**Proposed:** benchmark candidates against matched seeds and starting states; compare survival, resource recovery, discoveries, time and energy rather than assuming one metric is universally best. Laboratory models may be incomplete, so an accelerated experiment need not reveal undiscovered facts about the live world. Research and exploration improve model fidelity. Avoid making laboratory capacity an arbitrary waiting mechanic. Live world truth and experimental world state must remain separate.

## 8. Engineering backlog

**Agreed:** the player can flag a problem or idea for later investigation, especially during quick check-ins. Treat this as useful workflow support, not as the game's primary mechanic.

**Proposed:** tasks link to incidents, logs, expedition IDs, controller versions and experiment results. Agents can investigate, propose changes and benchmark them. Later, programmatic monitoring could file tasks. A simple list is sufficient initially; no external issue tracker is required.

## 9. Extensibility and evolution

**Agreed ambition:** code may eventually change the game dynamics themselves. We want a world capable of developing beyond its original authored mechanics. Inspired by extensible languages and metaprogramming (including Perl 6/Raku), not a requirement to use Raku.

**Proposed:** distinguish behaviour (what entities do), capabilities (what they can do), and metarules (what interactions are possible). The game's own components should exercise the same extension model we might eventually expose to players. A trusted kernel enforces isolation and invariants; arbitrary player code must not gain unrestricted engine authority. Gates could provide contained experimental worlds for novel mechanics before any migration to the home world. Selection, validation and governance of rules are unresolved.

## 10. Time and player availability

**Agreed:** the world continues independently of the player; the game should respect player time. No artificial need for constant attention.

**Proposed:** distinguish real-world scheduling, logical simulation ticks, expedition time and accelerated laboratory time. A quick check-in can flag an incident, while a long session can build a new controller. Avoid arbitrary construction delays. World pacing, offline policies and server resource budgets are open.

## 11. Principles to keep

The world defines capabilities and consequences; players define success.
The interesting failures are engineering problems: a stranded unit can
be powered but waiting for impossible contact, a blind expedition can
return using remembered terrain, and an intact hostile can be immobilized
without being destroyed. Do not impose arbitrary code-size restrictions,
mandatory kill conditions or omniscient player UI.

Software development belongs in an independent civilization repository.
The game owns authoritative state; player knowledge is an observation,
report, remembered fact or explicit management receipt, not world truth.
Host execution limits are not gameplay limits or security isolation.

The initial policies are deliberately small. Conservative contention,
fixed recipes, fixed radio payloads and binary damage thresholds are
revisable ruleset choices, not laws of the generic kernel. Keep evidence
of trade-offs rather than optimizing or generalizing prematurely.
