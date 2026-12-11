# Open questions

This page lists design choices Axium has not made yet, with the reason
each is still open. It is for contributors and for anyone curious about
where the design is unsettled. Nothing here is a requirement or a
commitment, and most of it concerns features that are not built:
[What exists today](STATUS.md) lists what is.

A question is answered when the gameplay that needs it is built. The
answer then goes in the [decision log](DECISIONS.md) and the question
leaves this page. Only the questions the next playable step needs should
be resolved.

## For the first playable version

The [roadmap](ROADMAP.md) calls the first playable version First Contact.
These questions bear on finishing it.

- **How should saved worlds move between versions of Axium, and how
  should replay work across versions?** One upgrade path exists, from a
  single older build ([Upgrade from an older world](UPGRADING.md)). There
  is no general policy, and a world made by the current code cannot yet
  be upgraded. Any future migration must preserve the recorded action,
  message-transport and deployment boundaries.
  [Persistence internals](PERSISTENCE.md) defines the current format.
- **What default live tick cadence should real play use?** The server's
  five-second interval is recorded in the [decision log](DECISIONS.md) as
  a configurable development default and was not chosen as gameplay
  balance. World time pauses during downtime, and laboratory execution is
  to be accelerated.
- **How should starting resources, power infrastructure and later
  upgrades develop beyond gathering, manufacturing and recovery?** The
  present numbers were chosen to demonstrate the rules. Nobody has tuned
  them for play.
- **How should relays, radio power, interference, remote software updates
  and additional sensors extend direct radio?** Only direct messages
  within range exist. Whatever is added must keep each recipient's inbox
  private, and must leave a controller to infer the network from the
  messages it gets, with no flag from the game saying who is reachable.
- **Which encounters and controller improvements make the first loop
  enjoyable?** The fixed example worlds show that the rules behave as
  designed. They do not show that the game is fun or that any tactic is
  better in general. That needs play.

## After the first damage rules

The rules for [damage and repair](COMBAT.md) settle which parts can be
targeted, the order in which mixed actions resolve, base protection,
destruction, repair, what an observer sees and what happens to messages
in flight. [Ruleset internals](RULESETS.md#combat) has the engine detail
and the [decision log](DECISIONS.md) has the reasons. The questions below
go beyond those rules.

- **How should richer weapons, partial degradation and shielding change
  hardware damage, and which targetable surfaces should new sensors
  identify?** A part currently works or does not, and one weapon type
  exists.
- **When terrain or hardware can be removed, installed or transferred,
  how should that interact with occupancy at the start of a tick and with
  actions already admitted?** Nothing can be reconfigured yet. The present
  conservative conflict rules belong to the ruleset and can change; the
  kernel does not depend on them.
- **What voluntary vulnerability options create useful stakes?** They
  must not compromise the protected central base as the default, or
  demand constant attendance.
- **When computational hardware stops working, should the deployed
  software suspend, terminate or keep a recoverable checkpoint, and which
  memory could legitimately be recovered?** Physical computation is a
  design direction with no implementation. It does not call for
  instruction limits or storage penalties.
- **How should individually recoverable hardware carry identity,
  condition and provenance?** Removal differs from destruction, and
  possessing a part differs from knowing how to make one. Transferable
  inventories are deferred until gameplay needs them.
- **What enables physical energy transfer, rescue of intact units with
  empty batteries, or recovery from entities that are incapacitated but
  not destroyed?** Today matter can be recovered only from wreckage. Any
  answer must keep capability, proximity and access requirements and
  conserve material, without needing a universal defeated state.
- **What could hardware inspection, recovered memory or software
  artifacts eventually reveal?** Whatever is modelled must not give
  access to arbitrary host files, secrets, executable paths or
  unrestricted execution.
- **How should ownership and restricted infrastructure affect combat,
  repair, resources and recovery when competing civilizations arrive?**
  There is one civilization per world now, so nothing has had to decide
  this.

## After the first playable version

- **How are transient realms generated, how long do they exist, and what
  happens to entities left behind?** Gates (doorways from the home world
  into temporary expedition worlds) are agreed in principle and have no
  design in detail.
- **Which discoveries improve laboratory fidelity, and how can hypotheses
  be represented without leaking hidden truth?** The laboratory, where
  players will run simulated trials, is not built.
- **Is the laboratory itself resource-limited, or mainly an unrestricted
  engineering tool?** Limits could add decisions or could add waiting,
  and waiting is something the design wants to avoid.
- **Which physical limits create interesting trade-offs? Are simulated
  storage, bandwidth or compute limits worthwhile?** These need evidence
  of fun first. They must stay distinct from the real limits the host
  places on a controller for safety.
- **How should player software be packaged and versioned independently
  of the engine as deployment tooling matures?** Today a published
  controller is a single source file with a name and version. Nothing
  yet covers a controller that needs more than that.
- **What does the Obelisk preserve, how often, and what does recovery
  cost? Can a player choose partial recovery?** The Obelisk is the
  planned in-game archive of a civilization's progress. That it exists is
  agreed; its contents are not.
- **Can a previous civilization's remnants coexist with a new
  civilization, and how is ownership handled?** This depends on the
  Obelisk and on ownership rules, both undecided.
- **How does invention differ from assembling existing components, and
  how do new rules enter shared worlds safely?** Rules that players can
  change are a long-term ambition without a mechanism.
- **How do autonomous AI civilizations operate, and what does multiplayer
  mean in a continuously ticking world?** Both are future scope.
- **What setting, visual style, story and public title best suit the
  mechanics?** The mechanics are being settled first.
- **What are the right difficulty and offline policy options beyond base
  vulnerability?** This needs experience of leaving a world running
  unattended.

## Guardrail

Avoid turning intriguing speculative ideas into mandatory milestones.
Prototype, play, gather evidence, decide. Preserve the ability to change
our minds.
