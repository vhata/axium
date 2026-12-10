# Trusted rules

`axium_rules` depends on `axium_engine` and holds authoritative entity/component state. Its explicit controller adapter also depends on `axium_protocol`. These are game implementation interfaces, not player/controller APIs. All rule code is trusted; none of this permits arbitrary player-authored rule execution.

## State and identities

`RulesWorld` contains an entity tuple sorted by integer ID and the next ID to allocate. IDs start at 1, increase monotonically on explicit `create_entity` calls and are local to that world history. They consume no RNG draws. A snapshot carries the allocator alongside entities; independent worlds/forks can allocate the same numbers. Global identities remain undefined. Combat structural failure preserves the identity as inert wreckage; it is never assigned to a new unit. The optional immutable `terrain` field holds `GridTerrain` for the spatial ruleset; nonspatial worlds use None. Entity creation and component edits preserve it. The immutable `pending_messages` and `received_messages` tuples hold delayed radio state; entity edits preserve them. See [Ruleset internals](RULESETS.md) for their timing and recipient projection, and for terrain, Position, Walking and movement invariants.

An `Entity` has a tuple of components sorted by explicit component key, with one component per key. It has no unit subclass. `ComponentType(key, value_type, capabilities)` declares an exact payload type and the capabilities it grants while operational. `definition.make(value, integrity=1, max_integrity=1)` checks that type and creates installed hardware. `entity.get_component(definition)` queries installation; `get_operational_component` returns only hardware above zero integrity. Missing components return `None`. Both integrity fields are strict interoperable integers with a positive maximum and an integrity between zero and that maximum.

Use `world.create_entity`, `attach_component`, `replace_component`, `set_integrity` and `remove_component` to produce replacement immutable state. Creation returns `(new_world, entity_id)`; component edits return a new world. Payload replacement preserves condition; `set_integrity` changes condition explicitly. Removal detaches hardware, while zero integrity leaves failed hardware installed. These functions are for scenario setup and trusted transitions. The caller must retain the replacement; they never mutate an existing world or snapshot. Duplicate attachment and edits to absent entities/components are explicit programming errors. Future actions must validate expected unavailability before invoking them.

Payloads may contain `None`, strings, integers, Booleans, finite floats, tuples and frozen dataclass instances recursively. A small structural check rejects mutable or unordered containers, including mutable fields nested in frozen dataclasses. Definitions and helpers use explicit keys and types; the structural check does not discover or load rules. Trusted code must still obey the kernel's no-external-effects contract: these checks cannot protect against deliberately mutating Python internals.

Direct state construction rejects duplicate or unsorted IDs/keys and an allocator that could reuse a present ID. Creation and component edits maintain canonical ordering. Component definitions, capabilities and payload schemas are internal Python contracts, not a serialized player protocol.

## Fixed definitions and capabilities

Construct a frozen `Registry(version, components, actions)` from explicit tuples of trusted definitions. Definitions are sorted by key; duplicate keys and action requirements that no registered component can grant are configuration errors. Registering a definition does not attach a component or grant any entity a capability. There is no runtime plugin installation, automatic discovery or dynamic code loading.

`registry.capabilities(entity)` returns the sorted union granted by operational attached components. Distinct component keys can share a payload type or grant the same capability. Removing or disabling the final provider removes its capability. Affordability and other action-specific preconditions are checked separately; see [Ruleset internals](RULESETS.md#combat) for binary integrity and deferred damage.

`ActionDefinition` declares an exact argument type, required capabilities, a validator and an effect function. Validators receive world, actor and arguments, without RNG; they return `None` or `Rejection(reason)`. Effects receive the same values plus the simulation-controlled RNG and return `ActionEffect(replacement_world, events)` or `Rejection(reason)`. Typed callbacks remain normal Python functions. Validators must check field types/values and action-specific preconditions; argument dataclass annotations alone do not validate their contents. The registry checks the outer argument type and recursive immutability, not a generated schema.

The registry is fixed for a run. Supply its `version` as the kernel's `ruleset_version`; restoring a snapshot requires the same definitions and code. Version strings do not verify code identity. Registries, world state and prepared batches are authoritative internals and must not become controller observations or player APIs.

Rulesets can supply two ordinary pure validation functions to the registry. `validate_world(world)` checks ruleset-specific state invariants during preparation, at transition entry (including empty ticks), and after every successful effect; invalid trusted state raises a programming error. `validate_batch(world, candidates)` sees the same starting data and only individually validated actions, with their original input indices. It returns a tuple of `(index, Rejection)` pairs to refuse conflicting candidates before any effects run. It cannot add, replace, reorder or revive actions; invalid or duplicate rejection indices raise. Both functions default to no additional checks, preserving the illustrative rules' behavior. They are trusted implementation functions, not player hooks or a plugin system.

## Intents, prepared inputs and outcomes

1. An `ActionIntent(actor, action, arguments)` is a proposal. Its envelope uses an integer actor ID and string action key; this is an internal Python record, not a wire decoder or a player authentication boundary.
2. `registry.prepare(starting_world, intents)` validates every proposal against the **same tick-start state**, without consuming randomness, then applies any ruleset batch refusals. It returns one immutable `PreparedTick` containing ordered `ValidatedAction` records or sanitized rejection `ActionOutcome` records. Rejections retain only ordinal, actor/action identifiers and reason, never malformed argument payloads. Boolean/nonpositive/noninteger actor IDs are rejected. Batch decisions are retained in these trusted inputs for replay; manually bypassing preparation is unsupported.
3. Pass that accepted internal batch to the existing kernel: `simulation.step((batch,))`, with `transition=registry.transition`. Raw intents never reach the kernel transition seam. An in-memory batch is bound to its full starting world/tick and registry version; stale or mismatched batches are programmer errors. The [durable journal](PERSISTENCE.md) stores compact entries with starting-state identity and reconstructs that binding against verified replay state, without embedding a full world in each action. No inputs is a valid empty tick; more than one batch is an error.
4. Resolution preserves submission order. Each accepted action rechecks capabilities and preconditions against the state produced by earlier successful actions. An action rejected during preparation stays rejected even if an earlier action would enable it. Successful actions emit an `action_outcome` event followed by their declared effect events; rejected actions emit only their outcome. Outcome fields contain the original input index, actor, action, status and optional reason. The kernel assigns the resulting tick and event index.

This is the minimal ordered-resolution policy for the illustrative actions. The [spatial ruleset](RULESETS.md#grid-and-movement) separately rejects competing moves against tick-start state before this loop; its remaining effects are independent, so submission order grants no movement priority. Neither registry establishes combat initiative or a general fairness policy. The [controller adapter and coordinator](RUNTIME.md) build filtered own-state views from one logical starting tick and bind action actors to deployments before this pipeline. They explicitly support movement, resource, radio and combat action sets; trusted registration alone is insufficient to make another action controller-callable. Multiplayer ownership remains undefined.

Expected reasons include `invalid_actor`, `unknown_action`, `unknown_entity`, `invalid_arguments` and `missing_capability`, plus action-specific validator/effect reasons. A capability grants eligibility, not guaranteed success. A missing component encountered by a trusted state helper remains a programming error; validators/effects must explicitly represent expected unavailability as `Rejection`.

## Failure and randomness

An expected rejection changes neither world state nor RNG position. Each effect receives a temporary RNG; it is committed to the tick's RNG only on success. An effect may compute a provisional replacement or draw randomness and then reject without publishing either. Returned effect worlds are checked against the registered component definitions before acceptance.

Unexpected validator/effect exceptions and invalid trusted effect state propagate. The kernel then discards **the entire tick**, including earlier successful actions and RNG draws. Preparation errors occur before stepping and leave the simulation untouched. Do not catch arbitrary Python exceptions as action rejection: that would conceal broken trusted rules. The existing kernel's immutability, no-external-effects and same-runtime replay limits continue to apply.

## Illustrative definitions and extension

`axium_rules.illustrative` supplies `Label` and `Counter` components plus `rename`, `add_counter` and `remove_counter` actions. Labels and arithmetic demonstrate composition and capability loss; they do not define unit classes, resources or a progression system. Run `uv run --no-sync python examples/entities.py` after syncing the workspace.

The separate `axium_rules.resources` registry composes grid movement and
cameras with typed batteries, cargo, deposits, storage, extraction and base
services. It defines its own tick-start admission for movement, resource
transfers and manufacturing; illustrative submission order is not a general
gameplay priority rule. See [Ruleset internals](RULESETS.md#resources) for accounting,
composition, proximity, contention and deployment contracts.

The `axium_rules.radio` registry adds one transmission allowance alongside
physical admission. Its specialized transition retains send-start
eligibility and advances pending/received messages without a general
scheduler. Its outcomes acknowledge local transmission only; see
[Ruleset internals](RULESETS.md#radio) for delivery, loss and replay semantics.

The `axium_rules.combat` registry admits attacks from tick-start visibility,
range and energy, completes admitted operations, then applies aggregate
damage. Structural failure, finite wreckage, repair and receiver survival
are explicit rules outside the kernel; see [Ruleset internals](RULESETS.md#combat).

To add a definition, write an immutable payload/argument type, declare its component key and capability names, then provide a pure validator and explicit effect function in a fixed registry. The kernel sees only `RulesWorld`, `PreparedTick` and the registry's transition function through its existing generic seam; it has no knowledge of these definitions. Tests add a separate random probe/spawn rule to demonstrate extension, deterministic creation, accepted-input replay and snapshot continuation without engine changes.
