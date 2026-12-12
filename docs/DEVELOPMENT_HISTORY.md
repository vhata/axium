# Development history

This page covers the early increments through 0.9c and subsequent work
through the [documentation rewrite](#documentation-rewritten-by-reader).
It records what was checked and what remained open at each milestone.
For later changes, see the [commit history](https://github.com/vhata/axium/commits/main/).
For current features, see [What exists today](STATUS.md).

## How to read it

Entries are in the order the changes were merged, oldest first. The
numbered entries (0.1 to 0.9c) are the increments, the development steps
listed in the [roadmap](ROADMAP.md). The other entries are documentation
and maintenance changes, placed where they happened.

Each entry describes the project as it was when that change merged.
Phrases such as "remains future work", "deferred" and "queued" were true
then and may not be now. Where a later change overtook a statement, a
line in italics beginning "Since then" says so.

Outside those lines and this introduction, the entries that were
already on this page keep their original text, with these edits:

- Headings are punctuated with a colon.
- The reference lines under headings gained links, and some link labels
  were changed to match page titles. The 0.8 entry gained a reference
  line, and the 0.9b line now names the pages that replaced the one it
  cited.
- Sentences that point to a record page were added.
- The 0.8 entry gained the gloss "(its `walking` component)".
- The upgrade entry gained a sentence that defines "schema 2", "source"
  and "target".

Six entries were written later, from the merged changes they describe:
"Design context and milestone history", "Design context before combat",
"Explanatory diagrams and documentation plan", "Documentation checks in
CI and publication", "Documentation link previews" and "Documentation
rewritten by reader".

The entries use these names:

| Name | Meaning |
| --- | --- |
| D035, D076 and so on | Rows in the [decision log](DECISIONS.md). |
| TODO | The repository's queue of deferred work, [TODO.md](../TODO.md). "Queued" and "deferred" refer to it. |
| Docket | The workflow tooling this repository uses for queued work and independent reviews (`docket/CONTRACT.md`). |
| First Contact | The first playable milestone, also called Milestone Zero. The increments are steps toward it. |
| Protocol version | The version of the JSON messages exchanged with controllers. See [Controller protocol](CONTROLLERS.md). |
| Session, Store | The complete state after a tick, and the class that keeps it in SQLite. See [Persistence internals](PERSISTENCE.md). |
| `starter-v1`, `combat-v1` | The name of the starter world's scenario and the ruleset it runs. See [Ruleset internals](RULESETS.md). |
| Seed 11 | The default world seed of `axium-server init`. The runs recorded here that name a seed use it. |
| Product and workflow tests | Tests of Axium's own packages and examples, and tests of the repository's workflow scripts. |

This history is reconstructed from the founding design and the milestone
reviews. It is not an independent review of the whole codebase. Hosted
review and CI evidence remains in GitHub.

## 0.1: Logical time and kernel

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

## 0.2: Entities, components and registered actions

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

## 0.3: Geography

[PR #1](https://github.com/vhata/axium/pull/1); D044–D046.

Accepted seeded immutable square terrain, four-direction movement and a
conservative tick-start occupancy policy. All contenders lose when a
destination is contested; swaps and chains into vacated cells are blocked.
Independent moves do not gain priority from ordering. The policy is
provisional; it is not a combat policy. GitHub Actions success was
checked; the author reported 146 product and 15 workflow tests.
The user merged the PR and filed topology coupling and position versus
movement obstruction as deferred concerns.

## 0.4: Autonomous controllers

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

*Since then: a server arrived in 0.9b and a player interface in 0.9c.*

## Design context and milestone history

[PR #3](https://github.com/vhata/axium/pull/3). Documentation only.

Added ten illustrative [gameplay scenarios](GAMEPLAY_SCENARIOS.md) with
the design intent behind each, so that the reasons for earlier choices
would survive outside review conversations. This page was started in the
same change, with entries for 0.1 to 0.4, and the roadmap gained the
proposed sequence of remaining increments. The change also separated two
ideas that had been blurred: limits the host places on a controller
process, and limits that simulated hardware places on a unit. The
scenarios describe intended experiences and are not required features.

## 0.5: Sensors and exploration

[PR #4](https://github.com/vhata/axium/pull/4); D051–D054.

Typed cameras grant bounded current observations through protocol version 2.
Conservative deterministic occlusion hides terrain and entities; the separate
explorer builds its own map and routes around observed obstacles. The matched
headless comparison retains the blind baseline and an isolated-cell seed,
with developer maps and coverage denominators kept outside player inputs.
Camera geometry, hidden-state noninterference, independent memory, shared
starting views and transactional/replay behavior have focused tests.
The comparison's set-up and numbers are in the
[exploration experiment record](records/experiments/EXPLORATION.md).

The full laboratory, hardware damage/power, radio, persistence and player UI
remain future work. This increment does not establish untrusted-code
isolation, dynamic-world exploration guarantees or gameplay balance.

*Since then: battery power arrived in 0.6, radio in 0.7, hardware damage
in 0.8 and persistence in 0.9a. The laboratory and a player UI are still
not built.*

## 0.6: Base, energy and resources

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
The run is described in full in the
[resource expedition experiment record](records/experiments/RESOURCE_EXPEDITION.md).

*Since then: communications arrived in 0.7, base protection in 0.8 and
durable progress in 0.9a.*

The four outstanding 0.5 architectural concerns were already recorded in
TODO: observation-safe identities, protocol migration, memory growth and
dynamic-occupancy exploration. They remain open. Resource work resolves
position versus obstruction and narrows hardware availability, action
adapters and mixed-action resolution without claiming their future portions.

## 0.7: Communications and disconnected autonomy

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
with two matter aboard and no delivery or restored contact. The original
0.7 review recorded 11 energy; independent reruns of the current protocol-5
example during [PR #12](https://github.com/vhata/axium/pull/12) verify 12
energy (24 initial, 13 spent, one charged). See the
[radio expedition record](records/experiments/RADIO_EXPEDITION.md) for
the current example result.

The 0.6 architectural concerns about resource fairness, external power,
identity privacy, protocol migration and controller memory remain queued.
Review of its fixed manufacturing composition adds a separate hardware-recipe
follow-up; aggregate radio receive load and fleet heartbeat scheduling are
also deferred. No combat, damage,
automatic routing, remote deployment, durable persistence, server, frontend,
multiplayer or untrusted-code isolation is established by this increment.

*Since then: combat and damage arrived in 0.8, durable persistence in
0.9a and a server in 0.9b.*

The architectural reviews of 0.5–0.7 inspected the main implementations
and verified successful hosted CI, but did not independently execute
the suites. The PR authors reported 366, 599 and 773 product tests
respectively, plus 15 workflow tests at each increment. The comparisons
remain synthetic demonstrations. The deferred findings from all three
reviews are recorded in TODO, including operational cost discovery,
stranded recovery, generated-world gathering and resource permissions.

## Design context before combat

[PR #7](https://github.com/vhata/axium/pull/7); D066 and D067. Documentation only.

Damage and removal touch the movement, resource, radio and controller
rules at once, so the design intent was written down before any of those
policies were chosen. Two principles were recorded. Combat is defined by
what units can do to each other and what follows, with no built-in goal
of destruction: disabling one capability can be enough for a player's
purpose. Computing hardware may one day decide whether a unit's software
can run, without artificial limits on programs. The change also listed
the questions 0.8 would have to settle (protection, damage, ordering,
message delivery, what happens to a destroyed entity, what others can
observe), filed four deferred findings from the resource review in TODO
and clarified the validation evidence for 0.5 to 0.7 above.

## 0.8: Damage, combat and recovery

[PR #8](https://github.com/vhata/axium/pull/8); D068 to D075. The plan written beforehand is the
[combat increment spec](specs/2026-12-06-combat-increment.md); the rules
as built are in [Ruleset internals](RULESETS.md#combat).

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

The [combat encounter](records/experiments/COMBAT_ENCOUNTER.md) compares three matched
32-tick trials on one fixed map with seed 11. Avoidance preserves hardware;
incapacitation disables the guard's weapon and locomotion (its `walking`
component) while collecting four material without destroying it. Destruction recovers two material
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

*Since then: durable recovery arrived in 0.9a.*

## 0.9a: Durable persistence and transactional recovery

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
What these runs do and do not establish is summarized in the
[persistence validation record](records/PERSISTENCE_VALIDATION.md).

*Since then: 0.9b and 0.9c are built, as the next two entries describe.
0.9d and 0.9e are not.*

<a id="09b--production-session-coordination"></a>

## 0.9b: Production session coordination

[PR #10](https://github.com/vhata/axium/pull/10); D081 to D085. The operator's guide is
[Install and run a world](SERVER.md), exact behaviour is in the
[Server reference](SERVER_REFERENCE.md), and the
[server validation record](records/SERVER_VALIDATION.md) summarizes the
evidence below.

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

The database grew by an average of about 16,096 bytes per tick over those
611 ticks. At the default five-second interval that would be about
278 MB per day or 8.34 GB per 30 days, assuming the same workload and
linear growth. This is an extrapolation from one small run, not a bound.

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

*Since then: player management (0.9c) is built, and an upgrade path for
worlds created by the 0.9c code arrived with "Durable upgrade
consolidation" below.*

## 0.9c: Player management and independent civilization software

[PR #11](https://github.com/vhata/axium/pull/11); D086 to D092; [player workflow](PLAYER.md),
[server lifecycle](SERVER.md) and
[durable management revisions](PERSISTENCE.md).

The player now uses a dependency-free HTTP SDK/JSON CLI from an independent
source directory. Token-authenticated management publishes immutable standalone
Python versions, exposes current home-base knowledge and supports physical
local installation, replacement and removal. Explicit memory reset or
compatible-schema retention commits through the same Store owner, without
advancing simulation time. Durable revision order and retained operation
receipts preserve replay, stale-owner protection and safe deployment retries.
A persistent player engineering backlog remains separate from Axium's Docket.

The copyable civilization example used `starter-v1`, `combat-v1`, protocol 5
and seed 11. It published `player-factory` version 1 with construction disabled,
replaced the initial home program, and let the existing gatherer deliver
material. Editing the independent source did not alter that published version.
Version 2 enabled one manufacture and replaced version 1 with explicit memory
retention. The player discovered entity 4 through local targets and installed
`player-patrol` version 1 with reset home instructions. An attempt to remove a
previously known distant worker returned only the unavailable-target error.
The workflow created and closed an investigation note, ending paused at tick 87.

A native real-process run used an external copied source directory and a
Python 3.12 environment containing only the client wheel. Public restart
verification checked the saved tick, catalog hashes, acknowledged deployment
records and closed note. Separate offline developer instrumentation compared
complete session and private-memory hashes across two server processes.
The player script never imported authority packages, read SQLite or consumed
those private diagnostics.

The final supplied Dockerfile built at source revision `bda3435` on local
Colima Linux/arm64 with Docker Engine 29.5.2, Compose 5.8.1, Buildx 0.39.1 and
Python 3.12.12. Its image identifier was:

```text
sha256:1e615bac2c02b35707b4a14c394f952888961c0fa6f958b51c7c75f78f43c91c
```

The isolated `axium-09c-check-63bde0ac72` project overrode only its image tag
and loopback port. It initialized a disposable volume explicitly, ran as
UID/GID 10001, retained a mode-0600 management credential and required that
credential for player access. A separate client-only installation ran the
complete copied workflow and JSON CLI commands against the container.
Container removal/recreation retained tick 87, all three active deployments,
complete session/private-memory hashes, catalog, backlog and exact artifact
bytes. At least 0.8 seconds of explicit downtime exceeded the configured
0.1-second interval without advancing world time. Continuous scheduling then
advanced to tick 90.

Removing the retained, inactive factory-v1 artifact made readiness fail and
Docker health become unhealthy while liveness stayed responsive. Restoring
its exact bytes recovered the same paused world, without a reset. Five
Compose stops completed in 0.329–0.362 seconds with application shutdown
completion logs and handled SIGTERM exit 143. Only the disposable project,
containers/network, named volume and unique image tag were removed; unrelated
Docker resources were preserved.

The final repository gate passed 1,245 product tests, 15 workflow tests,
strict typing of 125 files, Ruff formatting/lint and seven wheel/source
builds. Independent review covered persistence, the client/example, server
integration, information-boundary tests and the final operational evidence.

These are small trusted synthetic workflows, not game balance, untrusted-code
isolation, power-loss, host-reboot or broad runtime-reproducibility evidence.
Publication crash tests terminate real child processes before catalog commit
and after catalog commit, then retry the same immutable version. Directory
sync ordering is tested separately; no physical power-loss claim is made.
Boundary tests compare hidden/destroyed/unowned targets, received versus
pending/other-recipient messages, remote retirement knowledge, execution-time
eligibility and pause priority under management traffic.

Historical player investigation/replay remains 0.9d; isolated laboratory
execution remains 0.9e. Controller protocol evolution, shared navigation
utilities, richer dependency closures, single-step retry identities, service
restart policy, durable-world upgrades, fast recovery and representative
storage growth remain queued. Compatibility checks were not weakened.

*Since then: an upgrade path for worlds created by this increment's code
arrived with "Durable upgrade consolidation" below.*

## Explanatory diagrams and documentation plan

[PR #12](https://github.com/vhata/axium/pull/12). Documentation only.

Added Mermaid diagrams beside the architecture, persistence, server,
player, radio and combat pages, because the written contracts recorded
decisions without showing how the parts fit together. Described a
reading path for each kind of reader and proposed the static
documentation site that the next entry builds. Reran the fixed radio and
combat examples and corrected the radio example's energy figure, as the
0.7 entry above explains. Proposed working through the deferred queue
before the next large gameplay step.

## Documentation website

[PR #13](https://github.com/vhata/axium/pull/13); D093. Pinned Zensical tooling builds a searchable static site from
canonical Markdown, with player, operator and contributor navigation. A
first-controller tutorial covers server installation, independent client
setup, immutable publication, local replacement, manufacturing and restart.
Generated sources and output remain ignored. CI integration and GitHub Pages
publication are documented proposals requiring separate authorization.

*Since then: both were authorized and added by the next entry.*

The tutorial ran against a disposable native server with seed 11 and an
independent client-only environment. The factory waited with six matter at
tick 73; a source edit alone left its deployed version unchanged. Publishing
and retaining memory into version 2 produced a newborn at tick 75. A paused
restart preserved tick 76, home observations, catalog and deployment records.
This check did not repeat the separate container lifecycle experiment above.

Local Chromium inspection covered all ten Mermaid diagrams in both themes,
search-result navigation, code copying, keyboard access, SVG, tables and
320/390-pixel layouts. Diagram labels retain natural size with local scrolling.
The built site made no external runtime requests in these checks. Generated
links and canonical edit targets were checked, alongside the full repository
gate and focused projection, asset-integrity and actual-generator regressions.
These are local browser and synthetic workflow results, not public hosting,
all-browser coverage or a complete assistive-technology audit.

*Since then: the number of diagrams has changed as pages were rewritten,
so "all ten" is the count at the time of this change.*

## Documentation checks in CI and publication

[PR #14](https://github.com/vhata/axium/pull/14); D094.

Added a GitHub Actions workflow, `.github/workflows/documentation.yml`,
that runs the documentation checks on every pull request and on every
push to `main`. A successful `main` build is uploaded and then deployed
to GitHub Pages by a separate job, which is the only job with permission
to publish. The site's configured address is `https://axium.vhata.net/`.
The reason was that documentation checks had only run locally and
reviewed pages had no repeatable way to reach readers. The
[documentation hosting record](records/DOCS_HOSTING.md) describes the
workflow, the Pages settings, DNS, and how to retry or roll back.

## Documentation link previews

[PR #16](https://github.com/vhata/axium/pull/16).

Pages shared as links had no preview because the static site carried no
social metadata or preview image. The site generator now writes Open
Graph and Twitter card metadata and one preview image per page. The
fonts used for the images are pinned by upstream commit and hash, and
the build checks every page's metadata and image, so two builds from the
same sources produce the same images. Generated images stay in ignored
build output. This change merged a few minutes before the upgrade work
in the next entry.

## Durable upgrade consolidation

[PR #15](https://github.com/vhata/axium/pull/15); D095–D096.
The supported operator procedure is
[Upgrade from an older world](UPGRADING.md), and the
[persistence validation record](records/PERSISTENCE_VALIDATION.md)
summarizes the evidence below. In this entry "schema 2" is the database
layout written by the 0.9c code, the "source" is a world in that layout
and the "target" is the upgraded copy.
The results below apply to the target build tested for PR #15.
The runtime pin later changed, as [D096](DECISIONS.md) records.

### Reproducible source and scope

The standalone [fixture creator](../scripts/create_upgrade_fixture.py), run
with the preserved schema-2 installation's Python, creates a disposable
`starter-v1` world with seed 11, `combat-v1` and controller protocol 5:

```bash
# SOURCE_PYTHON imports the unchanged 6505202 implementation.
# TARGET_CHECKOUT contains the standalone bridge and creator.
"$SOURCE_PYTHON" -I "$TARGET_CHECKOUT/scripts/create_upgrade_fixture.py" \
  --output /existing/private/parent/new-upgrade-example
```

The creator copies independent standard-library player source into a separate
source directory, publishes `fixture-factory` versions 1/2 and `fixture-scout`
versions 1/2, and drives the normal deployment and controller interfaces.
The original starter gatherer/manufacturer version 3 artifacts remain retained.
Gathering finances legitimate manufacturing by home entity 1. At export:

| Evidence | Value |
| --- | --- |
| Logical tick / durable revision | 76 / 80 |
| Manufactured unit / next allocator identity | 4 / 5 |
| Active independent deployments | 3 |
| Published catalog versions / recorded player installations | 6 / 6, including 4 operation receipts |
| Manufactured scout memory | `visits=7`, prior tick and retained notes; replacement used explicit retain |
| Operational preferences | Interval 7 seconds, running preference; destination deliberately paused |
| Player backlog | One retained investigation with original logical timestamps and references |

This is one fixed functional scenario, not a balance or sustained-load sample.
Pending/received radio and noninitial MT19937/Gaussian continuation are covered
separately by the epoch tests; the starter fixture has no radio. All fixtures
are disposable, with an explicitly public synthetic management credential.

### Distinct implementation and process evidence

The original source process verified and exported its committed history without
launching controllers. A target process imported into a separate directory at
tick 76/revision 81, then a fresh target process recovered and validated it.
The ordinary target Store refused to open the source schema directly.

The same workflow ran on Colima Linux/arm64 with separate retained images,
non-root UID/GID 10001, isolated named volumes, a read-only handoff mount and
new destination `/data/world`. Both images used the preserved Python build
`3.12.12 (main, Feb 24 2026, 20:41:46) [GCC 12.2.0]`.

| Identity | Source | Target |
| --- | --- | --- |
| Image ID (SHA-256) | `36ac45ba0e208a0a0848f3ce28211399e9d936e3828ae4446297e07ce7e6c071` | `f741316e89a0e6186967c1ebbc65ab6138fb38329c64aee2d2f7587fec9f5e88` |
| Durable source-manifest digest | `62795298faa9f685623ac642ebb4a51aa812cfcb670df981085875cc7d8ad86e` | `58678e1fadee136f3fa69dc98a47a6474c433a95fe65544cffcce03b6529b1d4` |
| Server source fingerprint | `fadbcf801d966f2f341a07fb02c0179a810220d3f0e01f0ae26b55ea2022bd81` | `a6a47cfcdfe6bcd48d27f43c110f3d8733430fa775185af15a2d024146fd098a` |

Authenticated HTTP checks observed the paused starting tick, manufactured-unit
servicing eligibility, all catalog versions and installation records, and the
backlog. The old `scout-retain` operation returned revision 80/tick 76 before
and after autonomous continuation; different intent with that ID was rejected.
Resume at a disposable 0.2-second cadence reached tick 83 before pause, and a
fresh target container recovered that tick. An ephemeral database copy under
the original image independently advanced seven ticks while the original
source volume remained read-only. The complete sessions matched after
excluding only deliberately relocated command paths:

- Starting snapshot SHA-256: `06c99e6d5181d93cd5203f1fea43a6896688ce58640de6b59e66a2476547f59c`.
- Both tick-83 snapshot hashes: `c6d0c5e75bc75a3d7562f084157fd24e351974c9b49b3bd3a7bfa4f4c75bc114`.
- Both path-normalized complete-session hashes: `8ae09e965d49869a028bc39ce813f51b5b2fe821c179313db01dc038b081304c`.

This compares unchanged gameplay semantics in two implementations. It does not
claim that target code replayed the source journal. Original-rule verification,
migration evidence checks and target-segment replay were distinct operations.

### Failure, regression and review evidence

A refused unknown migration path left no destination and unchanged source
bytes; the original image still recovered the source at tick 76. Competing
server leases and direct SQLite writers rejected export. Source export process
death during copying left no handoff; death after publication left a complete
handoff. Neither changed source data. Import process-death checks cover
reservation, committed database, pre-activation and post-activation boundaries;
incomplete destinations are refused, while a completed destination recovers
paused. No test merges subsequent target progress back into the source.

The portable importer regression fixture stores the real source history as
compressed JSON, with explicitly rebuilt runtime identity/executable digests
for CI. This synthetic adaptation is distinct from the unmodified original
installation and container demonstrations. Tests cover rehashed inconsistent
lineage/ownership/receipts/pins, invalid inputs, exact memory and artifact
continuity, safe retries, immutable catalog retention, backlog/settings,
fresh-process recovery, deterministic continuation and player information
boundaries. The repository gate, documentation gate and independent focused
reviews passed. Review corrections preserve source-lineage binding, inherited
catalog rows, private diagnostic redaction and alias-safe destination checks.

The operator pages and diagrams were checked in the built canonical site.
This is local/disposable evidence, not a production deployment, a long-lived
storage benchmark, cross-protocol support or historical runtime orchestration.

## Documentation rewritten by reader

[PR #17](https://github.com/vhata/axium/pull/17), [PR #18](https://github.com/vhata/axium/pull/18), [PR #19](https://github.com/vhata/axium/pull/19), [PR #20](https://github.com/vhata/axium/pull/20) and
[PR #21](https://github.com/vhata/axium/pull/21).

The documentation had been written by and for the people who built each
increment. It used terms it never defined, gave commands without saying
where to run them or what they print, and mixed status notes and review
evidence into pages meant for learning. An audit of every page against
the code traced this to the documentation rules themselves, which asked
authors to put evidence and caveats into the pages readers learn from.

The rewrite gives each page one reader and was done in five parts:

- PR #17 set the new rules in [Writing documentation](DOCUMENTATION.md) and
  added [How Axium works](CONCEPTS.md) and
  [What exists today](STATUS.md) for newcomers.
- PR #18 rewrote the tutorial with real output and added
  [Write your own controller](WRITING_CONTROLLERS.md).
- PR #19 rewrote the operator pages: installing, running, backing up and
  upgrading a world.
- PR #20 rewrote the five world-rule pages from the side of a controller,
  and moved engine detail to [Ruleset internals](RULESETS.md) and
  experiment results to `docs/records/experiments/`.
- PR #21 covered the contributor pages, the direction pages and these
  records.

Evidence that used to sit in reader pages now lives in the pages under
`docs/records/`. The game's behaviour did not change.

## Review practice

Keep future milestone acceptance summaries short and link to the relevant
PR and decision records. Use Docket for independent reviews and outstanding
engineering work. Do not infer that green tests prove gameplay enjoyment,
security isolation or guarantees beyond the documented contract.
