# Durable sessions and transactional recovery

`axium_persistence` is trusted implementation code. It stores a complete
single authoritative session in SQLite and resumes its logical clock from
the last committed tick. Deployment and memory changes can commit at that
same tick without executing controllers or advancing world time. A separate
monotonic revision orders both kinds of commit. Server downtime does not
advance world time. The outer [server](SERVER.md) supplies live scheduling and operational controls.
Persistence exposes no player query interface.

## Dependency direction

Persistence depends on engine, rules, protocol and runtime. None of those
packages imports persistence. SQLite, durable codecs, artifact checks and
transaction orchestration stay outside the generic kernel. The small
`axium_persistence.session` module stages the same controller observations,
invocations and existing rules transition used by the examples. It is the
shared transition seam, not a second simulation implementation or a
production server. `examples.controller_grid` preserves its import surface
for the existing demonstrations.

The durable format supports the explicitly implemented built-in rules and
component/action payloads. Unknown components and rules implementations
are rejected; records cannot name importable Python classes or execute
arbitrary constructors. No pickle or dynamic plugin loader is used.

## Authoritative state and controller continuation

A complete operational checkpoint contains:

- Logical tick, simulation seed, original ruleset identity and Python RNG
  continuation, including the cached Gaussian value.
- Terrain, ordered entity identities, monotonic allocator, installed
  component payloads and integrity, structural wreckage, and pending and
  received radio messages.
- Active controller deployments, software labels and commands, independent
  canonical JSON memories, and previous authoritative events needed for
  the next filtered own-action observations.

The journal orders logical ticks and management commits by durable revision.
Each tick record contains accepted inputs and authoritative events. Inputs
contain typed accepted actions or sanitized preparation rejections, bound
to the verified starting tick and state. They do not embed a complete
starting world in every action. Replay binds those records to the
reconstructed world and uses the original rules transition. Continuation
verification also rechecks recorded controller proposals through
`registry.prepare` to detect inconsistent records; the simulation itself
consumes the recorded accepted batch. Neither operation executes controllers
or obtains new proposals.

Management records replace the active deployment roster and its private
memories while preserving the exact world snapshot, RNG continuation,
logical tick, pending/received messages and previous events. Recovery applies
these records between replayed ticks without a simulation transition. The
next tick invokes the resulting committed deployments.

Continuation records preserve replacement deployments and private memories,
plus invocation success/failure and runtime diagnostics. Authoritative
replay establishes world, events and RNG, not reproducibility of arbitrary
controller software. Recovery combines that verified history with recorded
continuation values. Controller diagnostics remain trusted host records;
crashes, timeouts and stderr cannot be inferred from accepted actions.

The durable representation has an explicit field layout, separate from
Python dataclass reflection:

| Value | Fields and validation |
| --- | --- |
| Session | `version`, `snapshot`, entity-sorted unique `deployments`, ordered `previous_events`. Deployments must name present non-wreckage entities. |
| Snapshot | `version`, `tick`, `world`, `seed`, `ruleset_version`, `rng`. Pending/received cohorts must agree with the logical tick. |
| World | `version`, sorted `entities`, monotonic `next_entity_id`, `terrain`, ordered `pending` and `received`. Ruleset validation checks composition and occupancy. |
| Entity/component | Entity `id` and key-sorted `components`; each has `key`, explicit `payload`, `integrity` and `maximum`. The closed payload table contains all current built-in components, including Label/Counter and wreckage. |
| Terrain | Null or `kind="square-grid-v1"`, `size` and row-major Boolean `traversable` cells. |
| Message | `sender`, `recipient`, `sent_tick`, `delivery_tick`, canonical bounded `payload_json`. |
| Deployment/software | Entity ID, software identity/version/argv and canonical `memory_json`; memories are independent protocol JSON values. |
| Event | Resulting tick, contiguous within-tick index, kind and ordered scalar fields. |
| Accepted batch | `version`, `start_tick`, `start_hash`, `ruleset_version`, ordered `entries`; accepted entries name actor/action/typed arguments, rejected entries preserve sanitized actor/action/reason. |

Codecs include illustrative Label/Counter state and actions. Autonomous
`Store.advance` supports the controller adapter's grid, resource, radio and
combat registries; illustrative actions have no player adapter and are not
made controller-callable by serialization.

## SQLite schema and checkpoint policy

Schema version 3 uses three authoritative SQLite `STRICT` tables.
`PRAGMA user_version` and `config.schema_version` are both 3; the durable
JSON format remains version 1. A store contains one implementation segment,
whose initial checkpoint can start at a valid committed tick. A fresh store
starts at revision zero. A supported migration starts at the source head
revision plus one, without advancing the tick; its origin explicitly binds
source provenance and inherited continuity.

| Table | Columns and role |
| --- | --- |
| `metadata` | Singleton `id=1`; canonical `config`, `origin_hash`, `head_tick`, `head_hash`, `head_revision`. Configuration names schema/format, rules/protocol, implementation, origin tick/revision, migration provenance or null, and checkpoint cadence. |
| `checkpoints` | Primary-key `revision`, logical `tick`, canonical `payload`, `hash`. Payload contains `version`, `revision`, complete `session` and `artifacts`; the origin additionally contains inherited `continuity`. |
| `journal` | Primary-key `revision`, logical `tick`, canonical `payload`, `hash`. One row per successful new tick or management operation; hashes link every revision to its predecessor or the configuration-bound origin root. |

Revisions are contiguous after the origin. A tick advances both revision
and logical tick by one; a management commit advances only revision.
Several management commits can therefore share one tick. A duplicate
successful operation returns its receipt without adding a revision.
`Store.revision` reports the last published durable revision.

A tick payload has exact fields `version`, `kind="tick"`, `revision`,
`tick`, `previous_hash`, `inputs`, `events`, `snapshot_hash`, `session_hash`,
`starting_deployments`, `deployments`, `invocations`, `artifacts` and
`checkpoint`. Starting and resulting deployments make explicit local roster
changes recoverable. Invocation entries record entity, success flag,
proposed actions, replacement deployment/memory and structured diagnostics.

A management payload has exact fields `version`, `kind="management"`,
`revision`, `tick`, `previous_hash`, `prior_session_hash`, `session_hash`,
`deployments`, `artifacts` and `operation`. The prior session hash binds the
replacement roster to the preceding committed session. `operation` contains
`id`, the canonical request value, `request_hash` and the canonical public
result value. Recovery verifies the request hash and rejects duplicate
committed operation IDs.

Artifact records bind labels and the complete argv to executable/script
hashes. Recovery accumulates historical bindings across both record kinds;
those bindings remain enforced after deployment removal or retirement.

The origin root is `digest({"version": 1, "config": config,
"checkpoint_hash": digest(initial_checkpoint)})`. `metadata.origin_hash`
retains this root, and the initial `head_hash` equals it; a later head names
the last journal hash. Checkpoint hashes cover only their own payloads.
Binding configuration into the root detects changes to immutable cadence
and compatibility metadata as well as checkpoint corruption.

Creation always stores an origin checkpoint at `config.origin_revision`.
The origin includes all historical artifact bindings and operation receipts
in `continuity`; fresh worlds have only their active pins and no receipts.
Later checkpoints contain the active pins for that revision. The default cadence
is every five logical ticks relative to the origin tick; callers may supply
a positive `checkpoint_interval` on creation and request an additional
checkpoint with `advance(checkpoint=True)`. Each checkpoint is part of its
tick transaction and uses that commit's revision as its key. Management
commits do not create checkpoints or alter the logical-tick cadence. The
tick journal record says whether it has a checkpoint; recovery checks the
cadence, exact expected revision set and each checkpoint's logical tick.

All checkpoints and journal rows are retained. There is no automatic
compaction, age-based deletion or truncation. Opening currently replays from
the current segment's origin and compares every retained checkpoint against
verified state, then checks the durable head's revision, tick and hash.
Operation receipts combine verified inherited continuity and new management
records. Older source history remains in the migration archive and is not
replayed under this implementation. Recovery uses a SQLite
read transaction for a consistent history. This conservative verification costs time proportional
to retained history; periodic checkpoints are complete recovery values, not
an implemented fast-start or permission to discard earlier records.
Missing, extra, out-of-order, corrupt or incompatible history fails explicitly.

`Store.create` exclusively creates the database with owner-only file
permissions and refuses to replace any existing file, including an empty one.
`Store.open` requires an existing database and never creates one for a typo.
A failed initial creation can leave an empty/incomplete file; it is not a
recoverable session and must be handled explicitly by the operator. No
automatic repair rewrites damaged history. Explicit migration creates a
separate destination; `.upgrade-incomplete` prevents ordinary Store opening
until complete civilization validation and activation succeed.

The server adds its own operational settings and player-management metadata
tables during explicit world initialization. These retain pause, interval,
interruption state, the software catalog and engineering backlog separately
from the authoritative journal. Deployment activation and memory changes
use `Store.manage`; the server serializes all connections and Store use on
one owner thread. See [Server](SERVER.md) for those outer contracts.

## Canonical encoding and compatibility

Durable JSON format version 1 uses UTF-8, sorted object keys, no whitespace,
`ensure_ascii=False`, finite numbers and preserved array order. Unicode is
not normalized. Booleans are distinct from integers. Text with duplicate
keys, invalid Unicode, nonfinite numbers, unknown fields, noncanonical
encoding or nesting deeper than 64 is rejected. Integer field bounds follow
the represented contract; simulation seeds are Python integers, not player
protocol numbers. Float spelling follows the pinned Python JSON encoder;
this is not a cross-language canonical JSON standard.

Every durable digest is the lowercase hexadecimal SHA-256 of
`b"axium-durable-json-v1\0" + canonical_json.encode("utf-8")`. The domain
prefix contains one zero byte after `v1`. Array order therefore matters,
while object insertion order does not. `hash_snapshot` covers the versioned
world/tick, seed, ruleset and complete RNG continuation. `hash_session` also
covers active deployments, private memories and previous events. Record
hashes cover their complete versioned payloads and history links, including
continuation and diagnostics. These are corruption/consistency checks, not
signatures protecting against a malicious database administrator.

RNG encoding explicitly names Python MT19937 state version 3: 624 unsigned
32-bit words, an index in 0..624, and a finite floating-point Gaussian cache
or null. Recovery validates this shape before reconstructing a `Random`
state. Replay remains scoped to the same Python and trusted implementation.
The current gameplay does not consume random draws on every tick; preserving
a noninitial RNG state matters even when an encounter leaves it unchanged.

Compatibility has separate dimensions:

| Identity | Meaning |
| --- | --- |
| SQLite schema version | Layout and metadata contract of this store. |
| Durable JSON format version | Exact representation of state, inputs and continuation. |
| Ruleset version | Gameplay registry identifier, such as `combat-v1`. |
| Protocol version | Controller wire schema, currently 5. |
| Implementation fingerprint | Python identity and SHA-256 of the implemented package source files, independent of checkout paths. |
| Software identity/version and pins | Deployment provenance labels plus verified executable/script bytes. |

Only the exact supported built-in registry implementation is accepted;
matching a ruleset label cannot substitute custom callbacks. The stored
implementation fingerprint must match before recovery or replay. It detects
source release differences, not host tampering or runtime monkeypatching.
The trusted installed code must remain unchanged during a process lifetime.

Unsupported schema, format, protocol, RNG or implementation versions fail
explicitly. Ordinary opening accepts only the exact current implementation;
schema-1 and schema-2 databases are rejected without being rewritten. The
explicit `schema2-to-epoch1` migration accepts one pinned source implementation
through its original-runtime exporter. It does not relax ordinary recovery
or authorize an arbitrary target to mutate old history. See the
[operator walkthrough](UPGRADING.md) for the supported combination and backup
requirements. No automatic migration, downgrade or best-effort recovery occurs.

## Upgrade compatibility policy

Compatibility is an explicit reviewed path, not a promise inferred from an
unchanged ruleset label. The first migration changes storage/server
implementation while requiring unchanged gameplay and controller contracts.

| Change | Ordinary recovery and upgrade implications |
| --- | --- |
| Documentation only | Does not change the package-source fingerprints. Existing compatible installations can recover normally; a different Git commit alone does not require migration. |
| Server or non-gameplay implementation code | Server player-policy and core implementation fingerprints remain strict. Even a harmless source edit may require a declared supported migration; operators cannot override the check. The initial path supports the pinned schema-2 source to this schema-3 target. |
| Durable storage schema or canonical encoding | Requires a versioned decoder/converter and validated boundary. This path changes schema 2 to 3 while retaining JSON format 1; it does not convert another encoding. |
| Rules or components | Gameplay/component payloads, transitions and observations need explicit state transformations and acceptance evidence. The initial path requires byte-identical engine/rules source and preserves the complete snapshot. It cannot reinterpret old actions. |
| Controller protocol | The initial path requires unchanged protocol 5 and protocol/runtime source. Cross-protocol negotiation and memory conversion remain unsupported. |
| Python interpreter/runtime | Full Python identity and executable bytes must match; different builds are rejected. Preserve the standard library and dependency environment operationally. These checks are not hermetic environment capture. |
| Artifact packaging | Exact standalone managed Python bytes, identity/version/schema and historical pins survive. Only interpreter/script path relocation is supported. Multi-file packages, dependency closures, extra argv and cross-language continuation need another explicit path. |

A future gameplay-changing migration must declare the exact state changes,
validate them and retain both original and resulting evidence. There is no
arbitrary migration-code loader. General protocol evolution, historical
runtime orchestration, fast recovery, compaction and storage-growth work
remain separate Docket concerns.

## Migration boundary and continuity

An **epoch** here is one implementation segment with an explicit origin, not a
historical runtime framework. The source implementation verifies its complete
committed session before export. The target validates the supported handoff
and archived records, then establishes a new origin containing that session
with explicitly relocated controller commands. Neither export nor import
invokes controllers or advances logical time.

The target origin binds the versioned migration name, original origin/head
hashes, source implementation identities, source tick/revision and state
hashes, plus the archive and handoff hashes. The original `origin_hash` in
this provenance is the civilization's stable origin identity. The target
has its own configuration-bound origin hash; it does not overwrite the source
root to pretend that the implementation stayed unchanged.

| State group | Boundary treatment |
| --- | --- |
| World and time | Preserve tick, seed, RNG state/cache, terrain, entity IDs/allocator, components, integrity/wreckage, resource balances and pending/received messages exactly; require the same complete snapshot hash. |
| Controller continuation | Preserve active entity/software labels, exact private memory JSON and previous events/outcomes. Relocate only managed interpreter/script paths; verify all old content hashes and target executable bytes. |
| Historical software | Retain original pins and add verified destination-path pins for every historical version, including removed/retired deployments. Preserve the entire immutable catalog and artifact files, including publication orphans. |
| Retries and knowledge | Inherit original operation IDs, normalized requests, hashes, results, revisions and ticks; reject duplicate/conflicting IDs across the boundary. Preserve initial installation knowledge and retired installation receipts. |
| Ownership and player metadata | Preserve home and original ownership provenance; seed destination ownership with the source's verified home-manufactured IDs. Preserve backlog entries and timestamps without introducing a global player roster. |
| Operations | Preserve interval and credential. Record original pause/interruption preferences in the handoff, but initialize destination paused with no active-operation marker. |
| Historical authority | Retain the complete source bundle under `history/schema2/`, including unmodified source SQLite, implementation-bound records, artifacts and credential. It remains privileged evidence. |

The origin checkpoint's `continuity` has `artifacts` and `operations` fields.
Inherited operations retain their original revision/tick wrappers and canonical
operation payloads. Recovery loads these before reading the new journal, so
old IDs cannot become reusable. Ordinary writes still enforce historical
pins, owner freshness and transactional publication.

```mermaid
flowchart LR
  O[Original implementation] -->|Verify original history| S[(Preserved source world)]
  S -->|Exclusive offline export| H[Versioned private handoff]
  H -->|Validate supported conversion| T[Target implementation]
  T --> N[(Paused destination origin)]
  H --> A[Retained original archive]
  A -->|Hashes and continuity evidence| N
  N -->|Explicit resume| J[New target journal]
```

The source replay and target conversion run in separate processes or
installations. The archive arrow means retained evidence, not old actions
executed by the target. Complete server validation and startup also check the
retained archive and its relationship to the migrated origin.

```mermaid
flowchart LR
  A["Source head: revision R, tick T"] --> B["Migration origin: revision R+1, tick T"]
  B --> C["Management: revision R+2, tick T"]
  C --> D["Next tick: revision R+3, tick T+1"]
```

These are illustrative revision positions. Migration consumes one durable
revision while preserving time; old receipt revisions stay unambiguous.
Checkpoint cadence in the new segment remains relative to its origin tick.
Target replay verifies only this segment. Repeating old gameplay replay
requires the retained original runtime and source, as distinguished in
[historical verification](UPGRADING.md#what-historical-verification-establishes).
The handoff's corruption checks are not signatures against a malicious host.

## Transaction boundary

Each tick or new management operation is one SQLite transaction. For a tick,
the owner stages the next world, RNG, accepted inputs, events, radio state,
surviving deployments, memories and previous outcomes. For management, it
stages a validated replacement roster and receipt while retaining the
existing snapshot and previous events. Both use the same journal-writing
boundary, insert any applicable checkpoint and advance the durable head.
Only a successful database commit permits publication of the replacement
session, revision and receipt to the caller.

The store uses SQLite rollback journaling (`journal_mode=DELETE`) with
`synchronous=FULL`. `BEGIN IMMEDIATE` acquires the writer lock before checking
the current head or invoking controllers, and holds it through staging and
commit. This deliberately serializes writers in the initial local design;
lock contention fails without publishing candidate state. A successful read
of an old head does not authorize an eventual duplicate write.

The writer checks the stored revision, logical tick and head hash against
its published values before staging. A same-tick management commit therefore
makes an earlier owner stale before that owner can execute controllers or
write another operation. Restart begins at the durable head, so committed
resource transfers, message deliveries, allocation and memory updates are
not performed again. Expected action rejections retain their normal
outcomes; an unexpected trusted-rule or observation error aborts the whole
candidate tick.

| Failure point | Durable and in-process result |
| --- | --- |
| Before staging finishes | Previous committed session remains authoritative. |
| Before database commit | No candidate revision is durable; reopening recovers the previous session and receipts. |
| After commit, before publication | Reopening recovers the committed revision and any receipt, even if the original process still held the old session. |
| Ambiguous commit result or failed publication | Stop using that owner and reopen before another controller invocation or management operation. |

The failure-injection callback exposes `before_commit` and `after_commit`
(the latter before publication). Tests use both raised exceptions and
fresh-process termination. These hooks are developer instrumentation,
not player operations.

Exactly-once publication covers values in the durable session. A retry
before commit can run controller software again. SQLite rollback cannot
undo subprocess filesystem writes, network requests or other host side
effects. The existing runtime executes trusted local software, not sandboxed
untrusted code. OS/storage durability assumptions still apply; this is not
a replicated service or a guarantee against disk loss.

### Transaction and publication

```mermaid
flowchart TD
  A[Acquire writer lock and check durable head] --> B[Verify controller artifact pins]
  B --> C[Stage candidate tick using shared transition]
  C --> D[Write journal and checkpoint if due]
  D --> E{Commit outcome}
  E -->|Success| F[Publish new in-memory session]
  E -->|Failure before commit| G[Retain previous committed session]
  E -->|Uncertain commit| H[Reopen and verify durable head before execution]
```

A retry can rerun uncommitted controller code; host side effects are not
rolled back. The persistence guarantee concerns committed simulation
state, not arbitrary external actions.

### Logical ticks versus durable revisions

```mermaid
flowchart LR
  A["Revision 100 / tick 100"] --> B["101 / tick 101: tick"]
  B --> C["102 / tick 101: install"]
  C --> D["103 / tick 101: replace"]
  D --> E["104 / tick 102: tick"]
```

Illustrative numbers, not an actual experiment trace. Management revisions
preserve logical time, world/RNG, messages and previous outcomes; ordinary
ticks advance time. An operation receipt identifies its committed revision.

## Deployment commits and retry receipts

`Store.manage(operation_id, request_json, deployments, result_json)` is a
trusted internal operation. The server supplies an authorized replacement
roster, chooses memory preservation/reset policy and supplies canonical
request/result JSON. The Store validates active entities, deployment memory
and software pins; it does not decide player ownership or installation reach.
Management works while simulation is paused and never invokes controllers.
The developer seam `advance(deployments=...)` remains available when a roster
change deliberately accompanies one logical tick.

An operation ID has 1–128 ASCII characters from `[A-Za-z0-9_.:-]`. Its
request hash uses the existing canonical JSON digest, preserving distinctions
such as Boolean `true` versus integer `1`. The server must include the full
requested intent in that request value and make the result safe for its
client. Persistence does not automatically add software commands, host paths
or private state to receipts.

A successful commit creates an immutable `OperationReceipt` with
`operation_id`, `request_hash`, `revision`, `committed_tick` and canonical
`result_json`. `Store.operation(operation_id, request_json)` returns that
receipt or `None`; `Store.operations` returns all retained receipts in
revision order. These methods check owner freshness. Reusing an ID with a
different request raises `OperationConflict` without changing the session.

Call `Store.operation` before checking a retry's current target eligibility.
`Store.manage` also performs this lookup inside its write transaction before
examining the supplied replacement roster, artifacts or result. A matching
successful retry returns the original receipt even after later ticks,
movement, deployment removal or retirement; it cannot reset a memory twice.
Rejected or rolled-back operations have no receipt. Receipts have no expiry
or pruning policy and remain in retained authoritative history.

After an uncertain commit, close and reopen the Store before lookup. A
recovered receipt proves that operation committed; its absence permits a
fresh authorization check and attempt. Recovery does not invoke controllers.
Tests exercise rollback, lost commit acknowledgements and actual child-process
termination on both sides of management commit.

## Trusted provenance queries

`Store.committed_events()` reuses verified origin-to-head recovery inside a
consistent read transaction and returns the retained journal's `TickEvent`
values. It does not expose events before the store's origin or synthesize
events for management commits. The server can use these trusted events to
extend the ownership seed with manufacturing provenance from this segment on
startup, then consume newly committed `Turn.result.events` during live
operation. A migrated server preserves earlier manufactured ownership in its
validated player configuration; it does not need old events replayed by new
rules to rediscover those units.

This method repeats full recovery work and is intentionally an internal
startup tool. Its cost grows with retained history. Its authoritative events
must never be forwarded as player observations or player-facing history;
those require the separate information-preserving projections in 0.9d.

## Software identity and restart

Software identity and version are provenance labels. Durable deployments
also pin the executable and script bytes; equal labels alone never permit
continuation with changed files. The initial supported command is an
absolute Python executable resolving to the current interpreter, with
`-I -S`, an absolute standalone `.py` script and optional fixed arguments.
The complete argv participates in software identity.
The general in-memory runtime continues to support its existing argv
contract; the durable entry point deliberately accepts a narrower artifact
shape that it can verify.

Missing or changed software prevents controller continuation explicitly,
before any invocation. It does not prevent recovery or accepted-input
replay, which do not need controller files. There is no automatic fallback
to a different executable or version. A new deployment commit verifies the
replacement roster before committing it. Reusing a known
identity/version/argv with changed bytes is rejected even if its former
deployment was removed or retired. The historical binding includes the full
argv; the Store does not globally reserve a label pair across every possible
command. A supported migration preserves those original bindings and adds
verified relocated bindings, including for versions no longer active.

The server's retained software catalog adds the management-facing rule:
one identity/version pair names one script content hash and memory schema.
It rejects a different publication under that pair even when the software
is no longer active. Catalog binding and Store artifact pins serve distinct
checks; neither substitutes new bytes solely because labels match. Artifact
availability failures remain operational diagnostics rather than in-game
remote availability notifications.

Artifact pins do not package a hermetic Python environment. The supported
continuation assumes an unchanged trusted host runtime and standard
library, and no concurrent mutation of executable artifacts. Local script
labels and content hashes do not prove that arbitrary imported resources,
external services or subprocess side effects are deterministic. The server
manages immutable standalone scripts; dependency closures, arbitrary resource
packaging and hermetic runtimes remain deferred.

Structural destruction retires deployments in the same committed tick.
Recovery does not resurrect them from older checkpoint memories. Historical
continuation data remains available only to trusted implementation code;
its retention does not make private memory recoverable through scanning,
salvage or other gameplay.

## Executable restart demonstration

After [setup](DEVELOPMENT.md):

```bash
uv run --no-sync python -m examples.persistence_grid
```

The developer demonstration uses `guarded-deposit-v1`, `combat-v1`, protocol
5, seed 11, the destruction policy, and 32 ticks. Software is `combat-base`,
`combat-expedition` and `combat-guard`, each version 1 with memory schema 1.
Independent controller instances retain their own memories. Temporary
SQLite stores belong to the demonstration and are removed when it finishes.

1. An uninterrupted execution establishes the controlled expected Session.
2. A fresh child creates a durable session and commits through tick 2,
   including a checkpoint with pending radio and damaged hardware.
3. A new child attempts tick 3 and exits before commit. Reopening must still
   find tick 2 with no candidate memory or gameplay effects.
4. Another child exits after tick 3 commits but before publication. The
   original child still reports tick 2; a new process recovers tick 3,
   including guard wreckage, retirement and further expedition damage.
5. Continuation reaches tick 32 and compares the complete authoritative
   Session, private memories, previous events and hashes with uninterrupted
   execution. Accepted-input replay is checked with subprocess launch
   forbidden.

Child process IDs and published ticks make the process boundaries explicit.
The tests also preserve manufacturing allocation, expenditure and the prior
outcome that prevents a second manufacture after an unpublished commit.
These fixed local trials establish recovery behavior, not game balance,
general controller determinism or power-loss behavior of every filesystem.

## Trust and information boundaries

The database, checkpoints, journal, hashes and developer diagnostics are
privileged implementation data. They can contain hidden entities, remote
inventories, undelivered messages and private controller memory. They are
never supplied to player controllers or exposed as convenience player
queries. Existing observation adapters remain the only gameplay projection.

Operational checkpoints are not the Obelisk archive. Player-facing history
and replay need separate knowledge-preserving projections in increment
0.9d; laboratory isolation and matched-seed benchmarking belong to 0.9e.
The storage module creates neither an archive gameplay mechanic nor access
to another entity's observations or software.
