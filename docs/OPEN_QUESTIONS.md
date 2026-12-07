# Open questions

Do not treat these as requirements. Resolve only the questions needed for the next playable slice. Record decisions in DECISIONS.md.

## Before or during the remaining first slice

- How should future durable schema/rules/protocol migrations and cross-version replay work? [Persistence](PERSISTENCE.md) defines the current format, canonical hashes and same-implementation recovery; unsupported versions fail explicitly. Preserve recorded action, transport and deployment boundaries during any future migration.
- What default live tick cadence should we use? World time pauses during downtime; laboratory execution is accelerated.
- How should starting resources, power infrastructure and later upgrades evolve beyond the initial gathering, manufacturing and recovery loops? Their constants are demonstration choices, not permanent balance.
- How should relays, radio power, interference, remote software updates and additional sensors extend current direct radio? Preserve recipient isolation and inference from messages rather than authoritative topology flags.
- Which encounters and controller improvements make the first loop enjoyable? Fixed synthetic examples establish behavior, not a satisfying game or general tactical superiority.

### Beyond the initial damage and recovery contract

[Combat](COMBAT.md) records the implemented component targeting, mixed-action
ordering, explicit protection, structural failure, repair, observation and
in-flight-message policies. D068–D075 record the consequential choices.
The following are future questions, not additional 0.8 requirements:

- How should richer offensive capabilities, partial degradation and shielding change hardware damage? Which targetable surfaces should new sensors legitimately identify?
- When terrain or hardware can be removed, installed or transferred, how should those changes interact with starting occupancy and admitted operations? Existing conservative conflict rules are ruleset policies, not immutable kernel laws.
- What voluntary vulnerability options create useful stakes without compromising the protected central-base default or demanding constant attendance?
- When computational hardware stops functioning, should its deployment suspend, terminate or retain a recoverable checkpoint? Which memory could legitimately be recovered? Physical computation is a design direction, not an instruction-limit or storage-penalty requirement.
- How should individually recoverable hardware carry identity, condition and provenance? Distinguish removal from destruction and possession from manufacturing knowledge; defer transferable inventories until gameplay needs them.
- What enables physical energy transfer, rescue of intact depleted units, or recovery from incapacitated surviving entities? Preserve capabilities, proximity, access and material conservation without requiring a universal defeated state.
- What could hardware inspection, recovered memory or software artifacts eventually reveal? Model artifacts without access to arbitrary host files, secrets, executable paths or unrestricted execution.
- How should ownership and restricted infrastructure affect combat, repair, resources and recovery when competing civilizations arrive?

See [TODO](../TODO.md) for deferred work and resolve concrete choices in the
decision log when their gameplay is implemented.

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
