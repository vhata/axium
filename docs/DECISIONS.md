# Decision log

Status: Accepted = agreed design direction; Proposed = recommended but not yet explicitly chosen. IDs are stable. Supersede entries rather than silently rewriting history.

| ID | Status | Decision | Rationale |
|---|---|---|---|
| D001 | Accepted | Name the world Axium | Evokes axioms and emergent rules. |
| D002 | Accepted | Persistent autonomous world | Consequences, logistics and evolution matter beyond sessions. |
| D003 | Accepted | Physical base and autonomous expeditions | Durable investment with repeatable risk. |
| D004 | Accepted | Gates to ephemeral realms | Combine roguelite runs with a continuous home world. |
| D005 | Accepted | Component-granted APIs, no fixed classes | Hardware composition creates new software possibilities. |
| D006 | Accepted | Avoid source-code size restrictions | Encourage robust, readable software and tests. |
| D007 | Accepted | Communications constraints and onboard fallback | Resilience and distributed coordination are real gameplay. |
| D008 | Accepted | Large reproducible simulation batches | Engineering experimentation is itself play. |
| D009 | Accepted | Meaningful failure and retained learning | Losses create problems to investigate, not just punishment. |
| D010 | Accepted | Engineering backlog | Flag issues without requiring immediate attention. |
| D011 | Accepted | Discovery progressively gives way to invention | Accessible early progression; open-ended advanced play. |
| D012 | Accepted | Base indestructible by default; optional vulnerability | Avoid demanding constant attendance; enable voluntary higher stakes. |
| D013 | Accepted | Periodic civilization archive; optional recovery | Roguelite continuity across civilization resets. |
| D014 | Accepted | Agent-assisted coding is legitimate play | Agents can implement, test and improve strategies. |
| D015 | Accepted | Extensible and ultimately evolving mechanics as a long-term goal | Players may discover or create interactions beyond authored content. |
| D016 | Accepted | Independent AI civilizations are future scope | Preserve possibility without blocking initial gameplay. |
| D017 | Accepted | Respect player time; no artificial waiting | Asynchronous play should reward engineering rather than attendance. |
| D018 | Proposed | Matter, energy, information and technology as resource categories | Distinguish material from knowledge rewards. |
| D019 | Accepted | Deterministic headless simulation, filtered APIs and replay | Enable comparable experiments and information boundaries. |
| D020 | Proposed | First Contact as first playable vertical slice | Validate the gameplay loop before generalizing the engine. |
| D021 | Proposed | Obelisk preserves knowledge rather than physical inventory | Rebuilding retains meaningful progression without restoring the same world state. |
| D022 | Accepted | Local trusted single-player prototype before public execution | Reduce scope while preserving future isolation requirements. |

| D023 | Accepted | Logical ticks with configurable live cadence and accelerated lab | Same simulation across modes. |
| D024 | Accepted | Deployable autonomous controllers, language-neutral protocol | Units operate independently of human clients. |
| D025 | Accepted | Enforced information boundaries and simulated messaging | Make disconnection and imperfect knowledge meaningful. |
| D026 | Accepted | Composable entities, components and registered rules | Support extensibility without fixed classes. |
| D027 | Accepted | Finite square grid initially; topology not a kernel invariant | Simplify the first slice. |
| D028 | Accepted | Snapshots and ordered journal separate from Obelisk | Distinguish operational recovery from gameplay continuity. |
| D029 | Accepted | Pause simulation during server downtime | Avoid unexpected catch-up effects. |
| D030 | Accepted | Python-first; optimize or add Rust when justified | Prioritize iteration over speculative performance. |
| D031 | Accepted | Single server, SQLite, FastAPI, Docker Compose | Minimize infrastructure complexity. |
| D032 | Accepted | Monorepo with explicit package boundaries | Separate responsibilities without microservices. |
| D033 | Accepted | API and CLI first; browser spectator and analysis | Programmatic play and accessible observation. |
| D034 | Accepted | Single-player, trusted local controllers initially | Defer public untrusted execution; not a security sandbox. |
| D035 | Accepted | Increment 0.1 uses a Python 3.12 uv workspace, initially containing only `axium-engine`; pytest, Ruff and strict mypy share one lockfile | Establish testable package boundaries without empty future systems. Exact dependencies are locked; isolated build tooling is pinned separately. |
| D036 | Accepted | Tick 0 is initial state; each successful trusted transition commits tick n + 1, replacement data, ordered events and staged RNG state | Manual and accelerated execution share one path, independent of wall time. Exceptions preserve the previous committed tick under the immutable-data contract. |
| D037 | Accepted | Initial kernel accepts recursively immutable world data and ordered accepted-input tuples through one trusted transition function | Avoid choosing gameplay schemas or a generic component framework before mechanics exist. Frozen wrappers do not enforce deep immutability; this is not a player API or sandbox. |
| D038 | Accepted | Use an isolated seeded Python RNG and in-memory snapshots tagged with a ruleset version; order internal events by resulting tick and index | Enable same-runtime deterministic tests and continuation now. Durable formats, code identity verification, cross-version replay and simultaneous-action conflict resolution remain undefined. |

| D039 | Accepted | Keep entity/component state in `axium-rules`, with monotonically allocated world-local integer IDs and immutable tuples ordered by ID/component key | Snapshotting the allocator preserves deterministic creation without RNG use. Typed component payloads compose entities without unit inheritance; structural checks reject accidental mutable state. |
| D040 | Accepted | Use a fixed, versioned trusted registry with explicit component/action keys, exact payload types and component-granted capability names | New definitions compose outside the kernel. Capability requirements express eligibility; action-specific validation still determines availability. This is neither a player plugin mechanism nor an untrusted-code boundary. |
| D041 | Accepted | Validate 0.2 intents against tick-start state, then resolve accepted actions in submission order with current-state rechecks; preserve initial rejections and reject stale prepared batches | Separate proposals, accepted internal inputs and outcomes while preserving deterministic ordering. This narrowly defines illustrative-action resolution, leaving movement/combat conflicts, ownership and fairness open. |
| D042 | Accepted | Expected action rejections are explicit no-ops for state and RNG; unexpected trusted-rule errors abort the entire tick | Per-action RNG staging permits predictable refusals without hiding programming errors or weakening the kernel's atomic tick semantics. |
| D043 | Accepted | Complete Docket with staged check-only hooks, shared product gates, CI hygiene and an initially empty review ledger | Preserve partial staging, make workflow failures visible and retain independent review evidence. Full codebase review, claimable roadmap/stacks and extended scheduled checks remain separate future work; the user retains landing authority. |
| D044 | Accepted | Implement 0.3 as an optional immutable square terrain value in rules state, integer Position and Walking components, and a fixed movement registry; generate terrain from a separate explicit scenario seed | Real spatial data belongs in snapshots rather than registry closures. Row-major Boolean cells and four-direction single-cell steps are enough for the first slice; nonspatial rules still work and the kernel imposes no topology. Generation guarantees neither connectivity nor spawn locations. |
| D045 | Accepted | The initial movement ruleset uses tick-start occupancy, rejects all otherwise-valid moves from actors proposing several, then rejects all contenders for each destination | No ID, input-order or random initiative. Swaps, rotations and entry into cells vacated that tick are blocked; admitted moves are independent. This avoids dependency graphs and cascading failures, at the cost of convoy throughput. Revisit for later gameplay; this does not define combat or mixed spatial mutation phases. See SPATIAL.md. |
| D046 | Accepted | Add pure ruleset world validation and refusal-only batch validation to the existing trusted registry, retaining sanitized conflict outcomes in prepared inputs | Enforce position/terrain/occupancy invariants and decide movement competition before effects without changing the kernel or adding a generic phase engine. Expected refusals remain outcomes; invalid trusted state or callbacks preserve whole-tick failure semantics. |

| D047 | Accepted | Add dependency-free `axium-protocol` version 1 using strict UTF-8 JSON request/response objects, with own-state observations, proposals, replacement memory and diagnostics | Keep the contract language-neutral and separate from authoritative types. Explicit fields, JSON-safe integers, finite numbers and bounded nesting reject ambiguous messages; transport byte limits live in runtime. See CONTROLLERS.md. |
| D048 | Accepted | Add `axium-runtime` depending only on protocol, with immutable labeled software/deployments and a fresh trusted POSIX subprocess per invocation | Independent JSON memories avoid process-global state. Concurrent bounded pipe I/O, a monotonic deadline, minimal environment, disposable cwd and best-effort group cleanup make failures predictable. This is not a sandbox or verified build/deployment service; persistent workers and arbitrary untrusted execution remain deferred. |
| D049 | Accepted | Put explicit own-state projection and movement proposal conversion in rules, adding a rules-to-protocol dependency; compose authority/runtime/kernel only in a trusted example coordinator for now | Keep game knowledge out of runtime and kernel without creating a premature server package. Bind actors from deployments, require a movement-only action registry, conceal environmental refusal causes and renumber outcomes locally. A future action needs an explicit wire conversion; registration alone never grants controller access. |
| D050 | Accepted | Build all observations from one starting tick, invoke instances in entity order and resolve one existing batch; publish candidate world/RNG, per-instance memory and previous outcomes as one immutable Session | Valid responses commit replacement memory even for rejected actions. Invocation failures retain that instance's memory and submit nothing; trusted tick/projection failures preserve the entire previous Session. Existing movement conflicts remain unchanged. Retries may repeat external controller side effects; authoritative replay uses recorded accepted inputs, and memory replay additionally needs responses/checkpoints. |

| D051 | Accepted | Register typed Camera hardware in `grid-v2`, with a positive interoperable integer range and passive `grid.camera` capability | Presence grants vision; Position is required for a view. Keep damage, power and sensor families deferred, and keep the kernel unchanged. See SENSORS.md. |
| D052 | Accepted | Use inclusive Chebyshev range and integer center-to-center supercover visibility, with opaque walls and conservative exact-corner blocking | Wall targets are visible but hide cells behind them; entities do not occlude. Clip to the grid, omit dimensions and hidden placeholders, order cells by row/column and entities by ID. Minimal entity DTOs carry only ID/position. |
| D053 | Accepted | Use protocol version 2 only, superseding D047's wire version, with explicit camera DTOs and a public capability allowlist in the trusted adapter | Reject incompatible versions rather than silently changing the meaning of version 1. Preserve blind own-state observations, coarse outcomes, actor binding and tick-start atomic memory/replay semantics. Registry membership alone never exposes an action or capability. |
| D054 | Accepted | Keep terrain memory and breadth-first exploration entirely in standalone player software; compare matched synthetic runs in a small executable example | The authority provides current visibility, never a historical map. Route over known floor to unvisited cells and treat visible occupancy as temporary. Developer maps and reachable-cell coverage denominators stay outside controller requests; retain degenerate seeds and avoid general balance claims. |

D018, D020 and D021 remain proposed in their detailed form. The accepted
world, progression and Obelisk directions do not settle the precise economy,
First Contact mechanics or archive contents. Implementation decisions D035–D054
record the reviewed implementation contracts, not additional game design scope.

See DESIGN.md for refinements and OPEN_QUESTIONS.md for unresolved details. Acceptance of the overall design direction does not imply approval of every example API, mechanic or implementation detail.
