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

These increments establish local exploration, not a complete expedition loop.

Remaining First Contact increments (proposed sequencing from the design
reviews; adjust with evidence, not a claimable Docket queue):

| Increment | Scope and acceptance target |
| --- | --- |
| 0.6 — Base, energy and resources | Physical protected base, resource extraction/cargo, energy and return/delivery; one meaningful manufacture or upgrade loop. |
| 0.7 — Communication and disconnected autonomy | Base/unit messaging with simulated reach; local fallback continues on loss of contact; no magical telemetry or remote updates. |
| 0.8 — Combat and component damage | A simple hostile encounter, explicit mixed-action policy, damage and capability loss; failure or retreat yields meaningful evidence. |
| 0.9 — Persistence, replay and laboratory | Server cadence and restart recovery, durable records, filtered replay and matched-seed comparisons isolated from live state; CLI access and a minimal investigation backlog as needed for the loop. |
| 0.10 — Browser spectator interface | Player-filtered map, unit/communication status, outcomes and experiment reports; play the complete loop and assess enjoyment. |

These targets organize the remaining Slice A–C work below; they do not
replace the exit criteria or require all subsystems before a smaller
playable test. Implement and review one increment at a time. See
[Development history](DEVELOPMENT_HISTORY.md) for completed increment context.

Continue Slice A with:

- [ ] Define mixed gameplay tick phases and durable storage formats as those mechanics arrive; record decisions.
- [ ] Extend the seeded terrain world with a base, deposits and a simple hostile entity.
- [ ] Extend component composition with extraction/cargo, radio and an offensive capability.
- [ ] Build on limited observations and validated actions with resource consumption and damage.
- [ ] Ship one readable example controller that explores, gathers material and returns.
- [ ] Run a deterministic scenario from a CLI; verify repeatability.

### Slice B — Persistence and autonomy

- [ ] Add a server tick scheduler and durable state recovery across process restarts.
- [ ] Deploy base and unit controllers; enforce information and radio boundaries.
- [ ] Demonstrate loss of contact and a unit independently returning or failing using onboard policy.
- [ ] Add material delivery, repairs and manufacturing an additional or improved unit.
- [ ] Record meaningful failures and expose a basic player backlog.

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

## Next vertical slice — Through the Gate (proposed)

Introduce a physical gate and one transient seeded realm. Define entry, extraction, closure, communication and missing-unit semantics. Bring back a new capability or blueprint, and demonstrate a simple Obelisk archive/recovery flow. Validate the roguelite loop against the persistent home-world loop.

## Later, contingent on playtesting

Richer ecology, logistics and communication networks; improved laboratory models; additional component families and invention; recoverable ruins; robust untrusted controller execution; other civilizations; player-authored rule extensions and controlled experimental worlds. These are directions, not delivery commitments.
