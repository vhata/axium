# Architecture — proposed

No implementation stack has been selected. These are recommended architectural constraints to validate through the first vertical slice, not a mandate to build a generic engine before building gameplay.

## Simulation kernel

Use logical ticks and explicit state transitions. Given the same initial snapshot, ruleset, random seeds and accepted action sequence, the world should reproduce the same outcomes. Define deterministic ordering for simultaneous actions, component updates, events and RNG use. Do not let wall-clock time leak into simulation rules. Live scheduling determines when ticks run, not what they mean.

Player code itself may be nondeterministic; replay must therefore record accepted inputs/actions, not rely solely on rerunning arbitrary code. Version rules, scenarios, controller builds and state schemas. Benchmarking controllers may additionally require seeded controller randomness and controlled external inputs.

Keep the simulation headless, with a lightweight server scheduler, persistence and interfaces around it. Both the live world and laboratory should use the same transition machinery where possible. A lab model can use a deliberately different ruleset representing player knowledge. Laboratory runs must never mutate the live world or leak hidden live-world information.

## Components and rules

Entities have stable identities, state and attached components. Components advertise capabilities, define action validation and produce effects or events through a governed interface. Prefer a small registry and explicit contracts over an elaborate generic ECS framework at this stage. Avoid game-specific classes such as Scout or Tank in the kernel.

The authority validates actions against current component availability, energy, range, ownership and other applicable rules. A declared capability is not proof that its invocation will succeed. Controllers must cope with damage and changes between observation and action.

Build standard mechanics through a coherent extension interface, but do not expose unrestricted rule code to players. Future player-authored mechanics will require versioning, resource accounting, isolation, validation, permissions and a migration policy. Do not implement that system before gameplay demonstrates a need.

## Boundaries and data flow

```mermaid
flowchart TD
  P[Player or coding agent] --> S[Deployment and management API]
  S --> C[Controller runtime]
  C -->|Proposed actions| E[Authoritative simulation]
  E -->|Filtered observations| C
  E --> W[World snapshots and event journal]
  E --> V[Player-visible telemetry projection]
  V --> UI[Browser spectator and analysis UI]
  V --> P
  L[Laboratory runner] --> M[Isolated scenario simulation]
  P --> L
  M --> R[Experiment reports]
  R --> P
```

The UI is not a privileged channel into hidden state during normal play. Debug tooling for game developers is distinct from the player interface. Enforce observation permissions on the server, not merely by hiding fields in the client. Controller-to-base messaging is subject to simulated communication constraints. Distinguish simulation execution location from logical location: a unit controller can run on a server while receiving only onboard observations.

## Controller runtime

Proposed initial interface: a versioned controller receives a bounded observation and returns one or more action intents. Explicit local memory may persist between ticks. A base controller receives only messages and observations available to the base; unit controllers retain local autonomy. A disconnected unit must continue without remote requests, unless its own software fails to handle the situation.

Provide examples, a CLI/SDK and structured errors. Python is an attractive initial SDK, but neither it nor any framework is committed. Keep transport and language choices separable from the protocol.

For a local trusted prototype, controllers may be trusted subprocesses or functions with clearly documented limitations. Before accepting arbitrary remote code, use real process/container or equivalent isolation, resource limits, restricted filesystem/network access and secrets separation. An application-level API filter alone is not a sandbox. CPU/time limits protect the host and should be generous and predictable; avoid arbitrary source-code caps.

## Persistence, replay and observability

Proposed: periodic authoritative snapshots plus a durable ordered action/event journal. Store seed, ruleset version, initial state, tick, action results and controller version identifiers. Define restart and crash recovery semantics, including whether missed wall-clock ticks are skipped or caught up. Verify replay via canonical state hashes. Provide player-filtered telemetry and replay; avoid exposing privileged journals to players.

The Obelisk is a distinct player-facing archive, not a substitute for operational server backups or a database restore. Its snapshot contents and recovery semantics are gameplay decisions.

## Experiments

Run independent scenarios from comparable starting states and matched seed sets. Report sample counts, distribution and failure modes alongside averages; distinguish tuning seeds from held-out evaluation seeds. Parallelize when useful, without sharing mutable state across trials. Provide machine-readable outputs and the ability to replay an interesting failure. A benchmark should not modify the live world's resources, progression or random state.

## Deployment and scale

First target a single local or self-hosted server with one player. Keep the UI thin, and avoid premature distributed architecture. Choose storage, framework, transport, language, tick rate and hosting only after reviewing requirements and trade-offs. Multi-player trust, availability, world sharding, autonomous AI opponents and arbitrary extensions are later concerns.
