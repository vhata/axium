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

## Implementation and evidence

The implementation follows the boundary above, with the source origin hash
as civilization identity. All historical pins receive additional verified
destination-path bindings; original bindings remain unchanged. Target startup
checks the retained source declaration, inherited catalog, ownership,
installation knowledge, initial session and continuity. These checks do not
replay old gameplay under target rules. D095–D096 record the decisions.

The full product gate passed (1,336 product and 55 workflow/documentation
helper tests, strict typing, lint/format and seven package builds). The
subsequent lineage regression and complete epoch/import suites passed
92 focused tests; independent review reran 61 importer, 63 persistence and
13 exporter tests. The canonical documentation gate passed its strict site
build and 28 documentation regressions. Final hosted checks attach to the PR.

Original macOS and Colima processes exported meaningful tick-76/revision-80
worlds. The destination opened paused at tick 76/revision 81. The final
Colima image resumed through authenticated HTTP to tick 83 and recovered in
a new container. Seven original-runtime ticks on a separate database copy
matched the complete destination session except deliberate argv relocation;
the original volume remained unchanged. Unsupported conversion, source-owner
contention and process termination at export/import boundaries were exercised.
Exact images, source fingerprints, scenario/software versions, hashes and
evidence limits are in docs/DEVELOPMENT_HISTORY.md. Local raw logs and browser
captures remain in this worktree's `.docket/` directory.

Independent review closed alias-path rejection, private diagnostic redaction,
inherited catalog completeness and source-lineage consistency findings with
regressions. The original TODO's supported-upgrade outcome is resolved;
`extend-supported-world-upgrade-paths` records the separate future-path work.
Existing broader protocol, catalog, fast-recovery and growth entries remain.
