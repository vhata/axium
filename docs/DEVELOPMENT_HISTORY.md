# Development history

This is a concise record of milestone acceptance context, not a second
decision log or a separate work queue. [Decisions](DECISIONS.md) records
implementation choices; [Roadmap](ROADMAP.md) tracks planned work;
[TODO](../TODO.md) tracks actionable deferred concerns. Hosted review
and CI evidence remains in GitHub. This history is reconstructed from
the founding design and milestone reviews, not an independent full
codebase review.

## 0.1 — Logical time and kernel

Commits [b248606](https://github.com/vhata/axium/commit/b248606),
[832b4f0](https://github.com/vhata/axium/commit/832b4f0) and
[af27302](https://github.com/vhata/axium/commit/af27302); D035–D038.

Accepted the dependency-free deterministic kernel, logical ticks,
transactional RNG, lazy accelerated execution, in-memory snapshot forks
and tests across processes/hash seeds. CI success was checked during
review; tests were not independently executed by the design reviewer.
Recursive immutability was originally contractual, RNG copying per tick
was accepted pending evidence of cost, and durable schemas, cross-version
replay and verified ruleset identity remained open.

## 0.2 — Entities, components and registered actions

D039–D042; reviewed branch head
[0685b32](https://github.com/vhata/axium/commit/0685b32).

Accepted the unchanged kernel boundary, stable world-local IDs, typed
component composition, capability union, tick-start preparation followed
by current-state checks, and explicit rejection/rollback semantics.
The initial review did not find CI for the feature branch; architectural
acceptance was conditional on checks. The implementation subsequently
landed before 0.3. Sorted tuple lookups, whole-world validation, full-state
prepared batches, one component per key, conditional capabilities, field
invariants and mixed-action resolution were deferred rather than expanded
into premature refactors. See the corresponding TODO entries.

## 0.3 — Geography

[PR #1](https://github.com/vhata/axium/pull/1); D044–D046.

Accepted seeded immutable square terrain, four-direction movement and a
conservative tick-start occupancy policy. All contenders lose when a
destination is contested; swaps and chains into vacated cells are blocked.
Independent moves do not gain priority from ordering. The policy is
provisional; it is not a combat policy. GitHub Actions success was
checked; the author reported 146 product and 15 workflow tests.
The user merged the PR and filed topology coupling and position versus
movement obstruction as deferred concerns.

## 0.4 — Autonomous controllers

[PR #2](https://github.com/vhata/axium/pull/2); D047–D050.

Accepted the versioned JSON contract, independent trusted subprocesses,
own-state observation boundary, actor binding, transactional memory and
authoritative replay from recorded inputs. Standalone wandering software
demonstrates real player code independent of engine internals. GitHub
Actions success was checked; the author reported 309 product and 15
workflow tests. The reviewer inspected the implementations but did not
independently run the suite. PR #2 landed; its duplicate at the same
implementation tip was not an additional delivery.

Deferred work already in TODO includes continuation/diagnostic records,
invocation cost, concurrent controller execution, production coordination,
action adapters, artifact identity and entity-loss lifecycle. Subprocesses
are not a sandbox. The current example coordinator and developer map are
not a production server or player interface.

## 0.5 — Sensors and exploration

[PR #4](https://github.com/vhata/axium/pull/4); D051–D054.

Typed cameras grant bounded current observations through protocol version 2.
Conservative deterministic occlusion hides terrain and entities; the separate
explorer builds its own map and routes around observed obstacles. The matched
headless comparison retains the blind baseline and an isolated-cell seed,
with developer maps and coverage denominators kept outside player inputs.
Camera geometry, hidden-state noninterference, independent memory, shared
starting views and transactional/replay behavior have focused tests.

The full laboratory, hardware damage/power, radio, persistence and player UI
remain future work. This increment does not establish untrusted-code
isolation, dynamic-world exploration guarantees or gameplay balance.

## 0.6 — Base, energy and resources

[PR #5](https://github.com/vhata/axium/pull/5); D055–D060.

Stationary nonblocking fixtures compose a physical base and finite deposits
without kernel entity classes. Explicit resource admission reserves starting
balances, capacity and destinations; extraction, delivery, charging and
manufacturing preserve accounting and rollback. Protocol version 3 exposes
own resources and hardware-gated local contacts while keeping remote
quantities private. Manufactured units start empty and gain an optional
local software deployment only after their creation tick commits.

Standalone gathering software discovers deposits, builds its own map and
reserves return energy. In the matched 100-tick scenario, the safe policy
delivers six matter over three returns and manufactures a working unit;
the reckless policy delivers nothing and strands its unit. This demonstrates
operational choices and expansion, not economy balance or fleet coordination.
External base power, conservative contention, future combat protection,
communications and durable civilization progress remain bounded limitations.

The four outstanding 0.5 architectural concerns were already recorded in
TODO: observation-safe identities, protocol migration, memory growth and
dynamic-occupancy exploration. They remain open. Resource work resolves
position versus obstruction and narrows hardware availability, action
adapters and mixed-action resolution without claiming their future portions.

## 0.7 — Communications and disconnected autonomy

[PR #6](https://github.com/vhata/axium/pull/6); D061–D065.

Typed Radio hardware enables direct addressed transmissions under finite
physical reach. Radio admission permits one bounded send alongside one
physical operation without changing resource contention or manufacturing.
Eligibility uses send tick-start positions; acceptance does not acknowledge
delivery. Delayed pending and received messages are immutable world state,
covered by snapshots, replay and transactional publication.

Protocol version 4 projects only the recipient's inbox and own radio range.
Standalone base and expedition software exchange heartbeats and reports,
age last-known telemetry, detect missing contact and continue independently.
The matched demonstration contrasts returning over remembered terrain with
waiting indefinitely beyond coverage. Fallback is player code, and developer
world/network diagnostics never become base knowledge.
In the matched 40-tick trials, resilient software delivers two matter,
recharges and reports a retained distant discovery; waiting software ends
with two matter aboard and 11 energy but no delivery or restored contact.

The 0.6 architectural concerns about resource fairness, external power,
identity privacy, protocol migration and controller memory remain queued.
Review of its fixed manufacturing composition adds a separate hardware-recipe
follow-up; aggregate radio receive load and fleet heartbeat scheduling are
also deferred. No combat, damage,
automatic routing, remote deployment, durable persistence, server, frontend,
multiplayer or untrusted-code isolation is established by this increment.

The architectural reviews of 0.5–0.7 inspected the main implementations
and verified successful hosted CI, but did not independently execute
the suites. The PR authors reported 366, 599 and 773 product tests
respectively, plus 15 workflow tests at each increment. The comparisons
remain synthetic demonstrations. The deferred findings from all three
reviews are recorded in TODO, including operational cost discovery,
stranded recovery, generated-world gathering and resource permissions.

## 0.8 — Damage, combat and recovery

The component state now distinguishes installed integrity from operational
availability. Optional Structure governs structural failure; no universal
alive, defeated or victory field is introduced. Combat-v1 admits operations
from shared tick-start state, then applies accumulated damage, allowing
mutual attacks and final transmissions. The protected central base has an
explicit component rather than incidental immunity from missing mechanics.

Structural loss preserves identity as finite nonblocking wreckage, retains
remaining material, dissipates battery energy and retires the active
controller deployment and memory. Emitted messages survive sender loss;
delivery requires surviving receiver hardware. Recovery transfers finite
matter, and a local base repair spends matter to restore integrity.
Protocol 5 exposes own conditions and camera-identifiable public hardware
without enemy private state or detailed damage outcomes.

The [combat encounter](COMBAT.md#executable-encounter) compares three matched
32-tick trials on one fixed map with seed 11. Avoidance preserves hardware;
incapacitation disables the guard's weapon and locomotion while collecting
four material without destroying it. Destruction recovers two material
while the expedition continues without camera or radio, returns and repairs.
A separate lethal exposure retires the expedition but preserves its final
legitimate report at base. Reports remain dated player knowledge rather
than destruction notifications.

Validation covers integrity, operational views, hidden-target noninterference,
protection, mutual and mixed operations, recovery/repair conservation,
receiver loss, deployment retirement, replay, continuation and rollback.
The examples remain trusted local synthetic software; they do not establish
gameplay balance, enjoyment, durable recovery or untrusted-code isolation.
Computational hardware, transferable inventories, capture, research and
recovered-code execution remain deferred. D068–D075 record the narrow
implementation choices; remaining mutable-world and wider-scenario work
remains in TODO and [Open questions](OPEN_QUESTIONS.md).

## 0.9a — Durable persistence and transactional recovery

[PR #9](https://github.com/vhata/axium/pull/9); D076–D080.

SQLite stores complete operational checkpoints and an ordered compact
accepted-input/event journal. Each logical tick commits world/RNG,
controller continuation, diagnostics and deployment lifecycle before its
session is published. Recovery verifies retained history without invoking
controller software; exact implementation checks and pinned standalone
Python artifacts distinguish replay from future autonomous continuation.

The fresh-process demonstration reuses the guarded-deposit encounter with
pending messages, damage, finite wreckage and retired controllers. It
compares continued private memories and authoritative state against an
uninterrupted run and exercises process termination before commit and after
commit before publication. Focused tests cover malformed formats, hashes,
ordering, rollback, software availability and manufacturing allocation.
These are local process/SQLite tests, not disk-loss recovery, cross-version
compatibility, hermetic software deployment or untrusted-code isolation.

The proposed 0.9b–0.9e sequence separates production scheduling, player
management, historical investigation and laboratory execution. First
Contact's exit criteria are unchanged. The outstanding 0.8 architectural
concerns about intact resource recovery, specialized hardware inspection,
recoverable simulated computation and composed rulesets remain in TODO;
none becomes a gameplay feature through operational persistence.

## 0.9b — Production session coordination

D081–D085; [operational contract and deployment](SERVER.md).

The outer server runs one durable world independently of player presence.
A dedicated owner thread serializes Store use, monotonic tick scheduling and
operational commands. Pause and interval survive restart; slow ticks skip
missed opportunities, and downtime never advances logical time. Interrupted
ticks recover the durable head and pause for operator action. Trusted
failures remain explicit rather than resetting or continually retrying.

FastAPI exposes liveness, readiness, committed status and boundary-complete
pause/resume/step/interval commands. It never exposes privileged history or
controller memories. Explicit initialization copies verified standalone
starter software into persistent data; Compose describes one non-root
process with loopback exposure and a persistent volume. The fixed starter
reuses gathering, charging and manufacturing with finite matter; new hardware
is not automatically deployed.

The real-process lifecycle demonstration ran the fixed `starter-v1` world,
`combat-v1`, seed 11, protocol 5 and starter gather/manufacture software 3 on
macOS 26.7.1 arm64 / Python 3.12.12. One 60.073-second accelerated sample
(interval 0.1 seconds) committed 599 autonomous ticks; the complete exercise
reached tick 611 across three server processes. It verified pause, exact
single-step, resume, no downtime catch-up, matching complete-session hashes
and private memories after restart, and missing-artifact failure without reset.
Other repository validation was active on the same host.

| Local starter measurement | Result |
| --- | --- |
| SQLite database size, initialization to final tick 611 | 28,672 to 9,863,168 bytes |
| Final entities / active deployments | 4 / 2 |
| Final controller memory, combined UTF-8 bytes | 2,486 |
| Retained checkpoints, cadence five ticks | 123 |
| Five early HTTP single-step completion samples | Median 65.911 ms; maximum 66.614 ms |
| Final controller-free Store recovery | 1.563 seconds |
| Process restart to ready during the exercise | 1.892 seconds |

Step latency includes controller subprocesses, SQLite and HTTP; isolated SQL
COMMIT latency was not measured. This is one small finite scenario and a
short run, not a fleet workload or a long-lived storage bound.

### Container lifecycle verification

On December 8, 2026, the supplied Dockerfile built successfully and the
Compose lifecycle passed on Colima: Docker Engine 29.5.2, Compose 5.8.1,
Buildx 0.39.1, Ubuntu 24.04.4 Linux/arm64 and Python 3.12.12. The tested
code revision was `385609c`; the image identifier was:

```text
sha256:85e6bf0b06e7855a32e9f92276c5a6c34d40a8c48254d47b77555c097b93ccc4
```

The disposable project `axium-09b-check-4befa2812c` used an override only
for its unique image tag and an ephemeral loopback port. The Dockerfile,
service command, non-root user, named-volume mount, health check and
45-second shutdown grace were unchanged. No deployment fix was needed.

| Container acceptance check | Observed result |
| --- | --- |
| Locked image build | All six workspace packages installed successfully. |
| Non-root execution and fresh-volume permissions | Service and init processes ran as UID/GID 10001; `/data`, database and artifacts belonged to that user. Database mode was 0600 and copied scripts were 0400. |
| Explicit initialization | Serving an empty volume failed without creating a database. Explicit `starter-v1`, seed 11 initialization created paused tick 0; a repeated init refused replacement. |
| Autonomous ticking and controls | At a 0.1-second interval, pause held tick 4, single-step committed exactly tick 5, and resume progressed to tick 10. |
| Container removal and recreation | `compose down` removed the container while retaining its volume. A new container recovered tick 10 with matching full-session, snapshot, origin and private-memory hashes, software argv and artifact bytes. |
| Downtime | Two waits totaling at least 4.5 seconds exceeded the saved two-second interval; the committed world did not advance. The recreated service then resumed and reached tick 14. |
| Health and failure recovery | Paused/running worlds were healthy. Removing a pinned script produced `software_unavailable`, HTTP readiness 503 and Docker unhealthy status while liveness stayed responsive. Restoring the exact bytes recovered a healthy paused world at tick 14 without reset. |
| Graceful shutdown | Six Compose stops completed in 0.251–0.332 seconds with application-shutdown completion logs, no OOM kill and exit 143 from handled SIGTERM. |
| Isolation and cleanup | Only the named test project, its containers/network, disposable civilization volume and unique image tag were removed; unrelated resources were preserved. |

Continuity comparisons use authoritative session hashes and immutable
artifact bytes. Operational settings are verified separately: an intentional
pause legitimately changes SQLite file bytes without changing simulation
state. This is real container/volume/process evidence on one local Colima
host, not forced host-reboot, power-loss, cross-platform or unattended
restart-policy acceptance. Service supervision, command idempotency and
scheduler fairness remain separate TODOs.

Player management, historical investigation and isolated laboratories remain
0.9c–0.9e. The First Contact exit criteria remain unchanged. Durable-world
upgrades, checkpoint-based fast recovery and representative storage-growth
measurement remain queued; no compatibility check is weakened.

## Review practice

Keep future milestone acceptance summaries short and link to the relevant
PR and decision records. Use Docket for independent reviews and outstanding
engineering work. Do not infer that green tests prove gameplay enjoyment,
security isolation or guarantees beyond the documented contract.
