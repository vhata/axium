# A civilization source directory

This directory is player-owned software, independent of the Axium checkout.
Copy it to another location or a separate source repository. Its controllers
use only protocol-5 JSON, and its management script depends only on the
`axium-client` wheel. It never reads server databases, deployment artifacts,
engine objects or private remote controller memory.

The operator must first initialize a fresh paused `starter-v1` world and
start its server. Obtain the URL and token through that operator workflow.
Install the independent client wheel into this directory's environment:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python /path/to/axium_client-0.1.0-py3-none-any.whl
export AXIUM_URL=http://127.0.0.1:8000
export AXIUM_TOKEN_FILE=/path/to/management.token
.venv/bin/python -m axium_client observe
.venv/bin/python workflow.py run
```

`workflow.py run` is an executable player-side demonstration. It pauses the
world, requires starting tick zero, and manually advances its work so it is
reproducible. It intentionally edits `factory.py` in this directory; copy a
fresh directory before repeating the demonstration on a new world.

1. Inspect the home observation and currently eligible local targets.
2. Publish factory version 1, which deliberately waits instead of building,
   and replace the home controller with explicit reset memory.
3. Let the existing gatherer autonomously deliver enough material.
4. Edit the factory's actual source from `BUILD_LIMIT = 0` to `1`; confirm
   the already published version still does not manufacture.
5. Publish version 2 and replace the local factory with retained compatible
   memory. Observe a newly manufactured local target.
6. Publish and install the independent patrol program on that target with
   explicit initial home instructions. It charges its empty battery before
   moving over visible, unoccupied floor near home.
7. Observe the original gatherer leaving the eligible target list and verify
   that a deployment request using its previously known ID fails coarsely.
8. Create and close a player engineering note about local traffic, retaining
   references to the software versions and an observed tick.

The workflow leaves the world paused and writes `workflow-state.json` with
public administrative receipts and artifact hashes. It contains no token or
private controller memory. Have the operator restart the same server, then
run:

```bash
.venv/bin/python workflow.py verify
```

Verification checks the same committed tick, immutable catalog entries,
deployment receipts and closed note through the API. Full private-state
continuity is a separate trusted developer check, not a new player query.

`factory.py` adapts the existing standalone manufacture example. Its private
`built` counter prevents another manufacture after its one-unit limit;
retaining memory is an explicit compatibility choice. `patrol.py` handles
an empty newborn battery and uses only legitimate nearby charging contacts,
camera cells/entities, capabilities and its supplied home instruction.
Neither controller imports the SDK or requires packages in its execution
process. Both remain trusted code, not a sandboxed submission.

This fixed resource scenario demonstrates a software development loop. It
does not establish balanced economics or a good traffic policy. The new
patrol can obstruct the gatherer; that is an example of a concrete player
investigation, not a reason to bypass physical occupancy or remote access.
