# Trusted rules — increment 0.2

`axium_rules` depends on `axium_engine` and holds authoritative entity/component state. These are game implementation interfaces, not player/controller APIs. All rule code is trusted; none of this permits arbitrary player-authored rule execution.

## State and identities

`RulesWorld` contains an entity tuple sorted by integer ID and the next ID to allocate. IDs start at 1, increase monotonically on explicit `create_entity` calls and are local to that world history. They consume no RNG draws. A snapshot carries the allocator alongside entities; independent worlds/forks can allocate the same numbers. Global identities and entity deletion are not defined here.

An `Entity` has a tuple of components sorted by explicit component key, with one component per key. It has no unit subclass. `ComponentType(key, value_type, capabilities)` declares an exact payload type and the capabilities its presence grants. `definition.make(value)` checks that type and creates a component value; `entity.get_component(definition)` provides a typed query. Missing components return `None`.

Use `world.create_entity`, `attach_component`, `replace_component` and `remove_component` to produce replacement immutable state. Creation returns `(new_world, entity_id)`; component edits return a new world. These functions are for scenario setup and trusted transitions. The caller must retain the replacement; they never mutate an existing world or snapshot. Duplicate attachment and edits to absent entities/components are explicit programming errors. Future actions must validate expected unavailability before invoking them.

Payloads may contain immutable scalars (including finite floats), tuples and frozen dataclass instances recursively. A small structural check rejects mutable or unordered containers, including mutable fields nested in frozen dataclasses. Definitions and helpers use explicit keys and types; the structural check does not discover or load rules. Trusted code must still obey the kernel's no-external-effects contract: these checks cannot protect against deliberately mutating Python internals.

Direct state construction rejects duplicate or unsorted IDs/keys and an allocator that could reuse a present ID. Creation and component edits maintain canonical ordering. Component definitions, capabilities and payload schemas are internal Python contracts, not a serialized player protocol.
