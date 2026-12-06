# Open questions

Do not treat these as requirements. Resolve only the questions needed for the next playable slice. Record decisions in DECISIONS.md.

## Before or during the first slice

- What is the simplest spatial representation: square grid, hex grid, graph or continuous coordinates?
- How are ticks, simultaneous actions, conflicts and deterministic ordering defined?
- What are the minimal component/action contracts, and how do damage and capability loss work?
- What are the starting resources, return rewards and meaningful first upgrade?
- What does a controller observe, how does local memory work, and how do messages cross a simulated network?
- What language, persistence mechanism, API transport and local development workflow should we choose?
- How fast should live ticks run, what happens on server downtime, and how do we separate laboratory time from live time?
- How will we demonstrate a satisfying first combat encounter without overbuilding combat?

## After the initial loop

- How are transient realms generated, how long do they exist, and what happens to entities left behind?
- Which discoveries improve laboratory fidelity and how can hypotheses be represented without leaking hidden truth?
- Which physical limits create interesting trade-offs? Are simulated storage, bandwidth or compute limits worthwhile?
- What is preserved by the Obelisk, how often, and what does recovery cost? Can a player choose partial recovery?
- Can a previous civilization's remnants coexist with a new civilization? How is ownership handled?
- How does invention differ from assembling existing components? How do new rules enter shared worlds safely?
- How do autonomous AI civilizations operate, and what does multiplayer mean in a continuously ticking world?
- What setting, visual style, story and public game title best suit the mechanics?
- Is the laboratory itself resource-limited or primarily an unrestricted engineering tool?
- What are the right difficulty and offline policy options beyond base vulnerability?

## Guardrail

Avoid turning intriguing speculative ideas into mandatory milestones. Prototype, play, gather evidence, decide. Preserve the ability to change our minds.
