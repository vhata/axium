# Durable sessions and transactional recovery

`axium_persistence` is trusted implementation code. It stores a complete
single authoritative session in SQLite and resumes its logical clock from
the last committed tick. Server downtime does not advance world time.
The outer [server](SERVER.md) supplies live scheduling and operational controls.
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

The ordered journal records accepted inputs and authoritative events once
per committed tick. Inputs contain typed accepted actions or sanitized
preparation rejections, bound to the verified starting tick and state.
They do not embed a complete starting world in every action. Replay binds
those records to the reconstructed world and uses the original rules
transition. Continuation verification also rechecks recorded controller
proposals through `registry.prepare` to detect inconsistent records; the
simulation itself consumes the recorded accepted batch. Neither operation
executes controllers or obtains new proposals.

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

Schema version 1 uses three SQLite `STRICT` tables. `PRAGMA user_version`
is also 1. A store contains one session, whose initial checkpoint can start
at any valid committed tick; history before that origin is not claimed.

| Table | Columns and role |
| --- | --- |
| `metadata` | Singleton `id=1`; canonical `config`, `origin_hash`, `head_tick`, `head_hash`. Configuration names schema/format, rules/protocol, implementation, origin tick and checkpoint cadence. |
| `checkpoints` | Primary-key `tick`, canonical `payload`, `hash`. Payload contains format version, complete Session and active artifact pins. |
| `journal` | Primary-key `tick`, canonical `payload`, `hash`. One row per successful tick after the origin; hashes link to the previous journal row or the configuration-bound origin root. |

A journal payload has exact fields `version`, `tick`, `previous_hash`,
`inputs`, `events`, `snapshot_hash`, `session_hash`, `starting_deployments`,
`deployments`, `invocations`, `artifacts` and `checkpoint`. Starting and
resulting deployments make explicit local roster changes recoverable.
Invocation entries record entity, success flag, proposed actions,
replacement deployment/memory and structured diagnostics. Artifact records
bind labels and the complete argv to executable/script hashes. Historical
bindings remain enforced even after retirement or explicit removal.

The origin root is `digest({"version": 1, "config": config,
"checkpoint_hash": digest(initial_checkpoint)})`. `metadata.origin_hash`
retains this root, and the initial `head_hash` equals it; a later head names
the last journal hash. Checkpoint hashes cover only their own payloads.
Binding configuration into the root detects changes to immutable cadence
and compatibility metadata as well as checkpoint corruption.

Creation always stores an origin checkpoint. The default cadence is every
five committed ticks relative to that origin; callers may supply a positive
`checkpoint_interval` on creation and request an additional checkpoint with
`advance(checkpoint=True)`. Each checkpoint is part of its tick transaction.
The journal records whether that tick has a checkpoint. Recovery checks both
the cadence and the exact expected checkpoint set.

All checkpoints and journal rows are retained. There is no automatic
compaction, age-based deletion or truncation. Opening currently replays from
the origin and compares every retained checkpoint against verified state,
then checks the durable head. It uses a SQLite read transaction for a
consistent history. This conservative verification costs time proportional
to retained history; periodic checkpoints are complete recovery values, not
an implemented fast-start or permission to discard earlier records.
Missing, extra, out-of-order, corrupt or incompatible history fails explicitly.

`Store.create` exclusively creates the database with owner-only file
permissions and refuses to replace any existing file, including an empty one.
`Store.open` requires an existing database and never creates one for a typo.
A failed initial creation can leave an empty/incomplete file; it is not a
recoverable session and must be handled explicitly by the operator. No
migration or automatic repair rewrites damaged history.

The server adds its own versioned operational settings table during explicit
world initialization. That table persists pause, interval and an in-progress
marker; it does not change the authoritative three-table schema or journal.
The server serializes those settings and Store use on one owner thread.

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
explicitly. No automatic migration, downgrade, guessed conversion or partial
best-effort recovery occurs. Retain the original store and original runtime
for supported recovery; future migration tooling must preserve an auditable
source history and establish its own verification. Full historical migrations
and cross-implementation compatibility remain deferred.

## Transaction boundary

One logical tick is one SQLite transaction. The owner stages the next world,
RNG, accepted inputs, events, radio state, surviving deployments, memories
and previous outcomes before publishing any replacement session. The
transaction inserts the necessary journal and continuation records and any
scheduled checkpoint, then advances the durable head. Only a successful
database commit permits publication to the caller.

The store uses SQLite rollback journaling (`journal_mode=DELETE`) with
`synchronous=FULL`. `BEGIN IMMEDIATE` acquires the writer lock before checking
the current head or invoking controllers, and holds it through staging and
commit. This deliberately serializes writers in the initial local design;
lock contention fails without publishing candidate state. A successful read
of an old head does not authorize an eventual duplicate write.

A stale owner cannot commit a second copy of the same tick. Restart begins
at the stored head, so committed resource transfers, message deliveries,
allocation and memory updates are not performed again. Expected action
rejections still produce their normal outcomes; an unexpected trusted-rule
or observation error aborts the whole candidate tick.

| Failure point | Durable and in-process result |
| --- | --- |
| Before staging finishes | Previous committed session remains authoritative. |
| Before database commit | No candidate tick is durable; reopening recovers the previous tick. |
| After commit, before publication | Reopening recovers the new tick, even if the original process still held the old session. |
| Ambiguous commit result or failed publication | Stop using that owner and reopen before invoking controllers again. |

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
to a different executable or version. A trusted caller can explicitly replace
the active roster with `advance(deployments=...)`; the replacement, artifact
pins and resulting memories commit in that same tick, or none publish.
Reusing a known identity/version/argv with changed bytes is rejected even
if its former deployment was removed or retired. This is a local operation,
not a remote installation or player management API. This is an operator-visible failure,
not an in-game remote availability notification.

Artifact pins do not package a hermetic Python environment. The supported
continuation assumes an unchanged trusted host runtime and standard
library, and no concurrent mutation of executable artifacts. Local script
labels and content hashes do not prove that arbitrary imported resources,
external services or subprocess side effects are deterministic. Broader
artifact packaging and managed deployment remain deferred.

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
