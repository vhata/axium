# Persistence internals

This page describes how the `axium_persistence` package stores a
[world](CONCEPTS.md#the-world-and-its-clock) in SQLite and brings it
back after a restart or a crash. Read it before you
change the stored format, the recovery checks, the transaction around a
tick, or the code that upgrades a world. It also explains why almost any
source change makes existing worlds refuse to open.

It is written for contributors. If you run a server, read
[Install and run a world](SERVER.md) and
[Upgrade from an older world](UPGRADING.md) instead.

`axium_persistence` is trusted code. It stores one complete world and
resumes its clock from the last committed tick, so time does not pass in
the world while the server is down. It has no player interface. The
[server](SERVER.md) adds scheduling, pausing and the HTTP API on top.

## Terms used on this page

World, tick, entity, controller, memory, data directory and management
token mean what they mean on [How Axium works](CONCEPTS.md#terms). A
rules registry is the fixed set of component and action definitions for
one ruleset; see [Trusted rules](RULES.md#registry). The terms below are
specific to storage.

| Term | Meaning here |
| --- | --- |
| Session | Everything needed to run the next tick: the world snapshot, the active controller deployments with their memories, and the previous tick's events. `Session` in `axium_persistence.session`. |
| Deployment | One controller attached to one entity, with its software label, command line and memory. The set of active deployments is the roster. |
| Accepted inputs | The actions the rules accepted for one tick, together with the ones they rejected during preparation. This is the `PreparedTick` described on [Trusted rules](RULES.md#how-a-tick-is-resolved). |
| Fingerprint | A hash over the source files of the code, recorded in a store so that it opens only under the same code. |
| Revision | A counter that orders every commit. A tick adds one revision and one tick. A management commit, such as a deployment change, adds one revision and no tick. |
| Journal | The table with one row per revision, holding what was accepted and what happened. |
| Checkpoint | A complete stored session at one revision. |
| Origin | The first checkpoint in a store. Recovery starts from it and replays the journal on top. A new world's origin is revision 0. |
| Segment | The history in one store: an origin and the journal after it, all written by one version of the code. A store holds exactly one segment. The upgrade code calls a segment an epoch, as in the migration name `schema2-to-epoch1`. |
| Continuity | A field of the origin checkpoint that carries records inherited from before the origin: artifact pins and operation receipts. |
| Artifact pin | A record that ties a deployment's software label and command line to the SHA-256 of its interpreter and script. |
| Operation receipt | The stored result of one management operation, kept so that a retry returns the same answer. |
| Head | The last committed revision, with its tick and hash. |
| Handoff | The directory the upgrade export writes: a copy of an old world plus a manifest. |

## Dependency direction

Persistence depends on engine, rules, protocol and runtime. None of those
packages imports persistence. SQLite, the stored encodings, artifact
checks and transactions stay outside the generic kernel. The small
`axium_persistence.session` module stages controller observations,
invocations and the rules transition for one tick. The examples and the
store both call it, so there is one implementation of a tick.

The stored format covers the built-in rules and their component and
action payloads, and nothing else. `PAYLOADS` and `ARGUMENTS` in
`codec.py` are closed tables. An unknown component, action or rules
registry is rejected. Records cannot name Python classes to import, and
there is no pickle and no plugin loader.

Two consequences for anyone adding a mechanic:

- A new component or action needs an entry in those codec tables, or a
  world that contains it cannot be saved.
- Any edit to a `.py` file in engine, rules, protocol, runtime,
  persistence or server changes a fingerprint that existing worlds check.
  Those worlds then refuse to open. See
  [Canonical encoding and compatibility](#canonical-encoding-and-compatibility).

## Authoritative state and controller continuation

A complete checkpoint contains:

- The tick, simulation seed, ruleset identity and Python random number
  generator state, including the cached Gaussian value.
- Terrain, entities in order, the ID allocator, installed component
  payloads and integrity, wreckage, and pending and received radio
  messages.
- Active controller deployments, software labels and commands, each
  controller's canonical JSON memory, and the previous events needed to
  build the next observations.

The journal orders ticks and management commits by revision. Each tick
record contains the accepted inputs and the resulting events. Inputs are
typed accepted actions or sanitized preparation rejections, bound to the
starting tick and state hash. They do not embed a full world. Replay
binds those records to the reconstructed world and runs the original
rules transition. Recovery also rechecks the recorded controller
proposals through `registry.prepare` to catch inconsistent records; the
simulation itself consumes the recorded accepted batch. Neither step runs
a controller or asks for new proposals.

A management record replaces the deployment roster and memories and
leaves the world snapshot, random number state, tick, messages and
previous events alone. Recovery applies these records between replayed
ticks without a simulation step. The next tick invokes the deployments
that result.

Tick records also keep each invocation's success or failure, its
diagnostics, and the replacement deployment and memory. The simulation
seed initializes the engine's random number generator. With the same
starting snapshot, rules and recorded inputs, replay reproduces the
world, events and random number state without running controllers.

Running the controllers again is a different experiment. External
inputs can change and a process can miss its deadline. Recovery takes
memories and diagnostics from the record because accepted actions alone
cannot tell us about crashes, timeouts or stderr.

The stored representation has an explicit field layout and does not rely
on Python dataclass reflection:

| Value | Fields and validation |
| --- | --- |
| Session | `version`, `snapshot`, entity-sorted unique `deployments`, ordered `previous_events`. Deployments must name present non-wreckage entities. |
| Snapshot | `version`, `tick`, `world`, `seed`, `ruleset_version`, `rng`. Pending and received message cohorts must agree with the tick. |
| World | `version`, sorted `entities`, monotonic `next_entity_id`, `terrain`, ordered `pending` and `received`. Ruleset validation checks composition and occupancy. |
| Entity and component | Entity `id` and key-sorted `components`; each has `key`, explicit `payload`, `integrity` and `maximum`. The closed payload table contains every built-in component, including Label, Counter and wreckage. |
| Terrain | Null, or `kind="square-grid-v1"`, `size` and row-major Boolean `traversable` cells. |
| Message | `sender`, `recipient`, `sent_tick`, `delivery_tick`, canonical bounded `payload_json`. |
| Deployment and software | Entity ID, software identity, version and argv, and canonical `memory_json`. Memories are independent protocol JSON values. |
| Event | Resulting tick, contiguous within-tick index, kind and ordered scalar fields. |
| Accepted batch | `version`, `start_tick`, `start_hash`, `ruleset_version`, ordered `entries`. Accepted entries name actor, action and typed arguments; rejected entries keep sanitized actor, action and reason. |

The codecs include the illustrative Label and Counter state and actions.
`Store.advance` supports the controller adapter's grid, resource, radio
and combat registries. Illustrative actions have no player adapter, and
being storable does not make them callable by controllers.

## SQLite schema and checkpoint policy

Schema version 3 uses three SQLite `STRICT` tables. `PRAGMA user_version`
and `config.schema_version` are both 3. The JSON format inside the tables
is version 1. A new store starts at revision 0. A store created by the
upgrade starts at the old world's head revision plus one, on the same
tick, and its origin records where it came from.

| Table | Columns and role |
| --- | --- |
| `metadata` | One row, `id=1`: canonical `config`, `origin_hash`, `head_tick`, `head_hash`, `head_revision`. `config` names the schema and format versions, ruleset and protocol versions, implementation fingerprint, origin tick and revision, migration provenance or null, and checkpoint interval. |
| `checkpoints` | Primary key `revision`, then `tick`, canonical `payload`, `hash`. The payload contains `version`, `revision`, the complete `session` and `artifacts`. The origin also contains `continuity`. |
| `journal` | Primary key `revision`, then `tick`, canonical `payload`, `hash`. One row per tick or management operation. Each hash links to the previous revision, or to the origin root for the first row. |

Revisions are contiguous after the origin. Several management commits
can share one tick. A repeated successful operation returns its receipt
without adding a revision. `Store.revision` reports the last published
revision.

A tick payload has exactly the fields `version`, `kind="tick"`,
`revision`, `tick`, `previous_hash`, `inputs`, `events`, `snapshot_hash`,
`session_hash`, `starting_deployments`, `deployments`, `invocations`,
`artifacts` and `checkpoint`. Storing both the starting and resulting
deployments makes roster changes within a tick recoverable. Each
invocation entry records the entity, a success flag, proposed actions,
the replacement deployment and memory, and structured diagnostics.

The journal puts `actions` under `invocations[index]`, two levels deeper
than in a controller response. Before passing proposals to the rules,
`Store.advance` checks that they fit the durable nesting limit. A response
that fits the protocol but exceeds that limit becomes a failed invocation
with the diagnostic `proposal_limit`, no actions and the original memory.
The rest of the tick proceeds. Replacement memory is stored as JSON text,
so it does not need the extra nesting allowance.

A management payload has exactly the fields `version`,
`kind="management"`, `revision`, `tick`, `previous_hash`,
`prior_session_hash`, `session_hash`, `deployments`, `artifacts` and
`operation`. The prior session hash ties the new roster to the session it
replaced. `operation` contains `id`, the canonical request value,
`request_hash` and the canonical public result. Recovery verifies the
request hash and rejects an operation ID that was committed twice.

Artifact records bind labels and the complete argv to interpreter and
script hashes. Recovery accumulates these pins across both record kinds,
and they stay enforced after a deployment is removed or retired.

The origin root is `digest({"version": 1, "config": config,
"checkpoint_hash": digest(initial_checkpoint)})`. `metadata.origin_hash`
keeps this root, and the first `head_hash` equals it. A later head names
the last journal hash. Checkpoint hashes cover only their own payloads.
Because `config` is part of the root, a change to the checkpoint interval
or the compatibility metadata is detected as well as a damaged
checkpoint.

Creation always stores an origin checkpoint at `config.origin_revision`.
Its `continuity` holds every inherited artifact pin and operation
receipt. A new world has only its active pins there and no receipts.
Later checkpoints contain the pins active at their revision.

By default a checkpoint is written every five ticks, counted from the
origin tick. A caller can pass a positive `checkpoint_interval` at
creation and can ask for an extra checkpoint with
`advance(checkpoint=True)`. A checkpoint is part of its tick's
transaction and uses that revision as its key. Management commits never
write a checkpoint and do not shift the schedule. The tick's journal
record says whether it has a checkpoint. Recovery checks the schedule,
the exact set of checkpoint revisions and each checkpoint's tick.

All checkpoints and journal rows are kept. Nothing is compacted, expired
or truncated. Opening a store replays from the origin, compares every
checkpoint with the replayed state, and then checks the head's revision,
tick and hash. Receipts come from the origin's continuity plus the
management records since. Recovery runs inside one SQLite read
transaction so that it sees a consistent history. Its cost grows with
the length of the history. Checkpoints are complete states, but the code
does not yet start from a late one, and they are not permission to
discard earlier rows. Missing, extra, out-of-order, damaged or
incompatible history fails with an explicit error.

`Store.create` creates the database with owner-only permissions and
refuses to replace an existing file, even an empty one. `Store.open`
requires an existing database and never creates one. A failed creation
can leave an empty or partial file. That file is not a world, and the
operator has to deal with it by hand. Nothing repairs damaged history
automatically. The upgrade writes to a separate directory, and a file
named `.upgrade-incomplete` there stops `Store.open` until the upgrade
has validated the whole new world.

The server adds tables of its own when it initializes a world. They hold
the pause state, tick interval, interruption marker, player
configuration, published controller catalog and player backlog, apart from the journal.
Deployment and memory changes go through `Store.manage`. The server runs
every connection and every `Store` call on one owner thread. See
[Install and run a world](SERVER.md) for the server's side.

## Canonical encoding and compatibility

JSON format version 1 uses UTF-8, sorted object keys, no whitespace,
`ensure_ascii=False`, finite numbers and preserved array order. Unicode
is not normalized. Booleans are distinct from integers. Text with
duplicate keys, invalid Unicode, non-finite numbers, unknown fields,
non-canonical encoding or a value nested more than 64 levels below the
root is rejected. The root is depth 0, and arrays and objects count the
same way: any value may sit at depth 64, and a container there must be
empty. Integer
bounds follow the field they represent; simulation seeds are Python
integers, not protocol numbers. Float spelling follows Python's JSON
encoder, so this is not a cross-language canonical JSON.

Every digest is the lowercase hexadecimal SHA-256 of
`b"axium-durable-json-v1\0" + canonical_json.encode("utf-8")`. The prefix
ends with one zero byte. Array order matters and object insertion order
does not. `hash_snapshot` covers the world, tick, seed, ruleset and
random number state. `hash_session` also covers deployments, memories
and previous events. Record hashes cover their whole payload, including
the link to the previous record. These hashes detect corruption and
inconsistency. They are not signatures, and they do not protect against
someone who can rewrite the database and its hashes together.

The random number state is encoded as Python MT19937 state version 3:
624 unsigned 32-bit words, an index from 0 to 624, and a finite Gaussian
cache or null. Recovery validates this shape before rebuilding a
`Random`. The current rules do not draw a random number on every tick,
but a state that has advanced is still stored and restored exactly.

A store records several separate identities:

| Identity | Meaning |
| --- | --- |
| SQLite schema version | Table layout and metadata contract. Currently 3. |
| JSON format version | Exact representation of state, inputs and continuation. Currently 1. |
| Ruleset version | The rules registry identifier, such as `combat-v1`. |
| Protocol version | The controller request format, currently 5. |
| Implementation fingerprint | `sys.version`, the Python implementation name, and the SHA-256 of every `.py` file in `axium_engine`, `axium_protocol`, `axium_rules`, `axium_runtime` and `axium_persistence`. Built by `implementation_identity` in `identity.py`. It does not depend on where the checkout is. |
| Server fingerprint | One hash over the SHA-256 of every `.py` file in `axium_server`. Built by `_implementation` in the server's `player_store.py` and stored with the player metadata. |
| Software pins | Each deployment's label and argv, tied to its interpreter and script bytes. |

Serving and validating a world require exact matches for both
fingerprints. A core mismatch reports `implementation identity changed`
and names the changed packages or Python. Changing any server source
file gives `incompatible player initialization (axium_server changed)`.
There is no override. Documentation and other files outside the Python
sources do not affect either fingerprint.

`inspect` checks the core identity alone. Its `implementation_fingerprint`
and the one in `validate` show the first 12 hexadecimal digits of the
SHA-256 digest of the canonical core identity. Both report epoch 0 for
an original world and epoch 1 after the supported schema 2 migration.

Only the exact built-in registry is accepted. A matching ruleset label
cannot stand in for custom callbacks. The fingerprints detect a different
release of the source. They do not detect tampering on the host or
monkeypatching at run time, and the installed code must not change while
a process is running.

Unsupported schema, format, protocol, random number or implementation
versions fail with an explicit error. Opening accepts only the current
implementation. Schema 1 and schema 2 databases are rejected and left
untouched. The one supported upgrade, `schema2-to-epoch1`, takes a world
written by one specific older build and is described below. It does not
loosen ordinary opening. Nothing migrates, downgrades or attempts a
best-effort recovery automatically.

## Upgrade compatibility policy

A world moves between versions of the code only along a path that was
written and reviewed for that pair of versions. An unchanged ruleset
label promises nothing. The one path that exists changes the storage
schema, server code and controller process cleanup. It requires the game
rules and controller protocol to be unchanged.

| Kind of change | What it means for existing worlds |
| --- | --- |
| Documentation only | No fingerprint changes. Worlds open as before. A different Git commit alone does not call for an upgrade. |
| Server or other non-gameplay code | A fingerprint changes, so worlds refuse to open, however small the edit. Each such change needs a declared upgrade path. The existing path goes from the pinned schema 2 build to schema 3. |
| Storage schema or canonical encoding | Needs a versioned decoder or converter and a validated boundary. The existing path changes schema 2 to 3 and keeps JSON format 1. |
| Rules or components | Payloads, transitions and observations would need explicit state transformations. The existing path requires byte-identical engine and rules source and keeps the whole snapshot. It cannot reinterpret old actions. |
| Controller protocol | The existing path requires protocol 5 and identical protocol source. Nothing converts memory or negotiates between protocols. |
| Controller runtime | The importer pins the SHA-256 of the target `axium_runtime/runtime.py` in `upgrade.py`. All other runtime files must match the source build. |
| Python interpreter | `sys.version` and the interpreter's bytes must match. Different builds are rejected. The check does not capture the standard library or other installed packages. |
| Controller packaging | Single managed Python scripts keep their exact bytes, labels, memory schema and pins. Only the interpreter and script paths are relocated. Multi-file packages, extra arguments and other languages would need another path. |

A future upgrade that changes gameplay must declare the exact state
changes, validate them and keep both the original and the resulting
records. There is no loader for arbitrary migration code.

## Migration boundary and continuity

The upgrade from a schema 2 world produces a new store with a new
origin. This section describes what that origin contains and what each
check proves. The operator's procedure is
[Upgrade from an older world](UPGRADING.md).

The old build verifies its own complete history before it exports
(`scripts/export_world.py`). The new code validates the handoff and the
archived records (`upgrade.py` and `upgrade_archive.py` in the server),
then creates an origin that contains the old session with controller
commands relocated to the new paths. Neither side runs a controller or
advances the tick.

The new origin's configuration records the migration name, the old
origin and head hashes, the old implementation and server fingerprints,
the old tick, revision and state hashes, and the hashes of the archive
and the handoff. The old `origin_hash` kept there is the old store's origin
root: the digest of its configuration and its first checkpoint, as
defined under
[SQLite schema and checkpoint policy](#sqlite-schema-and-checkpoint-policy).
It never changed during the old world's life, so it is the one value
that names the civilization before the upgrade, and validation compares
it with the archived database. The new store has an origin hash of its
own, computed the same way from its own configuration and origin
checkpoint.

| State | Treatment at the boundary |
| --- | --- |
| World and time | Tick, seed, random number state, terrain, entity IDs and allocator, components, integrity, wreckage, resource balances and messages are kept exactly. The snapshot hash must be unchanged. |
| Controller continuation | Entity and software labels, exact memory JSON and previous events are kept. Only the interpreter and script paths are relocated. All old content hashes and the new interpreter's bytes are verified. |
| Past software | Original pins are kept, and a verified pin at the new path is added for every version ever deployed, including removed and retired ones. The whole published catalog and its files are kept, including files that were written but never entered the catalog. |
| Retries and knowledge | Original operation IDs, normalized requests, hashes, results, revisions and ticks are inherited. Duplicate or conflicting IDs across the boundary are rejected. The initial installations and the receipts of retired ones are kept. |
| Ownership and player metadata | The home entity and original ownership records are kept. The new world's ownership list starts from the old world's verified list of units manufactured at home. Backlog entries keep their creation and update ticks. |
| Operations | Tick interval and management token are kept. The old pause and interruption flags are recorded in the handoff, but the new world always starts paused with no interrupted-tick marker. |
| Old records | The complete handoff is kept under `history/schema2/`, including the unmodified old database, artifacts and token. It is private operator data. |

The origin checkpoint's `continuity` has two fields, `artifacts` and
`operations`. Inherited operations keep their original revision and tick
and their canonical payloads. Recovery loads them before it reads the
new journal, so an old operation ID cannot be used again. Ordinary writes
still enforce old pins, the stale-store check described under
[Transaction boundary](#transaction-boundary), and transactional
publication.

The first diagram shows which process touches which data. Notice that
the old records reach the new store as checked evidence. The new code
never executes old actions.

```mermaid
flowchart TD
  O[Old build] -->|Verify old history| S[(Old world, unchanged)]
  S -->|Offline export| H[Private handoff]
  H -->|Validate and convert| T[New code]
  T --> N[(New world, paused at its origin)]
  H --> A[Copy kept in history/schema2]
  A -->|Hashes checked against| N
  N -->|Operator resumes| J[New journal]
```

The second diagram shows revision numbering across the boundary, with R
and T standing for the old head's revision and tick. The upgrade uses
one revision and no tick, so old receipt revisions stay unambiguous.

```mermaid
flowchart LR
  A["Old head: revision R, tick T"] --> B["New origin: revision R+1, tick T"]
  B --> C["Management: revision R+2, tick T"]
  C --> D["Next tick: revision R+3, tick T+1"]
```

The checkpoint schedule in the new store counts from its origin tick.

### What each verification step proves

1. **The old build verifies the old world.** It replays its own accepted
   actions, checks the result against its checkpoints and exports the
   verified session. Controllers are not run.
2. **The new code verifies the handoff.** It checks file hashes, the old
   archive's hash chains, that state and metadata agree, that the old
   build is the supported one, and that the conversion is exact. It
   binds the archive and handoff hashes into the new origin. It does not
   run the old rules or repeat the old replay.
3. **The new code verifies the new segment.** Recovery replays only the
   journal after the new origin. Server start-up and `validate` also
   recheck the copy under `history/schema2/` against the origin.

Repeating the old replay needs the old build and the old data, which is
why the operator keeps both. The copy under `history/schema2/` preserves
the records and their original absolute paths. It is not a runnable old
installation, and nothing launches old code or replays actions across
versions.

## Transaction boundary

Each tick or new management operation is one SQLite transaction. For a
tick, the store stages the next world, random number state, accepted
inputs, events, radio state, surviving deployments, memories and previous
outcomes. For a management operation, it stages a validated replacement
roster and a receipt, and keeps the existing snapshot and previous
events. Both write a journal row, insert a checkpoint if one is due and
advance the head. The new session, revision and receipt are published to
the caller only after the database commit succeeds.

The store uses SQLite rollback journaling (`journal_mode=DELETE`) with
`synchronous=FULL`. `BEGIN IMMEDIATE` takes the writer lock before the
head is checked or any controller runs, and holds it through staging and
commit. Writers are therefore serialized. A writer that cannot get the
lock fails without publishing anything.

Before staging, the writer compares the stored revision, tick and head
hash with the values it last published. A management commit on the same
tick therefore makes an older `Store` object stale before it can run
controllers or write. A restart begins at the head, so committed
resource transfers, message deliveries, ID allocations and memory
updates are not performed twice. Expected action rejections keep their
normal outcomes. An unexpected error in a rule or an observation aborts
the whole tick.

| Failure point | Result |
| --- | --- |
| Before staging finishes | The previous committed session stays authoritative. |
| Before the database commit | No new revision is stored. Reopening recovers the previous session and receipts. |
| After commit, before publication | Reopening recovers the committed revision and any receipt, even though the original process still held the old session. |
| Unclear commit result, or publication failed | Stop using that `Store` object and reopen before any further controller invocation or management operation. |

This diagram shows the order of work in one tick. Notice that the new
session is published only on the success branch.

```mermaid
flowchart TD
  A[Take writer lock and check head] --> B[Verify controller artifact pins]
  B --> C[Stage the tick with the shared transition]
  C --> D[Write journal row, and checkpoint if due]
  D --> E{Commit outcome}
  E -->|Success| F[Publish new in-memory session]
  E -->|Failure before commit| G[Keep previous committed session]
  E -->|Unclear| H[Reopen and verify head before running anything]
```

The exactly-once guarantee covers values in the stored session and
nothing else. A retry before commit can run controller code again, and a
database rollback cannot undo a subprocess's file writes, network
requests or other effects on the host. The usual assumptions about the
operating system and disk apply. This is not a replicated service and
does not protect against losing the disk.

`Store.advance` and `Store.manage` accept a failure-injection callback
with two points, `before_commit` and `after_commit`; the second fires
before publication. Tests use both, with raised exceptions and with
real process termination. The callback is test instrumentation.

The next diagram shows how revisions and ticks relate when deployments
change between ticks. The numbers are made up for the example.

```mermaid
flowchart LR
  A["Revision 100 / tick 100"] --> B["101 / tick 101: tick"]
  B --> C["102 / tick 101: install"]
  C --> D["103 / tick 101: replace"]
  D --> E["104 / tick 102: tick"]
```

## Deployment commits and retry receipts

`Store.manage(operation_id, request_json, deployments, result_json)` is
an internal operation for trusted callers. The server passes an
authorized replacement roster, decides whether memory is kept or reset,
and supplies canonical request and result JSON. The store validates the
entities, memories and software pins. It does not decide who owns an
entity or whether it is in reach. `manage` works while the world is
paused and never runs a controller. `advance(deployments=...)` remains
for callers that change the roster as part of a tick.

The store allows 1 to 128 ASCII characters from `[A-Za-z0-9_.:-]` in an
operation ID. The [player API](PLAYER.md#receipts-and-retries) accepts
only a label of 1 to 64 characters starting with a letter or digit and
continuing with letters, digits, `_`, `.` or `-`. The storage limit
leaves room for internal names. Players cannot use the `initial:`
prefix used for the server's initial installation records.
Its request hash is the canonical JSON digest, so `true` and `1` are
different requests. The server must put the whole requested intent in
the request value and make the result safe to show its client.
Persistence adds no software commands, host paths or private state to a
receipt.

A successful commit creates an immutable `OperationReceipt` with
`operation_id`, `request_hash`, `revision`, `committed_tick` and
canonical `result_json`. `Store.operation(operation_id, request_json)`
returns that receipt or `None`. `Store.operations` returns all receipts
in revision order. Both check that the `Store` object is not stale.
Reusing an ID with a different request raises `OperationConflict` and
changes nothing.

Call `Store.operation` before checking whether a retried request is
still allowed. `Store.manage` makes the same lookup inside its write
transaction before it looks at the roster, artifacts or result. A retry
that matches therefore returns the original receipt even after later
ticks, movement, removal or retirement, and cannot reset a memory twice.
Rejected and rolled-back operations leave no receipt. Receipts never
expire.

After an unclear commit, close and reopen the store before looking the
operation up. A recovered receipt proves the operation committed. If
there is none, the caller can check authorization afresh and try again.

## Trusted provenance queries

`Store.committed_events()` runs the same origin-to-head recovery inside
one read transaction and returns the journal's `TickEvent` values. It
returns nothing from before the origin and nothing for management
commits. The server uses these events at start-up to extend its
ownership list with units manufactured since the origin. While running
it reads `store.session.previous_events` after each tick, which holds
the events of the tick that committed last. An upgraded world keeps
earlier manufactured ownership in its validated player metadata, so old
events never have to be replayed under new rules.

The method repeats full recovery, so its cost grows with the history,
and it is meant only for start-up. Its events are authoritative and must
never be passed to players as observations or history.

## Software identity and restart

A controller's software identity and version are labels. A stored
deployment also pins the interpreter and script bytes, and matching
labels alone never allow continuation with changed files. The supported
command line is an absolute path to the current Python interpreter,
`-I -S`, an absolute path to one `.py` script, and optional fixed
arguments. The whole argv is part of the software's identity. The
in-memory runtime accepts a wider range of commands; the store accepts
only this shape because it can verify it.

Missing or changed software stops controllers from continuing, before
any is invoked. It does not stop recovery or replay, which need no
controller files. Nothing falls back to another interpreter or version.
A new deployment commit verifies the replacement roster first. A known
identity, version and argv with changed bytes is rejected even if its
deployment was removed or retired. The pin includes the full argv, so
the store does not reserve a label pair across every possible command.
The upgrade keeps the original pins and adds verified pins at the new
paths, including for versions no longer deployed.

The server's catalog of published controllers adds a stricter rule: one
identity and version pair names one script hash and one memory schema.
Publishing different content under that pair is refused even when the
software is no longer deployed. The catalog and the store's pins are
separate checks, and neither accepts new bytes because the labels match.

### How published source is stored on disk

`PlayerStore.publish` in the server writes each published controller to
`artifacts/<sha256>.py` in the world's data directory, read-only. It
writes a temporary file, syncs it, renames it into place and syncs the
directory, and only then inserts the catalog row. A crash between the
rename and the catalog insert leaves a file with no catalog entry. A
later publication of the same bytes verifies that file and uses it; it
is never overwritten. The two controllers bundled with the starter world
keep their original filenames, `gather.py` and `manufacture.py`. Start-up
verifies every catalog entry against its file, not only the deployed
ones.

Pins do not capture a whole Python environment. Continuation assumes the
host's interpreter and standard library are unchanged and that nobody
edits artifact files while the server runs. A script hash says nothing
about files the script imports, external services, or the side effects
of subprocesses.

When an entity is destroyed, its deployment is retired in the same
committed tick. Recovery does not bring it back from an older
checkpoint. The old memory stays in the history, where only trusted code
can read it. Keeping it does not make it reachable through any gameplay
action.

## Restart demonstration

`examples/persistence_grid.py` runs a small combat encounter across
several processes, kills two of them around a commit, and checks that
the recovered world equals an uninterrupted run. After
[development setup](DEVELOPMENT.md), run it from the repository root:

```bash
uv run --no-sync python -m examples.persistence_grid
```

It creates its databases in a temporary directory and removes them when
it finishes. It prints the scenario settings, then one line per child
process with its process ID, the tick it last published and its exit
code, then a summary and the final hashes:

```text
  initialize: pid=40105, published_tick=2, exit=0
  crash-before: pid=40112, published_tick=2, exit=71
  crash-after: pid=40117, published_tick=2, exit=72
  continue: pid=40121, published_tick=32, exit=0
```

The process IDs differ on every run. Exit codes 71 and 72 are the two
deliberately killed children: one before its commit and one after its
commit but before publication. The lines after these say that both
losses were recovered and that the full session equals uninterrupted
play. The set-up and what the demonstration does and does not establish
are in the [persistence validation record](records/PERSISTENCE_VALIDATION.md).

## Trust and information boundaries

The database, checkpoints, journal, hashes and diagnostics are
privileged data. They can contain entities a player has not seen, remote
inventories, undelivered messages and private controller memory. They
are never given to controllers or exposed as player queries. The
observation adapters are the only view of the world that players get.

Checkpoints exist for recovery. They are not a history feature for
players, and persistence adds no game mechanic. Player-facing history
and replay are not built; see [What exists today](STATUS.md).
