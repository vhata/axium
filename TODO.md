# Deferred work

Follow-up concerns from increments 0.2–0.9b, to revisit under the conditions noted below.
Start with [Ready for separate work](#ready-for-separate-work) when selecting
an implementation task. [Needs triage](#needs-triage) holds unresolved scope
or design; [Needs proof of concept](#needs-proof-of-concept) needs an
experiment; [Waiting](#waiting) holds understood work with an explicit blocker.
Empty sections mean there is currently no work at that stage.

Follow the [queue guide](docket/TODO_GUIDE.md). Findings promoted from
whole-codebase reviews belong in the [review backlog](review/BACKLOG.md).

## Needs triage

### P1 High

- [DOCS] `define-durable-world-upgrade-policy` — **Allow existing civilizations to survive deliberate Axium implementation upgrades.**
  - Concern: Durable recovery currently requires the original implementation fingerprint. Even an intentional compatible implementation change prevents an existing civilization from reopening; schema, rules and protocol versions alone do not establish compatibility.
  - Recommendation: Define supported upgrade paths, migration verification and rollback before investing significant time in a permanent civilization. Preserve complete session state and original stores/history, and specify how historical replay retains its original implementation semantics. Keep this world-upgrade policy distinct from controller artifact packaging and production coordination.
  - Related: `handle-controller-protocol-evolution`
  - Source: User architectural review of increment 0.9a, vhata/axium#9, 2026-12-07; explicitly prioritized before substantial permanent-civilization use.

### Unprioritized

- [TOOLING] `verify-container-deployment-lifecycle` — **Validate the actual container build, permissions, volume retention and restart lifecycle.**
  - Concern: Increment 0.9b verifies local processes and installed wheels, but Docker was unavailable; image construction, non-root volume access and Compose restart behavior remain unverified.
  - Recommendation: Run the documented initialization, autonomous ticking, pause/step, shutdown and restart workflow with Docker Compose. Verify persistent database/artifact ownership, unchanged committed state and memories across container replacement, health checks, and the distinction between stopping containers and deleting the civilization volume. Record the tested image and environment.
  - Related: `define-service-restart-policy`
  - Source: User architectural follow-ups to increment 0.9b, vhata/axium#10, 2026-12-08.

- [TOOLING] `define-service-restart-policy` — **Define unattended service behavior after host reboots and process failures.**
  - Concern: Compose currently uses restart: "no". Manual restart preserves durable preferences, but service supervision after host or process failure has no unattended policy.
  - Recommendation: Define and verify supervision behavior for host reboot, process crash, deliberate operator stop and a live but failed world. Preserve explicit pause and interrupted-tick recovery, avoid restart loops for corrupt or incompatible data, and document when operator intervention is required.
  - Related: `verify-container-deployment-lifecycle`
  - Source: User architectural follow-ups to increment 0.9b, vhata/axium#10, 2026-12-08.

- [TOOLING] `define-management-command-idempotency` — **Avoid duplicate consequential operations after uncertain HTTP responses.**
  - Concern: Accepted commands continue after client disconnect, and repeated single-step requests each advance one tick. A lost response leaves the caller uncertain whether retrying would repeat the operation.
  - Recommendation: Define operation identity and durable result/retry semantics for consequential management commands, including single-step, conflicting retries, server restart and result retention. Preserve serialized commit boundaries without claiming exactly-once network delivery.
  - Source: User architectural follow-ups to increment 0.9b, vhata/axium#10, 2026-12-08.

- [TOOLING] `evaluate-scheduler-command-fairness` — **Ensure management traffic cannot indefinitely starve autonomous world progression.**
  - Concern: The coordinator selects queued commands before checking the tick deadline. A bounded queue limits outstanding requests but does not guarantee tick progress under sustained management traffic.
  - Recommendation: Evaluate sustained command workloads and define a fair scheduling policy that preserves prompt pause/shutdown handling, command ordering and nonoverlapping committed ticks. Verify autonomous progress with controllable clocks and synchronization rather than relying on quiet-client demonstrations.
  - Related: `define-management-command-idempotency`
  - Source: User architectural follow-ups to increment 0.9b, vhata/axium#10, 2026-12-08.

- [TOOLING] `support-checkpoint-based-fast-recovery` — **Separate routine startup from full historical verification.**
  - Concern: Opening a store replays all retained history from the origin and compares every checkpoint, so routine startup grows with civilization age despite having complete operational checkpoints.
  - Recommendation: Define recovery from a verified checkpoint and its journal tail, with full historical verification available as a separate operation. Specify the checkpoint trust and corruption-detection guarantees, preserve controller continuation and historical artifact bindings, and retain records needed for recovery or verification.
  - Related: `measure-persistent-world-storage-growth`
  - Source: User architectural review of increment 0.9a, vhata/axium#9, 2026-12-07.

- [TOOLING] `measure-persistent-world-storage-growth` — **Measure database growth, commit latency and recovery time under sustained execution.**
  - Concern: Every committed tick retains accepted inputs, events, controller continuation and diagnostics, alongside periodic complete checkpoints. Short fixed encounters do not establish storage cost or operational latency for a long-lived civilization.
  - Recommendation: Measure sustained runs with recorded tick counts, world/deployment sizes, controller-memory and message volumes, checkpoint cadence and runtime/storage environment. Report database growth, commit latency and startup/full-verification time before choosing compaction, retention or performance changes; do not discard required history to improve measurements.
  - Evidence: Increment 0.9b adds a reproducible single-starter server lifecycle and measurement run; see docs/SERVER.md. This small local workload does not settle representative long-lived growth or retention policy.
  - Related: `support-checkpoint-based-fast-recovery`
  - Source: User architectural review of increment 0.9a, vhata/axium#9, 2026-12-07.

- [TOOLING] `profile-entity-component-lookups` — **Profile entity and component lookups once worlds become substantial.**
  - Concern: Entities and components are stored in sorted tuples, with linear lookups.
  - Recommendation: Fine for now. Profile once worlds become substantial.
  - Source: User review of increment 0.2, 2026-12-05.

- [TOOLING] `measure-world-validation-cost` — **Measure whole-world validation costs before changing its guarantees.**
  - Concern: The registry checks the entire world after successful actions.
  - Recommendation: Potential scaling bottleneck. Keep the correctness guarantees until measurements justify changing them.
  - Source: User review of increment 0.2, 2026-12-05.

- [DOCS] `consider-multiple-component-instances` — **Consider multiple instances of a component type when hardware composition needs them.**
  - Concern: Only one component per key is supported.
  - Recommendation: Eventually consider multiple instances of a component type, such as two cameras or batteries.
  - Source: User review of increment 0.2, 2026-12-05.

- [DOCS] `validate-future-component-field-invariants` — **Validate field invariants as additional gameplay components arrive.**
  - Concern: The generic component contract checks outer types and immutability. Position, Camera, Radio, component integrity, Weapon, Wreckage and resource balance/capacity/rate fields now have explicit validation; future payloads still need their own checks.
  - Recommendation: Define and test each new component's field invariants without introducing speculative generic schemas.
  - Remaining from: `define-component-field-invariants`
  - Source: User review of increment 0.2, 2026-12-05; camera portion implemented by increment 0.5, D051; resource fields by
    increment 0.6, D056; radio range and message payloads by increment 0.7, D061/D064; combat fields by increment 0.8, D068/D069, 2026-12-06.

- [RULES] `define-mutable-terrain-and-hardware-reconfiguration` — **Define interactions when terrain mutation or hardware reconfiguration becomes gameplay.**
  - Concern: Combat-v1 now defines damage, repair, structural loss and recovery alongside existing actions. Mutable terrain, component removal/installation, transferable hardware and movement through changing topology remain undefined.
  - Recommendation: Extend starting-state admission and transactional accounting only for a concrete playable mechanic. Preserve existing blocker and resource guarantees until explicitly superseded.
  - Remaining from: `define-combat-and-mutable-world-resolution`
  - Source: Increment 0.8 implementation, vhata/axium#8, D068–D073, 2026-12-06.

- [RULES] `revisit-rules-world-topology-coupling` — **Revisit the grid-specific terrain field when gates or alternative world topologies arrive.**
  - Concern: The optional `GridTerrain` field on `RulesWorld` couples rules-layer state to the first spatial model. This is acceptable for the current increment.
  - Recommendation: Retain the simple representation now; reassess the state boundary when introducing gates and alternative topologies, without assuming every future world uses a square grid.
  - Source: User architectural review of increment 0.3, vhata/axium#1, 2026-12-05.

- [TOOLING] `benchmark-controller-invocation-overhead` — **Benchmark the cost of launching controllers on every tick.**
  - Concern: A fresh subprocess is launched for every controller on every tick. This will become expensive, particularly in laboratory simulations.
  - Recommendation: Measure representative live and laboratory workloads before choosing an optimization.
  - Source: User review of increment 0.4, vhata/axium#2, 2026-12-06.

- [TOOLING] `parallelize-controller-execution` — **Allow concurrent controller execution without changing movement priority.**
  - Concern: Controllers currently execute sequentially. Many slow controllers could substantially delay a live tick.
  - Recommendation: Introduce concurrent execution while preserving shared tick-start observations and deterministic action resolution.
  - Source: User review of increment 0.4, vhata/axium#2, 2026-12-06.

- [RULES] `extend-adapters-for-future-capabilities` — **Add explicit controller adapters as further gameplay capabilities emerge.**
  - Concern: The authority now explicitly supports movement, extraction, delivery, charging, manufacturing, radio transmission, attacks, recovery, repair and their permitted observations. Other future capabilities still need wire conversions and information policies.
  - Recommendation: Extend the supported action sets deliberately without exposing arbitrary trusted actions or components through registry membership.
  - Remaining from: `generalize-controller-action-adapters`
  - Source: User review of increment 0.4, vhata/axium#2, 2026-12-06; resource-action portion implemented by increment 0.6, D059; radio portion by increment 0.7, D064; combat portion by increment 0.8, D074, 2026-12-06.

- [TOOLING] `package-controller-runtime-artifacts` — **Package complete immutable controller runtime artifacts for broader deployments.**
  - Concern: Durable recovery pins the executable and standalone Python script bytes and fails closed when either changes. This does not capture arbitrary dependency/resource closures, a hermetic standard library, relocation or managed artifact installation.
  - Recommendation: Extend artifact identity and availability only when richer controller packaging or deployment requires it. Preserve explicit compatibility failures and never substitute software based only on identity/version labels.
  - Remaining from: `verify-controller-artifact-identity`
  - Related: `handle-controller-protocol-evolution`
  - Source: User review of increment 0.4, vhata/axium#2; supported standalone artifact pins implemented in increment 0.9a, vhata/axium#9, 2026-12-06.

- [TOOLING] `profile-camera-observation-cost` — **Measure visibility projection costs before optimizing larger worlds.**
  - Concern: The simple camera implementation traces one ray per candidate cell and scans positioned entities; the coordinator also verifies next-tick projections before committing. Large maps and ranges could make trusted projection expensive.
  - Recommendation: Profile representative scenarios before adding spatial indexes, ray caches or observation budgets; preserve visibility and transaction semantics.
  - Source: Increment 0.5 implementation, task/milestone-zero-05, 2026-12-06.

- [RULES] `define-public-entity-identities` — **Define observation-safe entity identities when creation secrecy matters.**
  - Concern: Visible entities expose monotonically allocated world-local IDs. Gaps or changes in those IDs can indirectly reveal unseen entity creation despite spatial filtering.
  - Recommendation: Decide what identity continuity controllers need and evaluate public identities that do not expose the authoritative allocation sequence, while preserving trusted actor binding and deterministic replay.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [DOCS] `handle-controller-protocol-evolution` — **Define controller compatibility and migration policies before existing civilizations depend on stable protocols.**
  - Concern: The current protocol deliberately rejects older versions, which is acceptable during early development. Future protocol changes must account for deployed software and retained civilization state.
  - Recommendation: Define supported-version lifetimes, upgrade or migration behavior, and treatment of controller memory and persisted records before promising compatibility across versions.
  - Related: `package-controller-runtime-artifacts`
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [TOOLING] `evaluate-controller-memory-growth` — **Evaluate discovered-map memory growth against controller transport limits.**
  - Concern: The explorer retains its entire discovered terrain map in JSON memory, serialized in each invocation's request and replacement response. Larger worlds may exceed operational byte limits or make serialization expensive.
  - Recommendation: Measure memory size and invocation costs over larger exploration runs, including behavior at request and output limits, before choosing player-side storage policies or transport changes.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [TOOLING] `handle-exploration-under-dynamic-occupancy` — **Develop player-software exploration policies for changing occupancy.**
  - Concern: The example explorer may wait indefinitely or repeatedly encounter blocked routes when other units move unpredictably. Static single-unit demonstrations do not establish progress in those conditions.
  - Recommendation: Explore replanning, retry and waiting policies using legitimate observations and instance memory in reproducible multi-unit scenarios. Treat this as a player-software challenge; changes to engine movement policy require a separate gameplay decision.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [RULES] `evaluate-resource-contention-progress` — **Evaluate progress and fairness under repeated resource contention.**
  - Concern: The conservative resource-v1 policy rejects every claimant when aggregate extraction or delivery exceeds a starting balance or capacity. Repeated identical contention can make no progress even when some individual transfer could succeed.
  - Recommendation: Evaluate player coordination and alternative allocation policies under matched scenarios before changing fairness or adding initiative; preserve deterministic accounting and information boundaries.
  - Source: Increment 0.6 admission design, task/milestone-zero-06, 2026-12-06.

- [RULES] `define-base-power-supply` — **Define base power supply when energy infrastructure becomes gameplay.**
  - Concern: A stationary Charger currently represents an unlimited external energy source with a per-action rate. Units must return to recharge, but source depletion and shared power budgets are not modeled.
  - Recommendation: Introduce generation, storage or shared charging constraints only with a demonstrated operational decision, and update energy accounting and simultaneous charging together.
  - Source: Increment 0.6 initial energy accounting, task/milestone-zero-06, 2026-12-06.

- [RULES] `define-manufactured-hardware-recipes` — **Define discoverable manufacturing choices when operational roles require different hardware.**
  - Concern: The increment 0.6 recipe creates one fixed gathering composition. Combat-v1 also installs Structure, but the recipe has no radio and cannot express communication-capable replacements or different hardware roles; adding radio mechanics does not change that recipe.
  - Recommendation: Introduce explicit supported recipes, their costs and legitimate discovery when those choices serve gameplay. Preserve starting-resource reservations, empty newborn batteries and post-commit local deployment; do not allow arbitrary component or software installation through action arguments.
  - Source: Architectural recheck of increment 0.6 manufacturing during task/milestone-zero-07, 2026-12-06; docs/RESOURCES.md and axium_rules.resources.worker_components.

- [TOOLING] `measure-radio-receive-load` — **Measure aggregate radio observations against host transport limits.**
  - Concern: One bounded transmission per sender limits each action, but many senders can target the same receiver. A sufficiently large legitimate inbox can exceed the runtime request limit; the recipient then misses that tick's expiring messages.
  - Recommendation: Measure representative fleets before choosing receive budgets, scheduling or player acknowledgement/retry policies. Keep operational transport limits distinct from gameplay bandwidth and avoid exposing hidden sender counts through outcomes.
  - Related: `evaluate-controller-memory-growth`
  - Source: Increment 0.7 radio admission and one-tick inbox design, task/milestone-zero-07, 2026-12-06.

- [TOOLING] `coordinate-fleet-heartbeat-periods` — **Coordinate heartbeat periods and missing-report policies for larger fleets.**
  - Concern: The communicating example demonstrates one expedition with a fixed six-tick timeout. Its base can rotate known recipients, but a larger roster can take longer than that timeout to receive a heartbeat even with reliable physical reach.
  - Recommendation: Compare player-side schedules, agreed leases or report aggregation under matched multi-unit scenarios. Derive suspicion only from legitimate messages and local time; do not add an authoritative connected-to-base flag or change the radio allowance merely to hide a software scheduling problem.
  - Related: `measure-radio-receive-load`
  - Source: Increment 0.7 player-software implementation review, task/milestone-zero-07, 2026-12-06.

- [TOOLING] `support-application-message-reliability` — **Demonstrate application acknowledgements, retries and deduplication in player software.**
  - Concern: Received messages expire after one tick even if the receiving controller crashes. Heartbeats and repeated telemetry do not establish reliable application delivery or prevent duplicate application effects after retries.
  - Recommendation: Add a focused player-software example using acknowledgements, bounded retries and message identifiers for deduplication under loss and controller failure. Keep reliability in legitimate radio messages and independent local memory rather than introducing a privileged mailbox or bypassing physical communication limits.
  - Related: `coordinate-fleet-heartbeat-periods`
  - Source: User architectural review of increment 0.7, vhata/axium#6, 2026-12-06.

- [TOOLING] `share-example-controller-utilities` — **Extract shared player-side navigation and mapping utilities when civilization software becomes a separate project.**
  - Concern: Gathering and expedition controllers duplicate substantial navigation and mapping code, making future policy improvements harder to maintain consistently.
  - Recommendation: Establish a reusable player-side library with the separate civilization software project. Keep it independent of authoritative engine/rules internals and usable through legitimate observations and private controller memory; preserve readable standalone examples and their regression cases.
  - Source: User architectural review of increment 0.7, vhata/axium#6, 2026-12-06.

- [RULES] `evaluate-radio-payload-budget` — **Evaluate whether the fixed radio payload allowance produces enjoyable gameplay.**
  - Concern: The 1024-byte transmission allowance encourages compact application messages. Map sharing and fleet coordination may reveal whether that constraint creates interesting decisions or merely tedious encoding work.
  - Recommendation: Compare representative player protocols and payload budgets when those activities matter. Keep gameplay bandwidth separate from host transport safety limits, and use play evidence before retaining or changing the allowance.
  - Related: `measure-radio-receive-load`, `coordinate-fleet-heartbeat-periods`
  - Source: User architectural review of increment 0.7, vhata/axium#6, 2026-12-06.

- [RULES] `expose-operational-cost-metadata` — **Expose discoverable operational costs when hardware or rulesets vary.**
  - Concern: Weapon metadata exposes its cost, but player controllers still hardcode movement, extraction and recipe costs. Evaluate explicit capability/recipe metadata so policies can adapt without privileged queries.
  - Related: `define-manufactured-hardware-recipes`
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [RULES] `support-stranded-unit-recovery` — **Provide a legitimate means of recovering depleted units when rescue mechanics arrive.**
  - Concern: Zero-energy units remain present but cannot move to a charger. Wreckage recovery and integrity repair do not transfer energy or rescue an intact depleted unit. Consider physical energy transfer or recovery by another unit; do not make remote recovery magical.
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [TOOLING] `evaluate-gathering-across-generated-worlds` — **Evaluate gathering and return policies across generated environments.**
  - Concern: The 0.6 comparison uses one hand-authored corridor. Use matched seeds, retain degenerate cases, and report return, delivery, energy and stranding outcomes without leaking authoritative maps.
  - Related: `handle-exploration-under-dynamic-occupancy`
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [RULES] `define-resource-interaction-authorization` — **Define resource interaction permissions before competing civilizations or restricted infrastructure.**
  - Concern: Current resource actions use proximity and capabilities, not ownership. Specify legitimate access to deposits, storage, chargers and manufacturing when ownership becomes gameplay.
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [TOOLING] `evaluate-combat-and-recovery-across-worlds` — **Evaluate encounter policies across generated terrain and varied component configurations.**
  - Concern: The 0.8 comparison uses one fixed guarded-deposit scenario plus a separate lethal variant. It establishes functional contracts, not balance or general tactical superiority.
  - Recommendation: Use matched held-out scenarios and seeds, retain failures, and compare retreat, collection, recovery, energy, damage and information outcomes through legitimate player interfaces. Avoid a universal victory score.
  - Related: `evaluate-gathering-across-generated-worlds`
  - Source: Increment 0.8 synthetic encounter evidence, vhata/axium#8, 2026-12-06.

- [RULES] `recover-resources-from-intact-entities` — **Define non-destructive resource recovery from intact entities.**
  - Concern: Wreckage recovery transfers material only after structural loss. Intact disabled or stranded entities can retain useful resources without a legitimate transfer or rescue interaction.
  - Recommendation: Define a concrete physical interaction when needed, including eligibility, proximity, capacity and conservation. Do not extend wreckage recovery implicitly or add remote inventory access.
  - Related: `support-stranded-unit-recovery`
  - Source: Architectural review of increment 0.8, vhata/axium#8; user persistence request, 2026-12-06.

- [RULES] `define-specialized-hardware-inspection` — **Define specialized hardware inspection capabilities.**
  - Concern: Current cameras identify only the public targetable hardware set. Detailed inspection, unfamiliar hardware discovery and reverse engineering need an explicit gameplay capability and information policy.
  - Recommendation: Preserve current observation allowlists until a concrete inspection mechanic establishes access, reach and discoverable fields. Do not turn authoritative persistence queries into player inspection.
  - Source: Architectural review of increment 0.8, vhata/axium#8; user persistence request, 2026-12-06.

- [RULES] `define-recoverable-computational-artifacts` — **Define recoverable simulated computational artifacts.**
  - Concern: Physical computation, in-game stored software and recoverable observations are future design directions. Persisting private deployment memory for operational recovery does not make it salvageable gameplay state.
  - Recommendation: Define explicit simulated artifacts, ownership and inspection/recovery rules before introducing those mechanics. Never expose host executable paths, files, secrets or another controller's private memory; any actual execution needs a separate security boundary.
  - Source: Architectural review of increment 0.8, vhata/axium#8; D067 and user persistence request, 2026-12-06.

- [RULES] `simplify-composed-ruleset-architecture` — **Simplify composed rulesets as mechanics expand.**
  - Concern: Resource, radio and combat registries compose increasingly specialized validation, admission and transitions. Further mechanics may duplicate orchestration or make starting-state guarantees difficult to follow.
  - Recommendation: Reassess composition with concrete new mechanics and regression evidence. Preserve existing transitions for durable replay; avoid a speculative phase framework or a second persisted simulation path.
  - Source: Architectural review of increment 0.8, vhata/axium#8; user persistence request, 2026-12-06.

## Needs proof of concept

### Unprioritized

## Waiting

### Unprioritized

## Ready for separate work

### Unprioritized
