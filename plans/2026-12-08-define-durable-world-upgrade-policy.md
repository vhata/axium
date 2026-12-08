# Durable civilization upgrades

## Objective and baseline

Implement TODO `define-durable-world-upgrade-policy` before increment 0.9d
and long-lived player investment. Start at merged `6505202`, including the
canonical documentation website and publication workflow. One branch and
PR; user retains merge and deployment authority.

## Design and supported increment

Use an offline, explicit migration from the exact schema-2 implementation
at this baseline to a schema-3 epoch origin. The source installation runs a
standalone exporter outside fingerprinted packages, verifies retained
history without controllers, and produces a versioned private bundle.
The target validates the handoff, preserves the original database verbatim,
and begins a new segment at the same tick and source revision plus one.
Source history is verified only by its original runtime; target recovery
replays only the new segment. Strict source and server fingerprints remain.

The first path preserves combat-v1, protocol 5, canonical format 1, exact
Python identity/executable bytes, and standalone managed artifact packaging.
It changes no gameplay state or memory. Explicit path rebinding preserves
both original and relocated artifact pins. Different interpreters, rules,
protocols, dependency packaging and arbitrary migration scripts are rejected.

Carry complete session state, historical bindings and operation requests /
receipts, computed manufactured ownership, original installation knowledge,
catalog and exact artifacts, backlog, home provenance, initialization data,
interval and credential. The destination deliberately starts paused and
clears the interrupted-operation flag; preserve source settings in evidence.

## Work and ownership

1. Source exporter: original-process verification, exclusive lease and writer
   reservation, complete canonical handoff, durable publication last.
2. Persistence: strict epoch origin, monotonic revisions, historical pins and
   receipts, provenance validation and per-segment recovery.
3. Integration: target validation and import, incomplete-destination guard,
   operator CLI, complete-world validation, process/container demonstrations.
4. Documentation: operational walkthrough, compatibility matrix, diagrams,
   decision records and scoped queue resolution using canonical sources.
5. Independent review of each author's actual changes and the integrated
   result; authors fix findings and reviewers verify dispositions.

Independent writers use isolated worktrees. At most two heavy checks/builds
run concurrently. Coordination and evidence remain on the single TODO PR.

## Validation

Cover unsupported versions and fingerprints, malformed handoffs and state,
source ownership, interrupted export/import, existing destinations, exact
artifact/memory retention, historical retries/conflicts, manufactured
ownership, player knowledge, backlog/settings, pending/received radio and
RNG continuation. Demonstrate distinct real source/target processes, source
recovery after failed import, target paused recovery and ordinary autonomous
continuation. Exercise isolated Docker volumes on Colima when available.

Run the repository product/workflow/package checks, documentation gate,
queue/link/marker checks and independent review. Record exact source/target
identities, scenarios, seeds and limits in development evidence. Keep fast
recovery, compaction, storage measurement, protocol evolution, historical
player investigation and runtime orchestration deferred.
