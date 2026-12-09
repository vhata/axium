# Roadmap

## Milestone Zero — First Contact (proposed)

Build the smallest playable loop in which a player deploys a unit, observes a failure, improves the controller, benchmarks the change and redeploys. Avoid building a generalized game engine, MMO or extensive content library first.

### Slice A — Headless world and a first expedition

Increment 0.1 — simulation foundation:

- [x] Establish a Python 3.12 uv workspace, engine package boundary and shared automated checks.
- [x] Implement logical ticks, manual stepping and accelerated execution without wall-clock coupling.
- [x] Provide explicit trusted transitions, isolated seeded randomness and ordered internal events.
- [x] Test deterministic input-trace replay, in-memory snapshot continuation and failed-tick recovery.
- [x] Document implementation decisions and the boundary between kernel internals and future player APIs.

Increment 0.2 — entities, components and registered actions:

- [x] Add the rules workspace package without changing the simulation kernel.
- [x] Establish stable deterministic entity IDs and ordered immutable component state.
- [x] Register trusted typed component/action definitions with capability requirements.
- [x] Separate intents, prepared inputs and outcomes; handle expected rejections without losing a tick.
- [x] Demonstrate label/counter composition and action availability with readable illustrative rules.
- [x] Verify accepted-input replay, snapshot continuation, allocator/RNG behavior and failure semantics.

Increment 0.3 — grid world, movement and terrain:

- [x] Add immutable finite square terrain with reproducible seeded generation.
- [x] Compose positioned entities with locomotion components and registered four-direction movement.
- [x] Validate boundaries, obstacles, capabilities and occupancy through action outcomes.
- [x] Define deterministic tick-start movement conflicts, swaps and vacated-cell behavior.
- [x] Demonstrate the rules in a terminal-rendered world with trusted scripted intents.
- [x] Verify spatial replay, snapshot continuation and whole-tick failure rollback.

Increment 0.4 — controller protocol and runtime:

- [x] Add independent versioned JSON messages and trusted local subprocess execution packages.
- [x] Deploy explicit software identities/versions with independent instance memory.
- [x] Filter own-state observations and outcomes, bind proposal actors and preserve shared tick-start movement semantics.
- [x] Bound execution and output, clean up processes and report controller failures without aborting world ticks.
- [x] Publish world, memory and prior outcomes together; verify replay and continuation.
- [x] Demonstrate standalone autonomous wandering using observations, outcomes and local memory.

Increment 0.5 — sensors, observations and fog of war:

- [x] Register a typed camera with validated range and discoverable capability.
- [x] Project bounded tick-start terrain and minimal entities with deterministic occlusion.
- [x] Version the protocol deliberately while preserving own-state views without sensors.
- [x] Keep navigation and remembered maps in a separate standalone exploration controller.
- [x] Compare blind and sensor-informed runs with matched seeds and host-only coverage metrics.
- [x] Test hidden-state noninterference, availability, memory isolation and sensory replay/transactions.

Increment 0.6 — base, energy and resources:

- [x] Compose physical bases and finite deposits from stationary nonblocking components.
- [x] Add validated battery, cargo, extraction and storage state with explicit accounting.
- [x] Resolve extraction, delivery, charging, movement and spawning from shared starting state.
- [x] Manufacture an additional component-built unit using delivered matter.
- [x] Expose own resources and hardware-gated local contacts through protocol version 3.
- [x] Demonstrate autonomous gathering with a return reserve and a stranded reckless expedition.
- [x] Verify conservation, contention, allocation, filtering, replay and transactional failure.

Increment 0.7 — communications and disconnected autonomy:

- [x] Register typed finite-range Radio hardware with discoverable capability.
- [x] Deliver bounded addressed messages through physical reach and delayed logical ticks.
- [x] Allow one transmission alongside one physical action without weakening resource guarantees.
- [x] Expose recipient-only protocol-v4 inboxes without topology, delivery acknowledgements or true remote state.
- [x] Run independent base and expedition software with heartbeat loss detection and stale telemetry.
- [x] Demonstrate onboard return fallback and a matched wait-for-contact failure.
- [x] Preserve transport in snapshots, replay and whole-tick transactional publication.

Increment 0.8 — damage, combat and recovery:

- [x] Model installed integrity and operational hardware without universal entity health.
- [x] Admit component-directed attacks through legitimate current observations.
- [x] Complete admitted mixed operations before accumulating damage and structural failure.
- [x] Protect the central base explicitly; preserve optional vulnerable configurations.
- [x] Retire destroyed deployments and define pending-message endpoint loss.
- [x] Conserve finite wreckage matter and spend material on local base repair.
- [x] Compare autonomous avoidance, incapacitation and destruction at a guarded deposit.
- [x] Verify information boundaries, mutual attacks, recovery, replay and transactional failure.

These increments establish local exploration, acquisition, expansion,
physical communication, capability loss and recovery with autonomous
controllers. Increment 0.9a adds durable civilization progress and verified
restart recovery using those same interactions.

First Contact increment sequence (proposed sequencing from the design
reviews; adjust with evidence, not a claimable Docket queue):

| Increment | Scope and acceptance target |
| --- | --- |
| 0.9a — Durable persistence and transactional recovery | Recover complete authoritative sessions across process restarts; atomically commit ticks, controller continuation and messages; verify accepted-input replay without controller execution. |
| 0.9b — Production coordinator, live server and tick scheduler | Own production sessions and live cadence, resuming committed logical time without downtime catch-up. |
| 0.9c — Player management API, CLI, SDK and engineering backlog | Support deployment and improvement through legitimate player interfaces and a minimal investigation backlog. |
| 0.9d — Player-facing investigation, historical observations and replay | Project recorded knowledge and outcomes without exposing authoritative snapshots or hidden history. |
| 0.9e — Isolated laboratory execution and matched-seed benchmarking | Compare software under equivalent controlled scenarios, isolated from live state and unavailable player knowledge. |
| 0.10 — Browser spectator interface | Player-filtered map, unit/communication status, outcomes and experiment reports; play the complete loop and assess enjoyment. |

The 0.9 sequence is organized as independently reviewable increments.
0.9a–0.9c are implemented; 0.9d and 0.9e remain proposed subsequent work.
These targets organize the remaining Slice A–C work below; they do not
replace the exit criteria or require all subsystems before a smaller
playable test. Implement and review one increment at a time. See
[Development history](DEVELOPMENT_HISTORY.md) for completed increment context.

Continue Slice A with:

- [x] Define durable storage formats while retaining existing transition and combat admission policies.
- [ ] Define mutable-terrain interactions as those mechanics arrive.
- [x] Add physical bases and finite deposits to a headless world.
- [x] Add a simple autonomous hostile encounter in a reproducible fixed world.
- [x] Extend component composition with extraction and cargo.
- [x] Add radio.
- [x] Add an offensive capability.
- [x] Build on limited observations and validated actions with resource consumption.
- [x] Introduce component damage and capability loss.
- [x] Ship one readable example controller that explores, gathers material and returns.
- [x] Run deterministic headless scenarios from the command line; verify repeatability.

### Slice B — Persistence and autonomy

- [x] Recover complete authoritative sessions durably across process restarts.
- [x] Add production coordination, a live server and a tick scheduler (0.9b).
- [x] Deploy base and unit controllers; enforce information and radio boundaries.
- [x] Demonstrate loss of contact and a unit independently returning or failing using onboard policy.
- [x] Add material delivery and manufacturing an additional unit.
- [x] Add repairs.
- [x] Expose a basic persistent player engineering backlog (0.9c).
- [ ] Record historical player-visible failures and investigation context (0.9d).

Increment 0.9c provides authenticated home-base management, immutable standalone
software publication, durable local deployment changes, explicit memory policy,
a JSON CLI/Python client and a copyable independent civilization project.
Player management does not expose authoritative journals or remote private
state. Historical observations/replay remain 0.9d; laboratory isolation and
matched-seed benchmarking remain 0.9e.

### Slice C — Learn and iterate

- [ ] Record structured player-visible events, controller versions and replay data.
- [ ] Run matched-seed controller comparisons headlessly (e.g. 1,500 trials where practical).
- [ ] Report survival, loot, resource use and failure modes; replay a selected failure.
- [ ] Add a minimal browser spectator interface with map, unit status, communication and logs.
- [ ] Play the full loop ourselves and identify what is enjoyable or frustrating.

### Exit criteria

1. A player changes actual controller code, not just configuration sliders.
2. An expedition can succeed or fail, and outcomes affect persistent progress.
3. A disconnected controller has no magical remote information or commands.
4. Two strategies can be evaluated against identical starting scenarios without modifying live state.
5. A recorded action trace can reproduce an authoritative outcome under its original ruleset.
6. The world survives a normal server restart.
7. The player can identify a concrete improvement and wants to try another iteration.

The seventh criterion is subjective and essential; the others do not guarantee a fun game.

## Consolidation and documentation (proposed sequencing)

After 0.9c, begin experimental play with an independent civilization
repository and a disposable self-hosted world. The remaining First
Contact work still includes 0.9d, 0.9e and 0.10. The explicit
[durable-world upgrade procedure](UPGRADING.md) now supports one verified
schema-2-to-schema-3 path before long-lived civilization use. It preserves
progress through an implementation boundary with unchanged gameplay and
controller contracts; it is not a promise that arbitrary future versions can
open old worlds. Retain original runtimes/backups and require another explicit
supported path for subsequent changes. General protocol evolution, storage
growth measurement and fast recovery remain separate Docket concerns.

The searchable documentation build now uses the repository's canonical
Markdown and versioned diagrams, with a first-controller tutorial and
player, operator and contributor paths. See
[Documentation strategy](DOCUMENTATION.md) for local build and preview.
Documentation CI validates pull requests and main; GitHub Pages publishes
validated main builds at `https://axium.vhata.net/`. Keep the site and examples current as mechanics change.

Before Through the Gate, schedule a deliberate consolidation pass:
triage the Docket TODO queue, consider a separately requested full
codebase review, prioritize findings using actual play and operational
measurements, and retire obsolete concerns with reasons. Pull forward
blocking reliability or correctness issues earlier. This is not a
commitment to exhaust every future gameplay idea. Repeat consolidation
between major gameplay slices rather than allowing the queue to grow
indefinitely. The seven First Contact exit criteria remain unchanged.

## Next vertical slice — Through the Gate (proposed)

Introduce a physical gate and one transient seeded realm. Define entry, extraction, closure, communication and missing-unit semantics. Bring back a new capability or blueprint, and demonstrate a simple Obelisk archive/recovery flow. Validate the roguelite loop against the persistent home-world loop.

## Later, contingent on playtesting

Richer ecology, logistics and communication networks; improved laboratory models; additional component families and invention; recoverable ruins; robust untrusted controller execution; other civilizations; player-authored rule extensions and controlled experimental worlds. These are directions, not delivery commitments.
