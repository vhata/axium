# Axium player client

`axium-client` is an independent Python 3.12 package with a standard-library
HTTP SDK and an `axium` command. It imports no engine, rules, persistence or
server package. Controller execution remains the server's trusted-local
contract; this client does not make arbitrary software safe to run.

Install its built wheel into a Python 3.12 environment. Obtain the server URL
and management token from its operator. Keep the token in a local file and
set the connection values before issuing commands:

```bash
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE=/path/to/management.token
axium observe
axium targets
axium software list
axium deployments list
axium ops status
```

`--url` overrides `AXIUM_URL`. `--token-file` overrides
`AXIUM_TOKEN_FILE`; either selected file takes precedence over `AXIUM_TOKEN`.
There is no token command-line argument, and configuration representations
hide the token. A missing or invalid selected token file is an error, without
falling back to another credential. Without credentials, protected operations
receive the server's authentication error. The default URL is loopback;
`--timeout` defaults to 30 seconds.

Publish one standalone Python file, then explicitly choose memory handling:

```bash
axium software publish controller.py --identity my-controller \
  --version 1 --memory-schema my-memory-v1
axium deployments install 4 --identity my-controller --version 1 \
  --memory-mode reset --memory-file initial-memory.json
axium deployments replace 4 --identity my-controller --version 2 \
  --memory-mode retain
axium deployments remove 4
```

The client uploads exact file bytes as base64; it never sends a host path.
Source changes do not change an already published artifact. Reset defaults
to JSON null or uses the supplied memory file. Retain includes no memory
value and requires the server's compatible schema. Removal explicitly resets
and supplies no software or memory. Eligibility is checked by the server at
the serialized command boundary; target discovery grants no durable right
to update a unit that subsequently leaves local reach.

Successful commands write one JSON object to stdout. SDK/API, configuration
and file failures write a JSON error to stderr. Help and argument-parser
usage remain ordinary text. Exit codes are 0 for success, 2 for usage or
local input, 3 for transport or malformed response, and 4 for an HTTP error.
Errors omit raw response bodies, source and private filesystem paths.

Deployment commands generate an operation ID or accept `--operation-id`.
Both their receipt and a failed request's structured error retain the ID.
An operator can retry the *identical* request with that ID to obtain its
original durable receipt. A different request with the same ID conflicts.
The client never retries automatically and never follows HTTP redirects.
A timeout can occur after a mutation committed: inspect status/receipts before
acting. `ops step` has no idempotency key and must not be blindly repeated.

```bash
axium backlog create --entry-id gather-return \
  --title 'Investigate return energy' --description 'Observed a delayed return' \
  --reference software:my-controller@1 --reference observed-tick:42
axium backlog show gather-return
axium backlog update gather-return --title 'Investigate return energy' \
  --description 'Compare reserve policies' --reference software:my-controller@2
axium backlog close gather-return
axium backlog list
axium ops pause
axium ops step
axium ops interval 5
axium ops resume
```

Backlog updates supply the desired complete fields. Closing fetches the note
and writes those fields with closed status; this is not a concurrent-edit
merge. References are player-authored notes, not privileged existence checks.
Administrative deployment receipts do not reveal current remote unit state.
`observe` only reads the home observation; there is no arbitrary-entity
observation command.

The SDK exposes the same operations:

```python
from axium_client import Client, ClientError, load_config

client = Client.from_config(load_config())
print(client.observation())
try:
    receipt = client.deploy(
        "replace", 4, identity="my-controller", version="2",
        memory_mode="retain", operation_id="known-replacement-id",
    )
except ClientError as error:
    print(error.as_dict())
```

`Client(url, token, timeout=30)` is also available for embedding. Responses
are JSON dictionaries; `ClientError` carries a stable `code`, HTTP `status`
when present, and any generated deployment/backlog identifier. Request DTOs
are assembled explicitly instead of sharing trusted server models.
