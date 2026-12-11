# Combat increment spec

This page is the implementation contract written on December 6, 2026,
before the combat increment (increment 0.8: damage, weapons, wreckage,
recovery and repair) was built. It is a project record for maintainers
and reviewers, kept to show what was planned. It is written in the
future tense and addresses the people who were about to build it.

The rules as built are described in [Damage and repair](../COMBAT.md)
for players and in [Ruleset internals](../RULESETS.md#combat) for
contributors. Where this page and those pages differ, those pages are
right. Notes in italics that begin "As built" were added later and are
not a complete comparison. The [development history](../DEVELOPMENT_HISTORY.md)
describes the change that implemented this plan, and the
[combat encounter experiment record](../records/experiments/COMBAT_ENCOUNTER.md)
holds the results of its example program.

Terms: D066 and D067 are rows in the [decision log](../DECISIONS.md), a
Session is the complete state after a tick (world, controller memories
and the previous tick's events), and "the coordinator" is the trusted
code that runs controllers and commits each tick. Game terms are defined
in [How Axium works](../CONCEPTS.md#terms).

## The plan as written

This is the narrow implementation plan for damage, combat and recovery.
The accepted directions D066 and D067 constrain it; they do not require
hardware inventories, computation budgets or recovered-code execution.
The implemented contract and validation will be recorded in COMBAT.md.

*As built: the contract is in [Ruleset internals](../RULESETS.md#combat),
the player's rules are in [Damage and repair](../COMBAT.md) and the
validation is in the
[combat encounter experiment record](../records/experiments/COMBAT_ENCOUNTER.md).*

## Component condition

Components retain their installed payload and an integer integrity and
maximum. Defaults are one; integrity above zero is operational. Payload
updates preserve condition. Explicit repair changes integrity; removing a
component detaches it, while zero integrity leaves failed hardware installed.
An optional Structure component makes structural destruction meaningful;
entities do not acquire mandatory hit points or alive/defeated states.

Only a fixed public set of hardware is initially targetable: locomotion,
camera, radio, weapon and structure. Own observations report known
installed component conditions; current camera observations identify the
public targetable hardware of visible entities. Private components, enemy
memory, software and host information remain outside the interface.

*As built: the movement hardware in that set is the component named
`walking`. The plan's word "locomotion" is not a component name.*

## Combat admission and resolution

One Weapon component supplies explicit Chebyshev range, integer damage and
energy cost. Attack requires an operational camera, weapon and battery,
enough energy, and a currently visible, identifiable target component.
Attack is a physical operation under the existing allowance. One radio
transmission may accompany it. Target failures have coarse outcomes.

All admission uses shared tick-start state. Existing movement and resource
reservations remain in force. Admitted operations complete before aggregate
damage is applied, including attacks by entities damaged during the tick
and final radio transmissions. Attacks are not invalidated by subsequent
movement. Repair completes before new damage. Competing and mutual damage
sum without submission-order initiative. Unexpected errors preserve the
whole previous tick, including RNG, transport and controller memory.

A Protection component explicitly makes the designated central base
immune to attacks. Service hardware alone grants no protection. Scenarios
can omit protection for optional vulnerability.

## Destruction, transport and recovery

Structural failure replaces the original active composition with positioned
nonblocking wreckage at the same identity. The ID is never allocated again.
Remaining cargo, storage and deposit matter becomes finite recoverable
matter; battery energy dissipates explicitly. No material is minted from
hardware. Wreckage does not execute software or receive messages.

The coordinator removes destroyed deployments from active Sessions and
discards their active private memory. Earlier trusted checkpoints remain
debug evidence, not player salvage. Missing deployments must not prevent
subsequent ticks. Radio failure alone never terminates software.

Send eligibility uses operational endpoints and geometry at tick start.
Emitted messages survive sender loss. Delivery additionally requires a
surviving positioned receiver with operational radio after damage; no
range recheck or remote failure notification is added.

A Recovery component and operational cargo permit bounded nearby transfer
from wreckage. Shared requests reserve starting matter and cargo capacity;
repeated recovery cannot duplicate resources. A stationary Repair service
with storage spends one matter per restored integrity point on permitted
own or adjacent hardware. Repair is also a physical operation. General
dismantling, transplantation, capture and research stay deferred.

## Protocol and player demonstration

Protocol 5 deliberately rejects older versions. Public capabilities and
camera/radio/resource views follow operational hardware. Own condition
records distinguish installed from functional hardware. Camera hardware
records use the fixed public target set; local recovery and repair
contacts disclose only information authorized by those interactions.

Standalone controllers use observations and private memory for avoidance,
incapacitation, destruction, collection and fallback. A fixed deposit
encounter compares policies under matched conditions; additional small
scenarios exercise capability loss, structural destruction and recovery.
The host reports material, energy, damage and mission outcomes without
declaring a universal victor. It labels authoritative diagnostics separately
from delivered reports and retained player records.

## Verification

Focused tests cover integrity, capability/view filtering, hidden-target
noninterference, mutual attacks, existing admission guarantees, protection,
material/energy accounting, repair, transport and deployment lifecycle.
Accepted-input replay, snapshot continuation and whole-tick failure probes
cover the combined rules. Full repository gates and independent reviews
are required before the single milestone PR is ready for user review.

*As built: the work merged as
[PR #8](https://github.com/vhata/axium/pull/8).*
