# Trusted rules

This page is for contributors changing or adding game mechanics. It
describes the machinery every ruleset shares: how the world is
represented, how a piece of hardware and an action are defined, and how
one tick's proposed actions are checked and applied. It ends with the
steps for adding a mechanic.

The code is the package `axium_rules`, under
[`packages/rules/src/axium_rules/`](../packages/rules/src/axium_rules/__init__.py).
What each individual ruleset does (movement, cameras, resources, radio,
combat) is on [Ruleset internals](RULESETS.md). The layer underneath is
the [simulation kernel](KERNEL.md), and
[Architecture](ARCHITECTURE.md) shows how the packages fit together.

"Trusted" means this is Axium's own code, running with the server's
full authority. Nothing here is a player interface. Players write
controllers, which see only an [observation](CONCEPTS.md#controllers)
and can only propose actions; they cannot add or change rules.

## The modules

| Module | Contents |
| --- | --- |
| `state.py` | `RulesWorld`, `Entity`, `Component`, `ComponentType` and the immutability check. |
| `actions.py` | `ActionIntent`, `ActionDefinition`, `Registry`, `PreparedTick` and the outcome types. |
| `illustrative.py` | Two toy components and three toy actions, used on this page and in tests. Not part of the game. |
| `terrain.py`, `spatial.py`, `sensors.py`, `resources.py`, `radio.py`, `messages.py`, `combat.py` | The game's rulesets. See [Ruleset internals](RULESETS.md). |
| `controller.py` | The adapter between world state and the controller protocol. See [Runtime internals](RUNTIME.md). |

The classes named in the first two rows are exported from `axium_rules`
itself. The immutability check, `require_immutable`, is not: import it
from `axium_rules.state`.

## A worked example

This script defines one component and one action, puts them in a
registry, and runs one tick with five proposed actions. It is a cut-down
copy of the counter in
[`illustrative.py`](../packages/rules/src/axium_rules/illustrative.py).

Save it as a file of your own, for example `counter_demo.py`, in the
repository root. The seed 42 is arbitrary; nothing in this example draws
a random number. Entity IDs 1 and 2 are the ones the world allocates,
and 99 is an ID that does not exist.

```python
from dataclasses import dataclass
from random import Random

from axium_engine import Event, Simulation
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    ComponentType,
    Entity,
    Registry,
    Rejection,
    RulesWorld,
)


# 1. Payload and argument types: frozen dataclasses of immutable values.
@dataclass(frozen=True)
class Counter:
    value: int = 0


@dataclass(frozen=True)
class Add:
    amount: int


# 2. The component: a key, its payload type and the capability it grants.
COUNTER = ComponentType("counter", Counter, ("counter.change",))


# 3. The validator: no RNG, returns None to accept or a Rejection.
def validate_add(world: RulesWorld, actor: Entity, args: Add) -> Rejection | None:
    if type(args.amount) is not int:
        return Rejection("invalid_arguments")
    return None


# 4. The effect: returns a replacement world and its events.
def add(world: RulesWorld, actor: Entity, args: Add, rng: Random) -> ActionEffect:
    counter = actor.get_component(COUNTER)
    assert counter is not None
    value = counter.value + args.amount
    return ActionEffect(
        world.replace_component(actor.id, COUNTER.make(Counter(value))),
        (Event("counter_changed", (("entity", actor.id), ("value", value))),),
    )


# 5. The registry: a fixed, versioned set of definitions.
registry = Registry(
    "counter-demo-v1",
    (COUNTER,),
    (ActionDefinition("add_counter", Add, add, ("counter.change",), validate_add),),
)

# 6. A world with one entity that has the component, and one that does not.
world, with_counter = RulesWorld().create_entity((COUNTER.make(Counter()),))
world, bare = world.create_entity()
simulation = Simulation(
    world, seed=42, ruleset_version=registry.version, transition=registry.transition
)

# 7. Prepare the tick's intents against the starting world, then step.
intents = (
    ActionIntent(with_counter, "add_counter", Add(3)),
    ActionIntent(with_counter, "add_counter", Add("three")),
    ActionIntent(bare, "add_counter", Add(1)),
    ActionIntent(99, "add_counter", Add(1)),
    ActionIntent(with_counter, "add_counter", Add(4)),
)
batch = registry.prepare(simulation.world, intents)
result = simulation.step((batch,))

for event in result.events:
    print(event.tick, event.index, event.event.kind, dict(event.event.fields))
print(result.world.data.get_entity(with_counter))
```

After [development setup](DEVELOPMENT.md), run it from the repository
root. It reads and writes no files.

```bash
uv run --no-sync python counter_demo.py
```

It prints one line per event, each with its tick, its index within the
tick, its kind and its fields, and then the first entity:

```text
1 0 action_outcome {'input_index': 0, 'actor': 1, 'action': 'add_counter', 'status': 'applied', 'reason': None}
1 1 counter_changed {'entity': 1, 'value': 3}
1 2 action_outcome {'input_index': 1, 'actor': 1, 'action': 'add_counter', 'status': 'rejected', 'reason': 'invalid_arguments'}
1 3 action_outcome {'input_index': 2, 'actor': 2, 'action': 'add_counter', 'status': 'rejected', 'reason': 'missing_capability'}
1 4 action_outcome {'input_index': 3, 'actor': 99, 'action': 'add_counter', 'status': 'rejected', 'reason': 'unknown_entity'}
1 5 action_outcome {'input_index': 4, 'actor': 1, 'action': 'add_counter', 'status': 'applied', 'reason': None}
1 6 counter_changed {'entity': 1, 'value': 7}
Entity(id=1, components=(Component(key='counter', value=Counter(value=7), integrity=1, max_integrity=1),))
```

Reading the output:

- Every intent gets exactly one `action_outcome`, in the order the
  intents were submitted. An applied action's own events follow its
  outcome.
- The second intent passed the type check (it is an `Add`) and was
  refused by the validator, which looks inside the arguments.
- The third was refused before the validator ran, because entity 2 has
  no component granting `counter.change`.
- The first and fifth both applied, in order, so the counter ends at 7.
- A rejection is an ordinary result. It did not stop the tick or affect
  the other actions.

[`examples/entities.py`](../examples/entities.py) runs the full
illustrative registry in the same way, and shows an action being
rejected because an earlier action in the same tick removed the
component it needed. From the repository root:

```bash
uv run --no-sync python examples/entities.py
```

```text
tick=1 input=0 action=rename status=applied reason=None
tick=1 input=1 action=add_counter status=applied reason=None
tick=1 input=2 action=remove_counter status=applied reason=None
tick=1 input=3 action=add_counter status=rejected reason=missing_capability
entity=1 components=(Component(key='label', value=Label(text='renamed'), integrity=1, max_integrity=1),)
```

The rest of this page explains each part the example used.

## World state

All state is immutable. Every function that "changes" the world returns
a new world, and the caller has to keep the returned value. Nothing
mutates an existing world or a snapshot.

### RulesWorld

| Field | Contents |
| --- | --- |
| `entities` | A tuple of `Entity`, sorted by ID. |
| `next_entity_id` | The next ID to allocate. Starts at 1. |
| `terrain` | A `GridTerrain`, or `None` for worlds without a map such as the example above. See [Grid and movement](RULESETS.md#grid-and-movement). |
| `pending_messages`, `received_messages` | Radio messages in flight, and those delivered on the current tick. See [the transport step](RULESETS.md#the-transport-step) and [how snapshots carry them](RULESETS.md#snapshots-replay-and-persistence). |

Entity creation and component edits leave terrain and messages as they
were.

### Entity IDs

- IDs are positive integers that start at 1 and only increase. Each
  `create_entity` call takes the next one.
- Allocating an ID draws no random number.
- IDs are local to one world history. A snapshot carries the allocator,
  so two worlds resumed from the same snapshot can each allocate the
  same number for different entities. There is no identity that is
  unique across worlds.
- An ID is never given to a second entity. When combat destroys a unit
  its ID stays with the wreckage; see
  [Damage, destruction and delivery order](RULESETS.md#damage-destruction-and-delivery-order).

### Entities and components

An `Entity` is an ID and a tuple of components, sorted by component key,
with at most one component per key. There are no entity subclasses: what
an entity is and can do follows from the components installed on it.
Players know components as [hardware](CONCEPTS.md#your-home-base-and-your-units).

A `Component` has four fields:

| Field | Meaning |
| --- | --- |
| `key` | The component's kind, such as `"counter"` or `"battery"`. |
| `value` | The payload: a frozen dataclass holding the component's data. |
| `integrity`, `max_integrity` | Its condition. Both are integers, with `0 <= integrity <= max_integrity`, `max_integrity >= 1`, and neither above 2^53 - 1. Both default to 1. |

A component is **operational** while its integrity is above zero. One at
zero integrity is still installed and grants nothing.

`ComponentType(key, value_type, capabilities)` defines a kind of
component: its key, the exact Python type of its payload, and the
capability names it grants while operational.

| Call | Result |
| --- | --- |
| `definition.make(value, *, integrity=1, max_integrity=1)` | A `Component`. The two integrity arguments are keyword-only. Raises `TypeError` unless `value` is exactly `value_type`. |
| `entity.get_component(definition)` | The payload if the component is installed, working or not; otherwise `None`. |
| `entity.get_operational_component(definition)` | The payload only if the component is installed and operational; otherwise `None`. |

### Editing a world

These methods of `RulesWorld` are for building scenarios and for use
inside action effects.

| Method | Returns | Notes |
| --- | --- | --- |
| `create_entity(components=())` | `(new_world, entity_id)` | Sorts the components by key. |
| `attach_component(entity_id, component)` | New world | Raises `ValueError` if that key is already attached. |
| `replace_component(entity_id, component)` | New world | Replaces the payload only. Integrity is kept, so updating a balance or a position never repairs hardware. |
| `set_integrity(entity_id, key, integrity)` | New world | Changes condition only. |
| `remove_component(entity_id, key)` | New world | Detaches the hardware. Setting integrity to zero leaves it installed and failed. |
| `get_entity(entity_id)` | `Entity` or `None` | |

Editing an entity or a component that is not there raises `KeyError`.
That is a programming error and not a rejected action. An action that
may find its hardware missing has to check for that in its validator or
effect and return a `Rejection`.

### What a payload may contain

Payloads and action arguments may contain `None`, strings, integers,
Booleans, finite floats, tuples, and frozen dataclass instances made of
the same. `require_immutable` in `state.py` checks this recursively and
refuses lists, dictionaries, sets and non-frozen dataclasses, including
a mutable field nested inside a frozen dataclass.

The check catches accidents. It does not discover or load rules, and it
cannot stop trusted code that sets out to mutate Python internals. Rule
code still has to follow the
[kernel's contract](KERNEL.md#what-the-transition-function-must-do).

Constructing an `Entity` or a `RulesWorld` directly raises if the IDs or
keys are duplicated or out of order, or if `next_entity_id` is not above
every existing ID. The editing methods keep the ordering for you.

Component definitions and payload types are internal Python contracts.
The adapter selects the [public capability names](CONTROLLERS.md#capabilities)
and observation fields that a controller receives. Adding a capability
to the registry alone does not expose it.

## Definitions

### Capabilities

A capability is a name such as `grid.move` that a component grants and
an action requires. `registry.capabilities(entity)` returns the sorted
union of the capabilities granted by the entity's operational
components.

- Two component kinds may share a payload type or grant the same
  capability.
- Removing or disabling the last component that grants a capability
  removes the capability.
- Having a capability makes an entity eligible to try an action. It does
  not mean the action will succeed: whether the entity can afford it,
  and every other precondition, is checked by the action's validator.

### ActionDefinition

| Field | Meaning |
| --- | --- |
| `key` | The action's name, such as `"move"`. |
| `arguments_type` | The exact type the arguments must have. Use `type(None)` for an action with no arguments. |
| `apply` | The effect: `(world, actor, arguments, rng)` returning `ActionEffect(world, events)` or `Rejection(reason)`. |
| `required_capabilities` | Capability names the actor must have. Defaults to none. |
| `validate` | The validator: `(world, actor, arguments)` returning `None` to accept or `Rejection(reason)`. It gets no random number generator. Defaults to accepting. |

The registry checks only that the arguments are of `arguments_type` and
immutable. It does not generate a schema from the dataclass's
annotations, so `Add("three")` passes that check. The validator has to
check the type and range of each field, and any precondition specific to
the action.

### Registry

`Registry(version, components, actions)` is a frozen set of definitions
for one ruleset.

- It sorts components and actions by key. A duplicate key, or an action
  that requires a capability no registered component grants, raises
  `ValueError` when the registry is built.
- Registering a definition installs nothing. No entity gets a component
  or a capability until one is attached to it.
- The definitions are written out explicitly in code. There is no plugin
  loading, discovery or installation at run time.
- A registry is fixed for a run. Pass its `version` to the kernel as
  `ruleset_version` and its `transition` method as the transition
  function, as the example does. Resuming a snapshot needs a registry
  with the same definitions and code; the version string is a label and
  does not prove the code is the same.

Registries, world state and prepared batches are internal. None of them
may appear in a controller's observation or a player API.

### Checks a ruleset can add

A registry takes two optional functions for rules that concern the whole
world or the whole batch. Both default to doing nothing. Both are
trusted code written with the ruleset; they are not hooks for players.

| Argument | Signature | When it runs | What it may do |
| --- | --- | --- | --- |
| `validate_world` | `(world) -> None` | During preparation, at the start of every transition including a tick with no actions, and after every successful effect. | Raise if the world breaks one of the ruleset's invariants. That is a programming error, never a rejection. |
| `validate_batch` | `(world, candidates) -> tuple of (index, Rejection)` | Once during preparation, after each intent has been validated alone. It sees the starting world and only the intents that passed, each with its original index. | Reject candidates that conflict with one another. It cannot add, replace, reorder or revive an action. Naming an index that is not a passing candidate raises. |

The game's rulesets use `validate_batch` for rules such as "two units
may not move into the same cell"; see
[Movement admission](RULESETS.md#movement-admission) and
[Batch admission](RULESETS.md#batch-admission).

## How a tick is resolved

1. **Intents.** The caller builds one `ActionIntent(actor, action,
   arguments)` for each proposed action. `actor` is an entity ID and
   `action` is an action key. An intent is a proposal held in a Python
   object. It is not a wire format, and it says nothing about who is
   allowed to act for that entity; the
   [controller adapter](RUNTIME.md#how-a-tick-runs-controllers) settles
   that before intents are built.
2. **Preparation.** `registry.prepare(starting_world, intents)` checks
   every intent against the same starting world, draws no random
   numbers, and then applies `validate_batch`. It returns one immutable
   `PreparedTick` holding, for each intent in order, either a
   `ValidatedAction` or a rejected `ActionOutcome`.
3. **Stepping.** The caller passes that batch to the kernel as the
   tick's only input: `simulation.step((batch,))`. Raw intents never
   reach the kernel. A step with no input is a valid empty tick, and
   more than one batch raises.
4. **Resolution.** `registry.transition` goes through the entries in
   submission order. Each accepted action is validated again, this time
   against the world as earlier actions in the tick have left it, and
   then its effect runs.

Points to know about each stage:

- **Preparation is final for rejections.** An intent rejected during
  preparation stays rejected, even if an earlier action in the same
  tick would have made it valid.
- **Acceptance is not final.** An intent accepted during preparation can
  still be rejected during resolution if an earlier action changed what
  it depends on. The `entities.py` output above shows this.
- **A rejected entry keeps little.** It records the intent's position,
  the actor and action if they were well formed, and the reason. The
  arguments are dropped.
- **A batch belongs to one world.** A `PreparedTick` records its
  starting `WorldState` and the registry version, and `transition`
  raises `ValueError` if either does not match. Preparing against one
  world and stepping another is a programming error, as is building a
  `PreparedTick` by hand to skip preparation. Batch rejections are kept
  in the `PreparedTick`, so replaying a recorded batch needs no second
  judgment.
- **Stored batches are compact.** The durable journal does not store the
  starting world inside each batch. It stores the starting tick and a
  hash, and rebuilds the binding during recovery; see
  [Persistence internals](PERSISTENCE.md#authoritative-state-and-controller-continuation).

### Outcomes

Every intent produces one `action_outcome` event. An applied action's
outcome is followed by the events its effect returned; a rejected one
has only the outcome. The kernel assigns the tick and the event index.

| Field | Contents |
| --- | --- |
| `input_index` | The intent's position in the submitted tuple. |
| `actor` | The entity ID, or `None` if it was not a positive integer. |
| `action` | The action key, or `None` if it was not a string. |
| `status` | `applied` or `rejected`. |
| `reason` | `None` when applied; otherwise the reason. |

The registry itself produces these reasons, checked in this order:

| Reason | Cause |
| --- | --- |
| `invalid_actor` | The actor is not a positive integer. A Boolean counts as invalid. |
| `unknown_action` | The action is not a string, or no such action is registered. |
| `unknown_entity` | No entity has that ID. |
| `invalid_arguments` | The arguments are not exactly `arguments_type`, or contain something mutable. |
| `missing_capability` | The actor lacks a required capability. |

Any other reason comes from an action's validator or effect, or from a
ruleset's `validate_batch`. Each ruleset's reasons are listed on
[Ruleset internals](RULESETS.md).

These are internal reasons. A controller is shown one of three public
reasons in their place; the table is under
[Outcome projection](RUNTIME.md#outcome-projection).

### What submission order decides

For the illustrative actions, order is the whole policy: actions apply
in the order submitted, each seeing the results of the ones before.

The game's rulesets do not rely on that. They use `validate_batch` to
refuse conflicting actions against the starting world before any effect
runs, which leaves the surviving effects independent of one another.
Order then decides only the order of events and which ID a manufactured
unit receives. It gives no unit priority over another. The combat
ruleset also overrides the second validation for attacks and repairs so
that they are judged against the starting world; see
[Admission and internal rejection reasons](RULESETS.md#admission-and-internal-rejection-reasons).

No ruleset defines initiative or a general fairness policy.

### Who may act

The rules have no idea of ownership. An intent names an actor, and the
rules check that the actor exists and has the capability.

Binding a controller to its own entity is done by `bind_actions` in the
adapter, which stamps every action from a deployment with that
deployment's entity ID. Which entities belong to the player is tracked
by the server. `Player.owned` in `axium_server.player` starts with the
initial deployments (the base and starting worker) and includes units
manufactured at home, even before they have a controller. `Player.targets`
checks ownership, visibility, condition and distance to determine
[where the player may deploy](PLAYER.md#where-you-can-deploy).
Ownership among several players is not designed; see
[What exists today](STATUS.md).

## Failure and randomness

There are two kinds of failure, and they are handled differently.

**An expected rejection** is a `Rejection` returned by the registry, a
validator, an effect or `validate_batch`.

- It changes neither the world nor the position in the random sequence.
- Each effect is given a temporary copy of the random number generator.
  The copy becomes the tick's generator only if the effect succeeds. An
  effect may draw numbers or build a provisional world and then return a
  `Rejection`, and neither is kept.
- The other actions in the tick carry on.

**An unexpected error** is an exception raised by a validator, an effect
or `validate_world`, or an effect returning a world that fails the
registry's checks.

- The exception propagates out of the kernel's `step`, and the kernel
  discards the whole tick: the earlier successful actions, their events
  and their random draws are all dropped.
- An exception during `prepare` happens before the step and leaves the
  simulation untouched.
- Do not catch arbitrary exceptions and turn them into rejections. That
  would hide a bug in trusted code behind a normal-looking outcome.

After every successful effect the registry checks that each component in
the returned world belongs to a registered definition and has that
definition's payload type, and then runs `validate_world`.

The kernel's limits still apply: state must be immutable, rule code must
have no outside effects, and replay is promised only for the same Python
and the same code. See
[Simulation kernel](KERNEL.md#limits-of-snapshots-and-replay).

## The rulesets built on this

Each ruleset is a registry built by a `make_registry()` function. The
four game rulesets form a chain: each includes the components and
actions of the one before it. The starter world runs `combat-v1`.

| Version | Module | Registry class | Adds | Detail |
| --- | --- | --- | --- | --- |
| `illustrative-v1` | `illustrative.py` | `Registry` | `Label` and `Counter` components; `rename`, `add_counter` and `remove_counter` actions. For examples and tests only. | This page |
| `grid-v3` | `spatial.py` | `Registry` | Terrain, position, walking, cameras; `move`. | [Grid and movement](RULESETS.md#grid-and-movement), [Cameras](RULESETS.md#cameras) |
| `resource-v1` | `resources.py` | `Registry` | Batteries, cargo, deposits, storage, charging, manufacturing. | [Resources](RULESETS.md#resources) |
| `radio-v1` | `radio.py` | `RadioRegistry` | Radios and `transmit`. Overrides `prepare` to check first that the world's stored messages belong to the right tick, and `transition` to make the same check and add a message transport step after the actions resolve. | [Radio](RULESETS.md#radio) |
| `combat-v1` | `combat.py` | `CombatRegistry` | Weapons, structure, protection, recovery, repair, wreckage. Overrides `transition` again to apply damage and destruction last. | [Combat](RULESETS.md#combat) |

`RadioRegistry` and `CombatRegistry` are subclasses of `Registry`. They
show the second way a ruleset can extend the machinery: by wrapping
`transition` to add a fixed step before or after the ordinary
resolution. Use that only when a rule cannot be expressed as an action,
a validator or a batch check.

The illustrative registry is separate from the other four. Its labels
and counters demonstrate composition and the loss of a capability. They
define no unit classes, resources or progression.

## Extending the rules

Adding a mechanic means adding components, actions or both to a
registry. The kernel needs no change: it sees only `RulesWorld`,
`PreparedTick` and the registry's `transition`.

Within the rules package:

1. **Write the payload and argument types** as frozen dataclasses of
   immutable values. Validate field types and ranges in `__post_init__`
   for payloads, as the resource components do, so that an impossible
   state cannot be constructed.
2. **Declare each component** as a `ComponentType` with a key and the
   capability names it grants.
3. **Write a validator** for each action. It must check every argument
   field's type and value and every precondition, using
   `get_operational_component` for hardware the action needs. Return a
   `Rejection` with a specific reason for each case a player could
   cause.
4. **Write the effect.** It returns an `ActionEffect` with the new world
   and events that say what happened. Take randomness only from the
   `rng` argument.
5. **Add the definitions to a registry's `make_registry()`**, either an
   existing ruleset or a new one built on it with its own version
   string.
6. **Add `validate_world` or `validate_batch` rules** if the mechanic
   has invariants across entities or needs conflicts between actions
   refused. Decide every conflict against the starting world, and refuse
   all the contenders, so that submission order never picks a winner.
7. **Add tests** under `packages/rules/tests/`. Existing files to copy
   from: `test_illustrative.py` for a single definition,
   `test_batch_validation.py` for the two ruleset checks, and
   `test_replay.py`, which defines a small component and action of its
   own and checks that recorded inputs replay to the same state, IDs and
   random numbers, that a snapshot can be continued, and that a late
   error rolls the whole tick back.

A definition in a registry is not yet usable in a served world.
Controllers cannot call the action, a world holding the component
cannot be stored, and worlds created before the edit refuse to open.
[Add a game mechanic](DEVELOPMENT.md#add-a-game-mechanic) is the
checklist for everything outside this package: the controller adapter,
the protocol, the stored format, the starter world, the tests at those
layers, the documentation and the checks to run before review.
