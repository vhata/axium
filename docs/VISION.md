# Vision

## The player fantasy

Be the architect of an increasingly sophisticated autonomous civilization, starting with almost nothing. Build systems, deploy them, observe their consequences, learn, and iterate. The engineering is the gameplay, not a shortcut around it.

Axium combines the programmable autonomy of Screeps, the combat and discovery of an RPG, and the repeatable risk/reward and persistent progression of a roguelite. It is not intended to be a conventional roguelike with mandatory permadeath or a succession of completely isolated runs.

## The experience

A player sends a squad through a gate. Communications fail unexpectedly. Its locally deployed survival policy takes over. Some units return, one is missing, and their telemetry reveals a flaw. The player records an investigation in the engineering backlog, asks an agent to improve the controller, runs 1,500 comparable simulations, reviews trade-offs, and deploys the next version. Resources and discoveries from the expedition enable a new component, opening an entirely new programming problem.

This is an illustrative scenario, not a scripted tutorial or a commitment to particular timing.

## Design pillars

- **Persistence:** the world and the player's accumulated work outlast individual missions.
- **Autonomy:** software controls entities; player presence is not needed for execution.
- **Experimentation:** reproducible trials, analysis and benchmarking are gameplay.
- **Meaningful failure:** losses produce learning, consequences and new opportunities rather than simply erasing a run.
- **Emergence:** interacting systems generate situations we did not author individually.
- **Evolution:** progress moves from discovering existing capabilities to inventing new ones, potentially including mechanics themselves.
- **Escalating complexity:** solving a problem frees the player to solve a qualitatively different one; avoid repetitive grind and arbitrary waiting.
- **Agent-native:** writing code through an agent is legitimate play. Provide machine-readable interfaces, logs and documentation.
- **Asynchronous play:** the game should accommodate a brief check-in, an evening of engineering or an extended absence without demanding attention.
- **Graceful degradation:** design for imperfect information, damaged hardware, stale data and network partitions.

## The three loops

1. Expedition: deploy, explore, fight, gather, extract or lose the squad.
2. Laboratory: inspect results, formulate hypotheses, test software and compare strategies.
3. Civilization: build infrastructure, manufacture units, expand knowledge and discover new capabilities.

These loops reinforce each other. Both software quality and in-world capabilities should matter: a stronger civilization opens new programming problems, while better software enables the civilization to survive and expand. See [Gameplay scenarios](GAMEPLAY_SCENARIOS.md) for concrete examples of the intended experience. A controller should not solve the entire game forever; success should introduce new environments, scale and challenges.

## Non-goals

Axium is not initially an MMO, a graphics showcase, a coding puzzle with predetermined answers, or a contest in source-code compression. It should not require players to remain online to prevent disaster. Autonomous AI civilizations and rule evolution are exciting future directions, not prerequisites to the first playable version.
