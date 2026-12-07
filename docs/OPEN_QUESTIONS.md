# Open questions

Do not treat these as requirements. Resolve only the questions needed for the next playable slice. Record decisions in DECISIONS.md.

## Before or during the first slice

- How should combat, occupant removal, terrain changes and hardware updates interact with movement? [Resource rules](RESOURCES.md) now define movement, extraction, transfers, charging and spawning admission. Swaps and movement chains remain blocked. Revisit those restrictions when gameplay needs them; ownership and combat fairness remain open.
- How should damage, disabled components and conditional capabilities extend the present component-presence model? How should multiplayer ownership extend the current trusted deployment-to-entity binding?
- How should starting resources, power infrastructure and later upgrades evolve beyond the [initial gathering and manufacturing loop](RESOURCES.md)? Its constants are demonstration choices, not permanent balance.
- How should relays, radio power, interference, remote software updates and additional sensors extend the [current observations](CONTROLLERS.md) and [direct radio](COMMUNICATIONS.md)? Preserve recipient isolation and player inference from messages; do not add authoritative topology or base-connectivity flags.
- How should the initial JSON subprocess contract evolve for other transports? What durable snapshot/journal schema, canonical state hash and cross-version replay policy should we use? Local tooling is selected in D035; in-memory engine snapshots and controller Sessions are not storage formats.
- What default live tick cadence should we use? World time pauses during downtime; laboratory execution is accelerated.
- How will we demonstrate a satisfying first combat encounter without overbuilding combat?

### Combat integration (0.8)

The following questions refine the existing combat and damage work; they
are not ratified mechanics or a second backlog.

- What minimal hostile behaviour and offensive capability make an
  encounter worth investigating? Should attacks target a unit or a
  particular component, and how should damage reach hardware?
- What makes the default central base protected: immunity to attacks,
  immunity to destruction, or another rule? Can its services be disabled?
  Keep optional vulnerability separate from the protected default.
- When are attack eligibility, range, energy, movement, physical resource
  operations and radio sends evaluated? Can an actor disabled or destroyed
  during resolution still carry out an admitted action? Define mutual
  attacks and competing damage without accidental submission-order
  initiative. Existing all-contender rejection and action allowances are
  ruleset policies, not immutable kernel laws.
- How do damaged cameras, radios, locomotion and other hardware affect
  capabilities, observations, action availability and player fallback?
  Distinguish installed hardware from operational eligibility.
- When computational hardware stops functioning, should its controller
  deployment suspend, terminate or retain a recoverable checkpoint?
  Which memory is preserved, and what can legitimately be recovered?
  Physical computation is a design direction, not a requirement to
  introduce simulated instruction limits or storage loss in 0.8.
- How should individually recoverable hardware eventually carry identity,
  condition and provenance? Distinguish removal from destruction and
  possession from manufacturing knowledge. Defer transferable component
  inventories until the gameplay requires them.
- What happens to a pending message if its sender or recipient is
  destroyed, or a radio becomes disabled before delivery? Preserve the
  distinction between send acceptance and delivery.
- On entity loss, what happens to its deployment, memory, position,
  battery, cargo, components and outstanding messages? What survives as
  wreckage, recoverable resources or legitimate records? Keep accounting,
  stable identities and transactional replay explicit; do not reveal
  hidden destruction through remote telemetry or failure reasons.
- What may an attacker observe about targets, damage and kills? What
  information survives locally versus at the base? A player-visible
  postmortem must not become a privileged world query.
- Which repairs, salvage and rescue behaviours belong in the first
  encounter, and which should remain deferred? Test meaningful retreat
  and loss, not only victory.

- Which interactions permit recovering material or hardware from a
  still-existing entity? How should access, component condition, capacity
  and conservation constrain salvage, dismantling and pillage without
  requiring a universal defeated state?
- For future technology discovery, what can hardware inspection,
  recovered memory or software artifacts reveal? How are simulated
  artifacts represented and analyzed without granting access to host
  files, secrets or unrestricted execution?

See the related entries in [TODO](../TODO.md), particularly mixed-world
resolution, damaged hardware availability, entity-loss lifecycle and
in-flight messages. Record concrete choices in the decision log when
resolved.

## After the initial loop

- How are transient realms generated, how long do they exist, and what happens to entities left behind?
- Which discoveries improve laboratory fidelity and how can hypotheses be represented without leaking hidden truth?
- Which physical limits create interesting trade-offs? Are simulated storage, bandwidth or compute limits worthwhile? Keep these distinct from real host execution safety limits. How should player software be packaged and versioned independently of the engine as deployment tooling matures?
- What is preserved by the Obelisk, how often, and what does recovery cost? Can a player choose partial recovery?
- Can a previous civilization's remnants coexist with a new civilization? How is ownership handled?
- How does invention differ from assembling existing components? How do new rules enter shared worlds safely?
- How do autonomous AI civilizations operate, and what does multiplayer mean in a continuously ticking world?
- What setting, visual style, story and public game title best suit the mechanics?
- Is the laboratory itself resource-limited or primarily an unrestricted engineering tool?
- What are the right difficulty and offline policy options beyond base vulnerability?

## Guardrail

Avoid turning intriguing speculative ideas into mandatory milestones. Prototype, play, gather evidence, decide. Preserve the ability to change our minds.
