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
