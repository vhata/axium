# Vision

This page describes the game Axium is meant to become. It is for anyone
deciding whether the project interests them, and for contributors who need
to know what the work is aiming at. Most of what it describes is not built
yet: [What exists today](STATUS.md) lists what is, and the
[roadmap](ROADMAP.md) gives the planned order.

## The player fantasy

Be the architect of an increasingly sophisticated autonomous civilization,
starting with almost nothing. Build systems, deploy them, observe their
consequences, learn, and iterate. The engineering is the gameplay, not a
shortcut around it.

Axium combines the programmable autonomy of the programming game Screeps,
the combat and discovery of an RPG, and the repeatable risk and reward and
persistent progression of a roguelite, a game of repeated risky runs in
which some progress carries over between them. It is not intended to be a
conventional roguelike with mandatory permadeath or a succession of
completely isolated runs.

## The experience

This is the kind of session the game is aiming for.

A player sends a squad through a gate, which connects the home world to a
temporary expedition world. Communications fail unexpectedly.
The squad's locally deployed survival policy takes over. Some units
return, one is missing, and their telemetry reveals a flaw. The player
records an investigation in the engineering backlog, asks an AI coding
agent to improve the controller, runs 1,500 comparable simulations, reviews
trade-offs, and deploys the next version. Resources and discoveries from
the expedition enable a new component, opening an entirely new programming
problem.

The scenario is an illustration. It does not promise a scripted tutorial
or particular timing.

Parts of it can be done today. A player can write a
[controller](CONCEPTS.md#controllers), deploy it, replace it with a better
version and keep backlog notes with the world. The rules for losing radio
contact exist and run in an [example program](COMMUNICATIONS.md#see-it-run).
Gates, expedition worlds, telemetry from past ticks and the batch
simulations are planned.

## Design pillars

- **Persistence:** the world and the player's accumulated work outlast
  individual missions.
- **Autonomy:** software controls entities; player presence is not needed
  for execution.
- **Experimentation:** reproducible trials, analysis and benchmarking are
  gameplay.
- **Meaningful failure:** losses produce learning, consequences and new
  opportunities rather than erasing a run.
- **Emergence:** interacting systems generate situations we did not author
  individually.
- **Evolution:** progress moves from discovering existing capabilities to
  inventing new ones, potentially including mechanics themselves.
- **Escalating complexity:** solving a problem frees the player to solve a
  qualitatively different one; avoid repetitive grind and arbitrary
  waiting.
- **Agent-native:** writing code through an agent is legitimate play.
  Provide machine-readable interfaces, logs and documentation.
- **Asynchronous play:** the game should accommodate a brief check-in, an
  evening of engineering or an extended absence without demanding
  attention.
- **Graceful degradation:** design for imperfect information, damaged
  hardware, stale data and network partitions.

## The three loops

The game is meant to turn on three loops. The table says how much of each
can be played now.

| Loop | What the player does | Today |
| --- | --- | --- |
| Expedition | Deploy, explore, fight, gather, extract or lose the squad. | Partly built. In the starter world a unit leaves the base, gathers and returns, or runs out of energy on the way. Fighting and radio run only in example programs. There are no gates. |
| Laboratory | Inspect results, formulate hypotheses, test software and compare strategies. | Planned. A player can test a controller by hand, but there is no tool for running and comparing many trials. |
| Civilization | Build infrastructure, manufacture units, expand knowledge and discover new capabilities. | Partly built. The base stores matter, recharges units and manufactures one fixed design of unit. There is no research and nothing new to discover. |

These loops reinforce each other. Both software quality and in-world
capabilities should matter: a stronger civilization opens new programming
problems, while better software enables the civilization to survive and
expand. A controller should not solve the entire game forever; success
should introduce new environments, scale and challenges.

[Gameplay scenarios](GAMEPLAY_SCENARIOS.md) gives concrete examples of the
intended experience, and [Game design](DESIGN.md) sets out the design
behind them.

## Non-goals

Axium is not initially an MMO, a graphics demo, a coding puzzle with
predetermined answers, or a contest in source-code compression. It should
not require players to remain online to prevent disaster.

Autonomous AI civilizations and rule evolution are exciting future
directions. The first playable version, which the [roadmap](ROADMAP.md)
calls First Contact, does not depend on them.
