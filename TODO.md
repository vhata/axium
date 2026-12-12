# Deferred work

Follow-up concerns from increments 0.2–0.9c and the documentation audit, to revisit under the conditions noted below.
Start with [Ready for separate work](#ready-for-separate-work) when selecting
an implementation task. [Needs triage](#needs-triage) holds unresolved scope
or design; [Needs proof of concept](#needs-proof-of-concept) needs an
experiment; [Waiting](#waiting) holds understood work with an explicit blocker.
Empty sections mean there is currently no work at that stage.

Follow the [queue guide](docket/TODO_GUIDE.md). Findings promoted from
whole-codebase reviews belong in the [review backlog](review/BACKLOG.md).

## Needs triage

### P2 Normal

- [RULES] `review-own-hardware-pseudo-components` — **Decide whether `position`, `nonblocking` and `protection` should appear in a controller's own `hardware` list.**
  - Concern: A controller's `observation.hardware` lists every installed component, including `position`, `nonblocking`, `protection`, `deposit` and `wreckage`, each with integrity 1/1. To a player these are not hardware and cannot be damaged, so the list reads oddly.
  - Recommendation: Decide whether these belong in the player-visible list, and record the decision; changing it is a protocol change.
  - Starting point: OWN_COMPONENT_KEYS in packages/protocol/src/axium_protocol/__init__.py.
  - Source: Documentation rewrite of the player pages, task/docs-player-path, 2026-12-09.

- [TOOLING] `expose-controller-diagnostics-to-players` — **Let a player read their own controllers' failures and diagnostic output.**
  - Concern: Controller stderr, protocol diagnostics and failure codes are stored only in the SQLite journal. No player route, client command or server log exposes them, so a player whose deployed controller crashes or times out cannot find out why. docs/CONTROLLERS.md tells authors to write diagnostics that nothing can read.
  - Recommendation: Define what a player may legitimately see about their own deployments (failure code, tick, bounded diagnostic text) and expose it through the player API and client. Decide whether a unit out of reach of home reports failures at all; do not leak another entity's memory or authoritative state.
  - Starting point: packages/persistence/src/axium_persistence/store.py journal diagnostics; packages/server/src/axium_server/app.py player routes.
  - Related: `define-player-knowledge-retention`
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `report-publication-error-detail` — **Tell the player why a publication or request was rejected.**
  - Concern: The client prints a generic "Server rejected the request (HTTP nnn)" message for every error. A controller with a syntax error is rejected as `invalid_artifact` with no line number or reason.
  - Recommendation: Return bounded, non-sensitive detail for errors about the caller's own input (syntax error location, which field failed validation) and show it in the CLI. Keep coarse errors where detail would reveal hidden world state.
  - Starting point: packages/client/src/axium_client/transport.py; packages/server/src/axium_server/player_store.py publication checks.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `provide-world-backup-restore-and-relocation` — **Give operators a supported way to back up, restore and move a world.**
  - Concern: A world records the absolute paths of its data directory and Python interpreter and fingerprints the installed source. Restoring to another path, another machine or a re-created virtual environment fails, and the token file has permission and link-count requirements that ordinary copy tools can break. The documentation can only describe a manual copy back to the identical location.
  - Recommendation: Define backup and restore commands or a documented procedure that verifies a copy, and decide whether relocation is supported through an explicit re-pinning step.
  - Starting point: packages/persistence/src/axium_persistence/identity.py; packages/server/src/axium_server/auth.py and ownership.py.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.
  - Scope: Decide whether relocation should be supported after verifying same-path recovery. Keep artifact and interpreter pins intact.

- [TOOLING] `define-player-knowledge-retention` — **Retain legitimately received player knowledge for later check-ins in increment 0.9d.**
  - Concern: The current home observation exposes delivered radio messages for only one committed tick. Players who are absent can miss reports entirely even though the home base received them.
  - Recommendation: Define durable player-visible retention, retrieval and provenance for already delivered reports and permitted observations as part of 0.9d. Preserve sender/send/receipt ticks and distinguish last-known claims from current state. Do not expose undelivered messages, remote private memory or authoritative history, and keep controller inbox expiry and application-level radio reliability separate.
  - Starting point: docs/PLAYER.md current-knowledge contract and docs/ROADMAP.md increment 0.9d.
  - Related: `support-application-message-reliability`
  - Source: User follow-up review of increment 0.9c, vhata/axium#11, 2026-12-08.

- [TOOLING] `verify-catalog-to-deployment-consistency` — **Verify agreement between software catalog metadata, installation records and durable deployment pins at startup.**
  - Concern: Managed catalog verification and Store artifact verification protect their own storage boundaries; an explicit cross-check could detect inconsistent metadata or bindings between the catalog, historical installation records and active deployments.
  - Recommendation: Define and test the cross-store invariants for identity/version, content hash, memory schema, managed artifact path and deployment pin. Include initial installations, replacements, removals, retirement and interrupted operations; historical installation intent must not be mistaken for evidence of a currently live entity. Report inconsistency as an operational failure without silently rewriting records or weakening recovery checks.
  - Starting point: packages/server/src/axium_server/player_store.py, packages/server/src/axium_server/player.py and packages/persistence/src/axium_persistence/store.py.
  - Related: `capture-controller-dependency-closures`
  - Upgrade evidence: The upgrade exporter verifies full source catalog/history agreement, and upgraded startup requires inherited immutable catalog rows and historical bindings. Broader cross-store validation for ordinary fresh-world history and later target publications remains open.
  - Source: User follow-up review of increment 0.9c, vhata/axium#11, 2026-12-08.

- [TOOLING] `manage-artifact-retention-and-storage` — **Define safe storage accounting and retention for published controller artifacts and publication orphans.**
  - Concern: Every published version is retained indefinitely, including unused versions, and interrupted publication can leave unreferenced files. There is no artifact deletion or cleanup policy.
  - Recommendation: Measure artifact storage separately from journal growth, then define operator-visible accounting and any explicit cleanup policy. Preserve artifacts referenced by active deployments, retained history and retry receipts, shared content hashes, immutable identity/version bindings and crash-safe publication retries. Distinguish unused catalog versions from unreferenced files before reclaiming either; do not silently delete files merely because they are not currently deployed.
  - Starting point: docs/PLAYER.md immutable-software contract and packages/server/src/axium_server/player_store.py publication lifecycle.
  - Related: `measure-persistent-world-storage-growth`, `verify-catalog-to-deployment-consistency`
  - Source: User follow-up review of increment 0.9c, vhata/axium#11, 2026-12-08.

- [TOOLING] `define-service-restart-policy` — **Define unattended service behavior after host reboots and process failures.**
  - Concern: Compose currently uses restart: "no". Manual restart preserves durable preferences, but service supervision after host or process failure has no unattended policy.
  - Recommendation: Define and verify supervision behavior for host reboot, process crash, deliberate operator stop and a live but failed world. Preserve explicit pause and interrupted-tick recovery, avoid restart loops for corrupt or incompatible data, and document when operator intervention is required.
  - Source: User architectural follow-ups to increment 0.9b, vhata/axium#10, 2026-12-08.

- [TOOLING] `make-single-step-retries-idempotent` — **Avoid duplicate ticks after uncertain single-step HTTP responses.**
  - Concern: Deployment operations now retain durable operation receipts, software publication binds identity/version to exact content and backlog PUT sets desired state. Operational single-step still requests a new tick for each call; a lost response remains ambiguous.
  - Recommendation: Define durable single-step operation identity, conflicting retries and result retention across restart without claiming exactly-once HTTP delivery. Preserve the shared owner and committed tick boundary.
  - Remaining from: `define-management-command-idempotency`
  - Source: User architectural follow-ups to increment 0.9b, vhata/axium#10, 2026-12-08; deployment/publication/backlog portions implemented in increment 0.9c, vhata/axium#11.

- [TOOLING] `support-checkpoint-based-fast-recovery` — **Separate routine startup from full historical verification.**
  - Concern: Opening a store replays all retained history from the origin and compares every checkpoint, so routine startup grows with civilization age despite having complete operational checkpoints.
  - Recommendation: Define recovery from a verified checkpoint and its journal tail, with full historical verification available as a separate operation. Specify the checkpoint trust and corruption-detection guarantees, preserve controller continuation and historical artifact bindings, and retain records needed for recovery or verification.
  - Related: `measure-persistent-world-storage-growth`
  - Upgrade evidence: Upgraded worlds replay their target segment and structurally verify the retained source archive. This is an explicit migration boundary, not fast checkpoint recovery, compaction or permission to discard history.
  - Source: User architectural review of increment 0.9a, vhata/axium#9, 2026-12-07.

- [TOOLING] `capture-controller-dependency-closures` — **Package richer controller dependencies and reproducible runtimes when standalone programs are insufficient.**
  - Concern: Managed publication now retains immutable standalone Python bytes at stable paths with explicit identity/version and memory-schema bindings. It does not capture arbitrary imported dependencies, resources or a hermetic standard library, nor make pinned worlds relocatable across interpreters.
  - Recommendation: Define supported multi-file/resource closures and runtime reproduction only when gameplay requires them. Preserve historical identities and explicit compatibility failures; do not add an arbitrary dependency installation service or substitute changed software by label.
  - Remaining from: `package-controller-runtime-artifacts`
  - Related: `handle-controller-protocol-evolution`
  - Source: User artifact review of increment 0.4, vhata/axium#2; standalone pins in 0.9a, vhata/axium#9; immutable managed publication/deployment in 0.9c, vhata/axium#11, 2026-12-08.

- [RULES] `define-public-entity-identities` — **Define observation-safe entity identities when creation secrecy matters.**
  - Concern: Visible entities expose monotonically allocated world-local IDs. Gaps or changes in those IDs can indirectly reveal unseen entity creation despite spatial filtering.
  - Recommendation: Decide what identity continuity controllers need and evaluate public identities that do not expose the authoritative allocation sequence, while preserving trusted actor binding and deterministic replay.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [DOCS] `handle-controller-protocol-evolution` — **Define controller compatibility and migration policies before existing civilizations depend on stable protocols.**
  - Concern: The current protocol deliberately rejects older versions, which is acceptable during early development. Future protocol changes must account for deployed software and retained civilization state.
  - Recommendation: Define supported-version lifetimes, upgrade or migration behavior, and treatment of controller memory and persisted records before promising compatibility across versions.
  - Related: `capture-controller-dependency-closures`
  - Upgrade evidence: The first verified world migration preserves protocol 5 and exact private memory. Cross-protocol support, memory transformations and broader compatibility lifetimes remain unimplemented.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

### P3 Low

- [TOOLING] `support-civilization-client-configuration` — **Support convenient named client profiles for separate worlds and disposable instances.**
  - Concern: The CLI and SDK currently select connection settings through explicit arguments and environment variables. Repeatedly switching worlds or test instances is cumbersome and risks sending management commands to the wrong world.
  - Recommendation: Evaluate a small optional profile format with named URLs and token-file references, explicit selection and documented precedence relative to arguments and environment variables. Keep secrets out of normal output, make the selected target clear, reject missing or ambiguous profiles predictably and preserve independent client packaging. This is client connection configuration, not a multi-world server or mandatory civilization repository layout.
  - Starting point: packages/client/src/axium_client/config.py and docs/PLAYER.md client configuration.
  - Source: User follow-up review of increment 0.9c, vhata/axium#11, 2026-12-08.

- [DOCS] `consider-multiple-component-instances` — **Consider multiple instances of a component type when hardware composition needs them.**
  - Concern: Only one component per key is supported.
  - Recommendation: Eventually consider multiple instances of a component type, such as two cameras or batteries.
  - Source: User review of increment 0.2, 2026-12-05.

- [RULES] `define-mutable-terrain-and-hardware-reconfiguration` — **Define interactions when terrain mutation or hardware reconfiguration becomes gameplay.**
  - Concern: Combat-v1 now defines damage, repair, structural loss and recovery alongside existing actions. Mutable terrain, component removal/installation, transferable hardware and movement through changing topology remain undefined.
  - Recommendation: Extend starting-state admission and transactional accounting only for a concrete playable mechanic. Preserve existing blocker and resource guarantees until explicitly superseded.
  - Remaining from: `define-combat-and-mutable-world-resolution`
  - Source: Increment 0.8 implementation, vhata/axium#8, D068–D073, 2026-12-06.

- [RULES] `revisit-rules-world-topology-coupling` — **Revisit the grid-specific terrain field when gates or alternative world topologies arrive.**
  - Concern: The optional `GridTerrain` field on `RulesWorld` couples rules-layer state to the first spatial model. This is acceptable for the current increment.
  - Recommendation: Retain the simple representation now; reassess the state boundary when introducing gates and alternative topologies, without assuming every future world uses a square grid.
  - Source: User architectural review of increment 0.3, vhata/axium#1, 2026-12-05.

- [RULES] `define-base-power-supply` — **Define base power supply when energy infrastructure becomes gameplay.**
  - Concern: A stationary Charger currently represents an unlimited external energy source with a per-action rate. Units must return to recharge, but source depletion and shared power budgets are not modeled.
  - Recommendation: Introduce generation, storage or shared charging constraints only with a demonstrated operational decision, and update energy accounting and simultaneous charging together.
  - Source: Increment 0.6 initial energy accounting, task/milestone-zero-06, 2026-12-06.

- [RULES] `define-manufactured-hardware-recipes` — **Define discoverable manufacturing choices when operational roles require different hardware.**
  - Concern: The increment 0.6 recipe creates one fixed gathering composition. Combat-v1 also installs Structure, but the recipe has no radio and cannot express communication-capable replacements or different hardware roles; adding radio mechanics does not change that recipe.
  - Recommendation: Introduce explicit supported recipes, their costs and legitimate discovery when those choices serve gameplay. Preserve starting-resource reservations, empty newborn batteries and post-commit local deployment; do not allow arbitrary component or software installation through action arguments.
  - Source: Architectural recheck of increment 0.6 manufacturing during task/milestone-zero-07, 2026-12-06; docs/RESOURCES.md and axium_rules.resources.worker_components.

- [TOOLING] `share-example-controller-utilities` — **Extract shared player-side navigation and mapping utilities when civilization software becomes a separate project.**
  - Concern: Gathering and expedition controllers duplicate substantial navigation and mapping code, making future policy improvements harder to maintain consistently.
  - Evidence: Increment 0.9c supplies an independent client and copyable standalone civilization project, but does not extract the existing gathering/expedition navigation library.
  - Recommendation: Establish a reusable player-side library with the separate civilization software project. Keep it independent of authoritative engine/rules internals and usable through legitimate observations and private controller memory; preserve readable standalone examples and their regression cases.
  - Source: User architectural review of increment 0.7, vhata/axium#6, 2026-12-06.

- [RULES] `expose-operational-cost-metadata` — **Expose discoverable operational costs when hardware or rulesets vary.**
  - Concern: Weapon metadata exposes its cost, but player controllers still hardcode movement, extraction and recipe costs. Evaluate explicit capability/recipe metadata so policies can adapt without privileged queries.
  - Related: `define-manufactured-hardware-recipes`
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [RULES] `support-stranded-unit-recovery` — **Provide a legitimate means of recovering depleted units when rescue mechanics arrive.**
  - Concern: Zero-energy units remain present but cannot move to a charger. Wreckage recovery and integrity repair do not transfer energy or rescue an intact depleted unit. Consider physical energy transfer or recovery by another unit; do not make remote recovery magical.
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [RULES] `define-resource-interaction-authorization` — **Define resource interaction permissions before competing civilizations or restricted infrastructure.**
  - Concern: Current resource actions use proximity and capabilities, not ownership. Specify legitimate access to deposits, storage, chargers and manufacturing when ownership becomes gameplay.
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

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

### P2 Normal

- [TOOLING] `measure-persistent-world-storage-growth` — **Measure database growth, commit latency and recovery time under sustained execution.**
  - Concern: Every committed tick retains accepted inputs, events, controller continuation and diagnostics, alongside periodic complete checkpoints. Short fixed encounters do not establish storage cost or operational latency for a long-lived civilization.
  - Recommendation: Measure sustained runs with recorded tick counts, world/deployment sizes, controller-memory and message volumes, checkpoint cadence and runtime/storage environment. Report database growth, commit latency and startup/full-verification time before choosing compaction, retention or performance changes; do not discard required history to improve measurements.
  - Evidence: Increment 0.9b adds a reproducible single-starter server lifecycle and measurement run; see docs/records/SERVER_VALIDATION.md. This small local workload does not settle representative long-lived growth or retention policy.
  - Related: `support-checkpoint-based-fast-recovery`
  - Upgrade evidence: Offline upgrades retain both the original archive and copied handoff/artifacts; no sustained storage or startup-growth claim follows from the disposable migration tests.
  - Source: User architectural review of increment 0.9a, vhata/axium#9, 2026-12-07.

- [TOOLING] `benchmark-controller-invocation-overhead` — **Benchmark the cost of launching controllers on every tick.**
  - Concern: A fresh subprocess is launched for every controller on every tick. This will become expensive, particularly in laboratory simulations.
  - Recommendation: Measure representative live and laboratory workloads before choosing an optimization.
  - Source: User review of increment 0.4, vhata/axium#2, 2026-12-06.

- [TOOLING] `evaluate-controller-memory-growth` — **Evaluate discovered-map memory growth against controller transport limits.**
  - Concern: The explorer retains its entire discovered terrain map in JSON memory, serialized in each invocation's request and replacement response. Larger worlds may exceed operational byte limits or make serialization expensive.
  - Recommendation: Measure memory size and invocation costs over larger exploration runs, including behavior at request and output limits, before choosing player-side storage policies or transport changes.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [TOOLING] `measure-radio-receive-load` — **Measure aggregate radio observations against host transport limits.**
  - Concern: One bounded transmission per sender limits each action, but many senders can target the same receiver. A sufficiently large legitimate inbox can exceed the runtime request limit; the recipient then misses that tick's expiring messages.
  - Recommendation: Measure representative fleets before choosing receive budgets, scheduling or player acknowledgement/retry policies. Keep operational transport limits distinct from gameplay bandwidth and avoid exposing hidden sender counts through outcomes.
  - Related: `evaluate-controller-memory-growth`
  - Source: Increment 0.7 radio admission and one-tick inbox design, task/milestone-zero-07, 2026-12-06.

### P3 Low

- [TOOLING] `profile-entity-component-lookups` — **Profile entity and component lookups once worlds become substantial.**
  - Concern: Entities and components are stored in sorted tuples, with linear lookups.
  - Recommendation: Fine for now. Profile once worlds become substantial.
  - Source: User review of increment 0.2, 2026-12-05.

- [TOOLING] `measure-world-validation-cost` — **Measure whole-world validation costs before changing its guarantees.**
  - Concern: The registry checks the entire world after successful actions.
  - Recommendation: Potential scaling bottleneck. Keep the correctness guarantees until measurements justify changing them.
  - Source: User review of increment 0.2, 2026-12-05.

- [TOOLING] `profile-camera-observation-cost` — **Measure visibility projection costs before optimizing larger worlds.**
  - Concern: The simple camera implementation traces one ray per candidate cell and scans positioned entities; the coordinator also verifies next-tick projections before committing. Large maps and ranges could make trusted projection expensive.
  - Recommendation: Profile representative scenarios before adding spatial indexes, ray caches or observation budgets; preserve visibility and transaction semantics.
  - Source: Increment 0.5 implementation, task/milestone-zero-05, 2026-12-06.

- [TOOLING] `handle-exploration-under-dynamic-occupancy` — **Develop player-software exploration policies for changing occupancy.**
  - Concern: The example explorer may wait indefinitely or repeatedly encounter blocked routes when other units move unpredictably. Static single-unit demonstrations do not establish progress in those conditions.
  - Recommendation: Explore replanning, retry and waiting policies using legitimate observations and instance memory in reproducible multi-unit scenarios. Treat this as a player-software challenge; changes to engine movement policy require a separate gameplay decision.
  - Source: User review of increment 0.5, vhata/axium#4, 2026-12-06.

- [RULES] `evaluate-resource-contention-progress` — **Evaluate progress and fairness under repeated resource contention.**
  - Concern: The conservative resource-v1 policy rejects every claimant when aggregate extraction or delivery exceeds a starting balance or capacity. Repeated identical contention can make no progress even when some individual transfer could succeed.
  - Recommendation: Evaluate player coordination and alternative allocation policies under matched scenarios before changing fairness or adding initiative; preserve deterministic accounting and information boundaries.
  - Source: Increment 0.6 admission design, task/milestone-zero-06, 2026-12-06.

- [TOOLING] `coordinate-fleet-heartbeat-periods` — **Coordinate heartbeat periods and missing-report policies for larger fleets.**
  - Concern: The communicating example demonstrates one expedition with a fixed six-tick timeout. Its base can rotate known recipients, but a larger roster can take longer than that timeout to receive a heartbeat even with reliable physical reach.
  - Recommendation: Compare player-side schedules, agreed leases or report aggregation under matched multi-unit scenarios. Derive suspicion only from legitimate messages and local time; do not add an authoritative connected-to-base flag or change the radio allowance merely to hide a software scheduling problem.
  - Related: `measure-radio-receive-load`
  - Source: Increment 0.7 player-software implementation review, task/milestone-zero-07, 2026-12-06.

- [RULES] `evaluate-radio-payload-budget` — **Evaluate whether the fixed radio payload allowance produces enjoyable gameplay.**
  - Concern: The 1024-byte transmission allowance encourages compact application messages. Map sharing and fleet coordination may reveal whether that constraint creates interesting decisions or merely tedious encoding work.
  - Recommendation: Compare representative player protocols and payload budgets when those activities matter. Keep gameplay bandwidth separate from host transport safety limits, and use play evidence before retaining or changing the allowance.
  - Related: `measure-radio-receive-load`, `coordinate-fleet-heartbeat-periods`
  - Source: User architectural review of increment 0.7, vhata/axium#6, 2026-12-06.

- [TOOLING] `evaluate-gathering-across-generated-worlds` — **Evaluate gathering and return policies across generated environments.**
  - Concern: The 0.6 comparison uses one hand-authored corridor. Use matched seeds, retain degenerate cases, and report return, delivery, energy and stranding outcomes without leaking authoritative maps.
  - Related: `handle-exploration-under-dynamic-occupancy`
  - Source: Architectural review of increment 0.6, vhata/axium#5, 2026-12-06.

- [TOOLING] `evaluate-combat-and-recovery-across-worlds` — **Evaluate encounter policies across generated terrain and varied component configurations.**
  - Concern: The 0.8 comparison uses one fixed guarded-deposit scenario plus a separate lethal variant. It establishes functional contracts, not balance or general tactical superiority.
  - Recommendation: Use matched held-out scenarios and seeds, retain failures, and compare retreat, collection, recovery, energy, damage and information outcomes through legitimate player interfaces. Avoid a universal victory score.
  - Related: `evaluate-gathering-across-generated-worlds`
  - Source: Increment 0.8 synthetic encounter evidence, vhata/axium#8, 2026-12-06.

## Waiting

### P2 Normal

- [TOOLING] `fail-serve-on-uninitialized-data-directory` — **Make `serve` exit with a clear message when the data directory holds no world.**
  - Concern: `axium-server serve` pointed at an empty or wrong directory keeps running with `/livez` 200 and `/readyz` 503 and may leave a lock file behind. An operator who mistyped a path sees a running server that never becomes ready.
  - Recommendation: Fail fast before binding the port when initialization files are missing, naming the directory and the `init` command. Keep the failed-but-live state for errors that appear after a valid start.
  - Starting point: packages/server/src/axium_server/coordinator.py startup; packages/server/src/axium_server/cli.py serve.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.
  - Depends on: `report-empty-data-directory-as-uninitialized`

- [TOOLING] `pin-checks-workflow-actions` — **Pin the actions in the checks workflow by commit.**
  - Concern: `.github/workflows/documentation.yml` uses commit-pinned actions; `.github/workflows/checks.yml` still uses tag references.
  - Recommendation: Pin them the same way. CI changes need the user's approval in that turn.
  - Starting point: .github/workflows/checks.yml.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.
  - Blocked by: Owner approval to change CI in the implementation turn.

- [TOOLING] `extend-supported-world-upgrade-paths` — **Add reviewed migration paths when a subsequent implementation requires them.**
  - Concern: The implemented schema2-to-epoch1 path supports the exact 0.9c source and unchanged gameplay, protocol and Python runtime. It does not accept an already migrated schema-3 civilization or future rules/runtime formats.
  - Recommendation: Before shipping an incompatible implementation intended for retained worlds, register a concrete source/target path with original-runtime export and explicit state conversion. Preserve multiple originating histories, globally unique receipts, immutable artifact identities and ownership across every boundary; verify each segment with its original implementation. Do not infer compatibility from version labels or introduce arbitrary runtime retrieval or migration scripting.
  - Starting point: docs/UPGRADING.md and axium_server.upgrade; retain an actual supported source installation and meaningful civilization fixture for each new path.
  - Related: `handle-controller-protocol-evolution`, `capture-controller-dependency-closures`
  - Source: Supported-path scope and independent review of todo/define-durable-world-upgrade-policy, vhata/axium#15, 2026-12-08.
  - Blocked by: A specific new source and target implementation pair to support.

### P3 Low

- [DOCS] `validate-future-component-field-invariants` — **Validate field invariants as additional gameplay components arrive.**
  - Concern: The generic component contract checks outer types and immutability. Position, Camera, Radio, component integrity, Weapon, Wreckage and resource balance/capacity/rate fields now have explicit validation; future payloads still need their own checks.
  - Recommendation: Define and test each new component's field invariants without introducing speculative generic schemas.
  - Remaining from: `define-component-field-invariants`
  - Source: User review of increment 0.2, 2026-12-05; camera portion implemented by increment 0.5, D051; resource fields by
    increment 0.6, D056; radio range and message payloads by increment 0.7, D061/D064; combat fields by increment 0.8, D068/D069, 2026-12-06.
  - Blocked by: A new component with concrete field invariants.

- [TOOLING] `parallelize-controller-execution` — **Allow concurrent controller execution without changing movement priority.**
  - Concern: Controllers currently execute sequentially. Many slow controllers could substantially delay a live tick.
  - Recommendation: Introduce concurrent execution while preserving shared tick-start observations and deterministic action resolution.
  - Source: User review of increment 0.4, vhata/axium#2, 2026-12-06.
  - Depends on: `benchmark-controller-invocation-overhead`

- [RULES] `extend-adapters-for-future-capabilities` — **Add explicit controller adapters as further gameplay capabilities emerge.**
  - Concern: The authority now explicitly supports movement, extraction, delivery, charging, manufacturing, radio transmission, attacks, recovery, repair and their permitted observations. Other future capabilities still need wire conversions and information policies.
  - Recommendation: Extend the supported action sets deliberately without exposing arbitrary trusted actions or components through registry membership.
  - Remaining from: `generalize-controller-action-adapters`
  - Source: User review of increment 0.4, vhata/axium#2, 2026-12-06; resource-action portion implemented by increment 0.6, D059; radio portion by increment 0.7, D064; combat portion by increment 0.8, D074, 2026-12-06.
  - Blocked by: A new player capability and its observation policy.

## Ready for separate work

### P1 High

- [TOOLING] `reject-deeply-nested-memory-without-failing-world` — **Stop a deeply nested deployment memory from putting the world into the failed state.**
  - Concern: A deployment whose starting memory is nested about 200 levels deep is answered with `world_failed` (503) and latches the world as `failed` with `error_code: transition_failure` and `recovery_required: true`; every later command gets `world_unavailable` until the server is restarted. Measured with nested lists: `invalid_memory` from 64 to 150 levels, `world_failed` at 200, `invalid_request` at 400. The server log shows `DeploymentRequest.model_validate_json` in player.py raising a pydantic recursion-limit `ValidationError` on the owner thread, which the coordinator treats as a world failure. One authenticated request stops the world.
  - Recommendation: Reject over-deep bodies with one code before they reach the owner thread, treat validation errors there as request errors, and add a regression test across the three depth bands.
  - Starting point: packages/server/src/axium_server/player.py request validation; app.py body middleware; coordinator.py failure handling.
  - Related: `remove-unreachable-error-codes`.
  - Source: Independent review of the player documentation rewrite, task/docs-player-path, 2026-12-09.

- [TOOLING] `preserve-backlog-fields-on-update` — **Stop `backlog update` and `backlog create --entry-id` from silently discarding existing note content.**
  - Concern: `backlog update` sends default values for every option not given, so updating a title reopens a closed note and clears its description and references. `backlog create --entry-id X` is a PUT that overwrites an existing note X without warning.
  - Recommendation: Decide between partial-update semantics in the client (read, merge, write) and an explicit replace command; make overwriting an existing entry on create an error or require a flag.
  - Starting point: packages/client/src/axium_client/cli.py backlog commands; packages/client/src/axium_client/client.py put_backlog.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.
  - Scope: Merge only supplied fields on update. Reject a create over a different existing note and allow an identical retry. Keep explicit SDK replacement available and document concurrent edits.

- [TOOLING] `detect-relocated-world-copies` — **Detect a copied world that still runs controller files from its original directory.**
  - Concern: A copy of a data directory served from a new path opens without error while the original still exists, because controller commands hold the original's absolute artifact paths. The copy then depends on files outside itself, and fails with `software_unavailable` once the original is removed.
  - Recommendation: Refuse to open a world whose recorded artifact paths are outside its own data directory, with a message that names both paths.
  - Starting point: packages/server/src/axium_server/player_store.py; packages/persistence/src/axium_persistence/identity.py.
  - Source: Documentation rewrite of the operator pages, task/docs-operator-path, 2026-12-09.

### P2 Normal

- [TOOLING] `return-coded-errors-for-unknown-routes` — **Return the documented error shape for unknown paths and methods.**
  - Concern: An authenticated request for an unknown path or wrong method gets FastAPI's default `{"detail": "Not Found"}` (404) or `{"detail": "Method Not Allowed"}` (405) instead of `{"error": CODE}`, so the client reports a bare `http_error`. `/docs` and `/redoc` answer 401 without a token and 404 with one, which misleads someone looking for an API browser.
  - Recommendation: Add handlers that return coded `not_found` and `method_not_allowed` errors, and test them.
  - Starting point: packages/server/src/axium_server/app.py.
  - Source: Documentation rewrite of the player pages, task/docs-player-path, 2026-12-09.

- [TOOLING] `remove-unreachable-error-codes` — **Remove or expose the `invalid_interval` and `unknown_command` error codes.**
  - Concern: Both codes exist in the coordinator and player layers but cannot be reached over HTTP, because request validation in `app.py` rejects the same inputs first as `invalid_request`. The interval bounds are defined twice.
  - Recommendation: Keep one definition of each bound, and either map the validation failure to the specific code or delete the dead code.
  - Starting point: packages/server/src/axium_server/app.py; coordinator.py; player.py; settings.py.
  - Related: `reject-deeply-nested-memory-without-failing-world`.
  - Source: Documentation rewrite of the player pages, task/docs-player-path, 2026-12-09.

- [TOOLING] `make-backlog-create-retry-safe` — **Make `backlog create` safe to retry without `--entry-id`.**
  - Concern: Without `--entry-id` the client generates a new random ID on every invocation, so repeating a `create` after a timeout stores a duplicate note unless the user copies the ID out of the error output.
  - Recommendation: Print the generated ID before sending, or derive it so that a repeat is recognizable; document the chosen behaviour.
  - Starting point: packages/client/src/axium_client/client.py put_backlog; cli.py.
  - Related: `preserve-backlog-fields-on-update`.
  - Source: Documentation rewrite of the player pages, task/docs-player-path, 2026-12-09.
  - Scope: Show the generated ID on standard error before sending. Retry with that ID and the same content.

- [TOOLING] `report-missing-token-locally` — **Report a missing token in the client before sending a request.**
  - Concern: With no token configured the client sends the request unauthenticated and prints the server's generic `unauthorized`, which does not tell a newcomer that `AXIUM_TOKEN_FILE` is unset.
  - Recommendation: Fail with `invalid_configuration` and a message naming the variables when no token source is configured, except for the three public routes.
  - Starting point: packages/client/src/axium_client/config.py; transport.py.
  - Source: Documentation rewrite of the player pages, task/docs-player-path, 2026-12-09.

- [TOOLING] `explain-missing-program-path-failure` — **Say why a world fails when its program directory moves.**
  - Concern: A world records the full path of the `.venv/bin/python` that created it. Moving or deleting the checkout gives `controller executable is missing`, which does not name the path or say that the checkout location matters.
  - Recommendation: Include the recorded path in the logged failure, and consider recording the interpreter's resolved path instead of the virtual environment's.
  - Starting point: packages/persistence/src/axium_persistence/identity.py; packages/server/src/axium_server/starter.py.
  - Source: Documentation rewrite of the operator pages, task/docs-operator-path, 2026-12-09.

- [TOOLING] `report-empty-data-directory-as-uninitialized` — **Report an existing directory with no world as uninitialized.**
  - Concern: `serve` on a missing directory reports `initialization_required`, but on an existing empty directory it reports `persistence_failure` (`unable to open database file`) and leaves an `.owner.lock` behind.
  - Recommendation: For owner startup, check for the database before opening it and report `initialization_required`; do not create the lock file in a directory that holds no world.
  - Starting point: packages/server/src/axium_server/coordinator.py; ownership.py.
  - Source: Documentation rewrite of the operator pages, task/docs-operator-path, 2026-12-09.

- [TOOLING] `pin-container-base-image-digest` — **Pin the container base image by digest.**
  - Concern: The Dockerfile names `python:3.12.12-slim-bookworm` by tag. A world checks the interpreter's bytes, so an image rebuilt later from the same source can fail to open a world if the tag has been republished.
  - Recommendation: Pin the base image digest, and document saving the built image as the supported way to keep a world.
  - Starting point: Dockerfile.
  - Source: Documentation rewrite of the operator pages, task/docs-operator-path, 2026-12-09.

- [TOOLING] `avoid-shared-compose-image-tag` — **Stop separate checkouts from overwriting each other's container image.**
  - Concern: `compose.yaml` sets `image: axium:local`, so `docker compose build` in a second checkout retags the image a running project from the first checkout depends on.
  - Recommendation: Drop the fixed image name so Compose names the image after the project, or derive the tag from the source revision.
  - Starting point: compose.yaml; docs/SERVER.md; docs/UPGRADING.md.
  - Source: Documentation rewrite of the operator pages, task/docs-operator-path, 2026-12-09.

- [TOOLING] `tidy-upgrade-command-output` — **Make export and upgrade output easier to check.**
  - Concern: `upgrade` and `validate` print one very long line that includes the full source-file manifest, an existing output path surfaces as a raw `[Errno 17] File exists`, and `history/` is created with default permissions because the 0700 mode applies only to the leaf directory.
  - Recommendation: Print a short summary with the manifest behind an option, name the path in the refusal, and create `history/` with mode 0700.
  - Starting point: packages/server/src/axium_server/upgrade.py; scripts/export_world.py.
  - Source: Documentation rewrite of the operator pages, task/docs-operator-path, 2026-12-09.

- [TOOLING] `reject-retain-on-install-in-cli` — **Reject `deployments install --memory-mode retain` in the client.**
  - Concern: The CLI accepts `retain` for `install`, but the server only allows it for `replace` and answers with a generic 422 `invalid_request`.
  - Recommendation: Restrict the CLI choice per subcommand or report a specific local error, and cover it with a test.
  - Starting point: packages/client/src/axium_client/cli.py; packages/server/src/axium_server/player_models.py.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `handle-memory-exceeding-request-limit` — **Define what happens when a controller's memory grows past the request size limit.**
  - Concern: Memory is sent in each request and returned in each response, both capped at 1 MiB. A response over the cap fails as `output_limit`. A controller whose memory then pushes the request over the cap fails with `request_limit` until a smaller observation fits or memory is reset. A permanently oversized request can strand the unit. Nothing warns the author as memory approaches the limit.
  - Recommendation: Confirm the behaviour with a test, then choose a policy: reject an oversized memory at the response that produces it, expose memory size to the controller, or document the cap as a deliberate constraint.
  - Starting point: packages/runtime/src/axium_runtime/runtime.py limits; docs/CONTROLLERS.md failure codes.
  - Related: `evaluate-controller-memory-growth`
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.
  - Scope: Keep the transport cap. Exercise temporary and persistent oversize requests and document both outcomes.

- [TOOLING] `report-world-version-in-inspect` — **Show a world's schema and implementation identity in `inspect` and `validate`.**
  - Concern: Neither command prints the storage schema version or which implementation created the world. An operator cannot tell whether the upgrade guide applies to their world, or why a world refuses to start, without reading the database.
  - Recommendation: Print schema version, epoch and a short implementation fingerprint, and make the identity-mismatch error say which package changed.
  - Starting point: packages/server/src/axium_server/cli.py inspect; packages/server/src/axium_server/upgrade.py validate output.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `configure-server-logging` — **Give the server deliberate log output.**
  - Concern: Axium's own loggers are not configured. Uvicorn prints its start-up and shutdown lines, but server failures reach stderr only through Python's last-resort handler, access logging is off, and nothing is written to a file. Operators are told to inspect logs that mostly do not exist.
  - Recommendation: Configure a format and level for the server process, log lifecycle events (start, ready, pause, resume, failure with error code), and document where output goes natively and under Docker.
  - Starting point: packages/server/src/axium_server/cli.py uvicorn settings; packages/server/src/axium_server/coordinator.py logger.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `test-tutorial-against-live-server` — **Run the first-controller tutorial and starter workflow against a real server in automated tests.**
  - Concern: No automated test runs the tutorial's command sequence or `civilization-starter/workflow.py` over HTTP. The numbers the tutorial quotes (entity IDs, steps needed, matter thresholds) are checked only by hand and can drift.
  - Recommendation: Add an end-to-end test that initializes a starter world, starts the server, and drives the tutorial steps and `workflow.py run` and `verify` through the installed client. Mind the heavy-run concurrency cap.
  - Starting point: examples/server_lifecycle.py for process handling; docs/GETTING_STARTED.md for the sequence.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

### P3 Low

- [DOCS] `reconcile-operation-id-length` — **Reconcile the documented operation ID syntax between persistence and the player API.**
  - Concern: docs/PERSISTENCE.md allows operation IDs of 1 to 128 characters including `:`, while the HTTP API accepts only the 1 to 64 character label form. The `initial:` namespace explains the colon but not the length.
  - Recommendation: State both limits and why they differ in the persistence page, or align them.
  - Starting point: docs/PERSISTENCE.md operation ID section; packages/server/src/axium_server/player_models.py.
  - Source: Documentation rewrite of the player pages, task/docs-player-path, 2026-12-09.

- [TOOLING] `tidy-starter-civilization-sources` — **Remove misleading leftovers from the copyable starter civilization.**
  - Concern: `civilization-starter/factory.py` writes a `limit` value into memory that it never reads, which misleads anyone studying how memory works. `workflow.py` imports `JSON` and `Object` from the internal `axium_client.transport` module although it is presented as using only the documented client API.
  - Recommendation: Drop the unused memory field (with the matching test update) and export or avoid the internal types.
  - Starting point: civilization-starter/factory.py, civilization-starter/workflow.py, packages/client/tests/test_civilization.py.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `keep-docs-dependencies-across-checks` — **Stop the product check from uninstalling the documentation tools.**
  - Concern: `scripts/docs-build.sh` installs the `docs` dependency group into the shared `.venv`; `scripts/check.sh` then syncs without it and removes it, so alternating between the two reinstalls the group every time.
  - Recommendation: Either sync the docs group in both, or give documentation its own environment.
  - Starting point: scripts/docs-build.sh, scripts/check.sh.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [DOCS] `credit-licence-in-site-footer` — **Show the licence in the documentation site footer.**
  - Concern: The site has no copyright or licence line although the repository is MIT licensed.
  - Recommendation: Add a `copyright` setting to zensical.toml that links the licence.
  - Starting point: zensical.toml.
  - Source: Documentation audit for the reader-focused rewrite, task/docs-front-door, 2026-12-08.

- [TOOLING] `support-application-message-reliability` — **Demonstrate application acknowledgements, retries and deduplication in player software.**
  - Concern: Received messages expire after one tick even if the receiving controller crashes. Heartbeats and repeated telemetry do not establish reliable application delivery or prevent duplicate application effects after retries.
  - Recommendation: Add a focused player-software example using acknowledgements, bounded retries and message identifiers for deduplication under loss and controller failure. Keep reliability in legitimate radio messages and independent local memory rather than introducing a privileged mailbox or bypassing physical communication limits.
  - Related: `coordinate-fleet-heartbeat-periods`
  - Source: User architectural review of increment 0.7, vhata/axium#6, 2026-12-06.
