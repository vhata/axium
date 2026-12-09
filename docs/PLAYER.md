# Developing civilization software

Increment 0.9c supports a trusted single player working in an independent
source repository. The player publishes standalone Python controllers,
services units at home, observes legitimate home-base knowledge and keeps
a small engineering backlog. The server continues to own the world and
run its controllers when the client disconnects.

## First successful deployment

The operator first [initializes and starts a world](SERVER.md). Initialization
creates a random management credential at `DATA_DIR/management.token`, with
owner-only permissions. Give that credential only to trusted players and
agents: publishing code grants execution with the server user's real host
permissions. It is not an untrusted upload or a security sandbox.

The client requires Python 3.12 and has no third-party runtime dependencies.
An operator can build its wheel with `uv build --package axium-client` and
give the wheel to the player. Install it into the player's own environment;
no engine, rules, runtime, persistence or server package is required:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install /path/to/axium_client-0.1.0-py3-none-any.whl
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE=/absolute/path/to/management.token
.venv/bin/axium --help
.venv/bin/axium ops status
.venv/bin/axium observe
.venv/bin/axium targets
```

Copy [civilization-starter](../civilization-starter/README.md) into an
independent directory or source repository. Its programs read protocol-5
JSON from stdin and write JSON to stdout; they import only the standard
library. Its workflow script imports only the client. It demonstrates
publication, source edits, explicit replacement memory, manufacturing,
local installation and an investigation note. Axium implementation changes
are not part of the player's edit/publish/deploy loop.

Activate the client environment with `source .venv/bin/activate`, or use
the full path to its `axium` executable. From the copied source directory:

```bash
axium software publish factory.py --identity player-factory --version 1 \
  --memory-schema player-factory-v1
axium deployments replace 1 --identity player-factory --version 1 \
  --memory-mode reset
axium ops resume
```

Use `targets` to discover the home ID and eligible units; `1` above is the
documented starter's home, not a global lookup mechanism. CLI output is JSON
on stdout; errors are JSON on stderr. `python -m axium_client` is equivalent
to `axium`. See [client usage](../packages/client/README.md) and command help
for all arguments, token-file precedence and exit codes.

## Access and knowledge

All player routes, `/status`, and operational mutations require
`Authorization: Bearer TOKEN`. `/livez`, `/readyz` and `/openapi.json` are
public operational/discovery endpoints; they contain no player observations,
controller source, private memory or host paths. Missing/incorrect credentials
return `401 unauthorized`; unavailable credential initialization returns
`503 management_unavailable`. There is no cookie authentication, public
upload, arbitrary file reader or execution-command endpoint. The default
listener and Compose port remain local-only. TLS, remote access and
multi-player authorization are not supplied.

The credential is loaded at process startup. An operator can stop the server,
replace the token file with a new private random URL-safe token and restart
it; clients must use the replacement. Controllers run as the same trusted
OS user and can access the host outside the gameplay protocol. Neither the
token nor simulated radio range protects the host from malicious controllers.

The player has access to the configured physical home base. The current
observation endpoint calls the same rules projection as that base's controller:
own resources/condition and previous outcomes, component-granted local and
camera observations, and only messages already delivered to that base.
It never projects another unit's onboard view or memory. Camera sightings
retain their existing public hardware/service limits; they do not disclose
remote inventories. The response identifies its committed logical tick.

Received radio reports remain sender-supplied claims with authoritative sender
and send tick. They are not live remote state. The inbox lasts one committed
tick, exactly as in the controller protocol. This endpoint does not retain
missed reports or reconstruct historical observations; persistent player
history and investigation remain 0.9d. The starter has no radio, so its
initial useful knowledge comes from the home camera and own storage.

The software catalog is administrative knowledge of published versions.
Deployment records are initial installation knowledge and acknowledged
management intent, with activation ticks and revisions. They are retained
even when a distant entity is destroyed, disappears or changes position.
They do not assert present existence, operational status, connectivity or
current memory. Only currently eligible targets show their current local
installation. There is no global entity roster or connected-to-base flag.
Initial records use the reserved `initial:ENTITY_ID` namespace, outside
the syntax accepted for player operation IDs.

## Immutable software

Publishing and deploying are separate operations. Publication accepts a
base64 encoding of exact UTF-8 standalone Python source, explicit identity,
version and a memory-schema label. The server checks syntax without executing
the source. Labels contain 1–64 ASCII characters, starting with an alphanumeric
character and then using alphanumerics, `.`, `_` or `-`; they never become
filesystem paths or shell fragments. An 8 MiB HTTP-body limit is a host
transport bound, not a gameplay source-code restriction.

Published source is stored as read-only SHA-256-addressed files under the
world's managed artifact directory. The file and directory are synced before
the catalog commit. A crash before catalog commit can leave an unreferenced
file; it is retained and verified on a later matching publication, never
silently replaced. The two initial bundled controllers retain their stable
copied starter filenames and verified hashes. Source files in the player's
repository are independent of all deployed copies.

The same identity/version can be published again only with identical source
bytes and memory-schema label. Otherwise publication returns
`409 software_version_conflict`. Multiple versions can coexist, and identical
bytes may have multiple explicit labels. There is no artifact deletion API;
catalog entries and historical pins are retained after replacement/removal.
Startup checks the entire managed catalog, and Store checks active executable
and script pins before continuation. Missing or changed artifacts cause an
explicit failed world; they are never downloaded, regenerated or substituted.

Execution uses the original absolute Python interpreter, `-I -S`, and the
managed script path, without a shell or caller-supplied argv. Only standalone
standard-library programs are supported. Syntax checking does not establish
protocol correctness, successful imports or safe behavior. There is no
dependency installer, multi-file package format or hermetic standard-library
capture. Preserve the exact implementation, interpreter, standard library,
artifact bytes and managed paths for ordinary restart or source recovery.
The explicit [operator upgrade](UPGRADING.md) can relocate managed paths
between its supported installations while retaining exact bytes, memory and
historical identity bindings. Strict compatibility remains enforced;
installing a newer Axium image alone is not a world migration.

### From editable source to deployed software

```mermaid
flowchart TD
  S[Independent civilization source repository] -->|Publish exact bytes| A[Immutable version 1]
  S -->|Edit and publish new version| B[Immutable version 2]
  A -->|Local servicing| U[Unit A with private memory]
  B -->|Local servicing| V[Unit B with private memory]
  B -->|Local replacement| U
```

The two arrows into Unit A represent alternatives over time, not concurrent
deployments. Publishing is not installing: an expedition outside physical
servicing reach cannot receive magical software updates. A rollback selects
an earlier software artifact, not an earlier world state.

## Civilization upgrades and player continuity

A supported [operator upgrade](UPGRADING.md) preserves the civilization's tick,
active private memories, published versions and engineering backlog. The
source and destination have separate databases; the destination begins paused.
The operator resumes it only after complete validation. Controller source
repositories and the ordinary publish/deploy workflow stay independent.

Initial installations, acknowledged deployment receipts and verified
home-manufactured ownership survive the history boundary, including knowledge
of retired installations. An unchanged old operation ID still returns its
original receipt before checking current target eligibility; conflicting
intent remains a conflict. The upgrade neither resets memory nor makes an
old identity/version available for different software bytes.

Local servicing still requires current legitimate visibility, ownership and
physical reach. Preserved ownership is internal provenance, not a player
endpoint listing hidden or remote units. The operator archive contains private
authoritative state and is not a player history feature. Historical player
investigation remains increment 0.9d.

## Local servicing and memory

Eligible entities are the initial home and its initial worker, plus units
manufactured by that home in verified committed history. Discovery still
requires the current home camera to see a candidate; the home itself is
directly accessible. The target must be within Manhattan distance one of
home, have Position, and not be wreckage. Existing Structure must be
operational; absence of Structure alone does not forbid deployment.
Publishing a version grants no remote installation power. Radio connectivity
does not extend servicing range. Enemy or other unowned units are ineligible.

Eligibility is checked when the queued command executes, after any earlier
tick commits. A previously visible target may have moved. Unknown, unowned,
unseen, remote and destroyed targets all return the same
`409 deployment_target_unavailable`; error detail cannot enumerate them.
Only after passing that check can an install report `deployment_exists`,
a replacement report `deployment_missing`, or software validation run.

Install requires an empty local deployment slot; replace requires an active
local deployment. Remove discards the deployment and its memory; removing
an already empty eligible slot is valid. Structural destruction continues
to retire active software and memory in the existing tick transaction.
No operation resurrects retained historical memory.

Every install/replace explicitly chooses `reset` or `retain`. Reset uses
the supplied protocol-valid JSON memory, defaulting to null. Retain is
replacement-only and carries the current private memory without returning
it to the client. Old and new catalog versions must declare the same
memory-schema label, otherwise `409 incompatible_memory`. This is the
trusted author's compatibility assertion, not automatic semantic validation
or memory migration. Remove requires reset with no memory or software fields.

Activation is a durable management revision at the current logical tick.
It changes only the deployment roster/memory, preserving world state, RNG,
messages and previous outcomes. The next logical tick invokes the committed
replacement. Commands work while paused; no hidden simulation tick is used
to publish software, change deployments or edit notes. The HTTP response
waits for its committed activation boundary. All database/controller work
runs on the existing single owner thread, including management reads.

## Retries and failures

Deployment commands require an `operation_id`. The client generates a UUID
unless the caller supplies one, and includes it in error output if a request
fails. Save the ID and the exact request. Retrying that same intent with the
same ID returns the original committed receipt, even after subsequent ticks,
movement, replacement or removal. It does not repeat a memory reset.
Different normalized intent with the same ID returns
`409 operation_id_conflict`. Successful receipts are retained indefinitely;
their revisions distinguish several operations at one logical tick.

The owner checks deduplication before mutable target eligibility. A lost
HTTP response does not cancel accepted work. A failed/ambiguous persistence
operation stops advancement, recovers the durable head without running
controllers, and latches failure. Repair/restart establishes a paused owner;
the original operation ID then safely resolves whether activation committed.
There is no exactly-once network-delivery claim. External controller side
effects are outside SQLite transactions.

Publication retries use identity/version and exact content/schema, so a lost
response can be retried safely. Backlog PUT is a desired-state operation:
the same entry ID and body are a no-op when already equal. A retry can replace
an intervening edit, so concurrent note editors must coordinate; there is
no compare-and-swap. Operational single-step still requests a new tick on
each call and must not be blindly retried after an uncertain response.

The client sends each request once and never follows redirects carrying
credentials. On uncertain results, inspect status and records or use the
documented stable request identity. Queue saturation returns 503. After at
most sixteen queued commands, an overdue autonomous tick gets a turn;
a pause already at the front and shutdown retain priority. Commands retain
FIFO order, and ticks never overlap. Deliberate interval/pause changes still
have their documented scheduling effect.

## API and engineering backlog

OpenAPI at `/openapi.json` describes explicit request/response schemas.
Unknown fields and malformed JSON return `422 invalid_request` without
echoing request contents or host exceptions. JSON errors have a stable
`error` code. Software-not-found and backlog-not-found use 404; conflicts
use 409; unavailable/failed worlds use 503.

| Method and path | Purpose |
| --- | --- |
| `GET /player/observation` | Current home observation, capabilities and committed tick. |
| `GET /player/targets` | Currently visible owned targets within local servicing reach. |
| `GET /player/software` | Retained identity/version/hash/schema catalog, without source paths. |
| `POST /player/software` | Publish `identity`, `version`, `memory_schema`, `source_base64`. |
| `GET /player/deployments` | Initial installations and successful management receipts. |
| `POST /player/deployments` | `operation_id`, `action`, `entity_id`, software labels and explicit memory policy. |
| `GET /player/backlog` | All player note entries. |
| `GET /player/backlog/{entry_id}` | One note. |
| `PUT /player/backlog/{entry_id}` | Set the complete desired note state. |

A backlog entry has a stable caller-selected ID, title, brief description,
`open`/`closed` state and optional string references. Creation and latest
change carry logical ticks, but editing does not advance time. References
can name known entities, software versions, observations or incidents as
player-authored text. The server does not resolve or confirm them against
hidden state. This backlog is separate from Axium's Docket development queue.
Closed entries remain available. There are no projects, assignments,
external issue trackers or automated investigation agents.

## Python SDK

```python
from pathlib import Path
from axium_client import Client, load_config

client = Client.from_config(load_config())
home = client.observation()
client.publish("my-factory", "1", Path("factory.py").read_bytes(),
               memory_schema="factory-v1")
receipt = client.deploy("replace", home["home_entity_id"],
                        identity="my-factory", version="1",
                        memory_mode="reset", memory={},
                        operation_id="factory-install-1")
note = client.put_backlog(title="Investigate return route",
                          references=(f"observation:{home['tick']}",),
                          entry_id="return-route")
client.close_backlog(note["entry_id"])
```

The SDK returns JSON-shaped dictionaries. The language-neutral controller
protocol remains independent of this Python HTTP client. Ordinary HTTP tools
can perform the same workflow; a custom editor or agent platform is not
required. Historical replay, laboratory execution, radio-carried software
updates, browser UI and untrusted-code hosting remain separate increments.
