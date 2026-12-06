# Open questions

Do not treat these as requirements. Resolve only the questions needed for the next playable slice. Record decisions in DECISIONS.md.

## Before or during the first slice

- How should combat, occupant creation/removal, terrain changes and hardware updates interact with movement within one tick? The initial [spatial policy](SPATIAL.md) uses tick-start occupancy and rejects all destination contenders; swaps and movement chains remain blocked. Revisit these restrictions when gameplay needs them rather than treating illustrative sequential resolution as a general policy. Ownership and combat fairness remain open.
- How should damage, disabled components and conditional capabilities extend the present component-presence model? How should multiplayer ownership extend the current trusted deployment-to-entity binding?
- What are the starting resources, return rewards and meaningful first upgrade?
- How should sensors and communication extend the initial own-state [observations and memory contract](CONTROLLERS.md)? How do messages cross a simulated network?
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
