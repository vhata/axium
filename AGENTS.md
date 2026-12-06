# Instructions for coding agents working on Axium

Read README.md and docs/VISION.md before substantive work; consult DESIGN.md, ARCHITECTURE.md, DECISIONS.md and ROADMAP.md for the relevant task. These documents are the source of current project intent, not proof that any feature has been implemented.

## Development priorities

- Build playable vertical slices; do not implement future ambitions merely because they appear in documentation.
- Treat accepted decisions as constraints. Proposed designs are candidates; record material changes and their rationale. Ask or explicitly surface trade-offs when a decision would alter the game's identity.
- Keep the engine headless and deterministic where practical. Test seed reproducibility and action-trace replay.
- Separate authoritative state from player-visible observations. Never bypass fog of war or simulated disconnection for convenience in player APIs.
- Keep controllers independent of engine internals and components discoverable. Do not hard-code unit classes.
- Do not impose source-size caps or contrived programming restrictions. Operational constraints should create interesting decisions, not tedious work.
- Keep example controllers readable; use them as actual playable software and regression cases.
- Do not mistake a trusted local prototype for an untrusted-code sandbox. Document limitations. Never run arbitrary external code with engine privileges or expose secrets.
- Avoid gratuitous abstractions, frameworks, dependencies and distributed infrastructure. Prefer small testable changes.

## Workflow

For a nontrivial task: state the intended change and relevant assumptions, implement the smallest useful increment, run appropriate tests, report results and limitations, and update documentation when behaviour or decisions change. Preserve unresolved issues in OPEN_QUESTIONS.md or a backlog rather than silently inventing product policy.

For gameplay experiments: record controller versions, scenario/ruleset versions, seed sets, sample size, metrics and known limitations. Compare candidates under equivalent conditions; do not cherry-pick seeds or equate a simulation win with live-world certainty.

## Important separation

There are two kinds of code: the game implementation and the player's controller software. The latter must use only legitimate gameplay interfaces. A strategy that succeeds by reading authoritative state, changing engine internals or bypassing game constraints is not a valid demonstration of player success.

## Current status

Pre-implementation. First Contact is the proposed first milestone. The architecture is ratified (D023–D034); Python, SQLite, FastAPI and Docker Compose are selected. Wire schemas, precise tick resolution and storage formats remain to be defined. Start with the smallest playable increment of Slice A, not the full roadmap.
