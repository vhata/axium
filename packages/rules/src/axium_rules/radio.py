"""Direct addressed radio alongside the existing physical resource rules.

Local acceptance never reveals whether a recipient exists or can receive.
An admitted send uses tick-start positions and hardware, enters the pending
cohort when the action commits, and reaches the next committed tick's inbox.
This small transport transition has no routing, retries or scheduler hooks.
"""

from collections import Counter
from dataclasses import dataclass, replace
from random import Random

from axium_engine import Event, Transition, WorldState
from axium_protocol import MAX_SAFE_INTEGER, ProtocolError, decode_json, encode_radio_payload
from axium_rules import (
    ActionDefinition,
    ActionEffect,
    ActionIntent,
    ComponentType,
    Entity,
    PreparedTick,
    Registry,
    Rejection,
    RulesWorld,
    ValidatedAction,
)
from axium_rules.messages import RadioMessage
from axium_rules.resources import _resource_conflicts
from axium_rules.resources import make_registry as make_resource_registry
from axium_rules.spatial import POSITION


@dataclass(frozen=True)
class Radio:
    """A transmitter/receiver with an inclusive Chebyshev range in cells."""

    range: int

    def __post_init__(self) -> None:
        if type(self.range) is not int:
            raise TypeError("radio range must be an integer")
        if not 1 <= self.range <= MAX_SAFE_INTEGER:
            raise ValueError("radio range must be positive and JSON interoperable")


@dataclass(frozen=True)
class Transmit:
    recipient: int
    payload_json: str


RADIO = ComponentType("radio", Radio, ("radio.transmit",))


def _validate_transmit(world: RulesWorld, actor: Entity, args: Transmit) -> Rejection | None:
    # Never consult the recipient here. Even an unusable address consumes the
    # same transmitter allowance; admission cannot be used as an existence probe.
    if type(args.recipient) is not int or not 1 <= args.recipient <= MAX_SAFE_INTEGER:
        return Rejection("invalid_arguments")
    if type(args.payload_json) is not str:
        return Rejection("invalid_arguments")
    try:
        if encode_radio_payload(decode_json(args.payload_json)) != args.payload_json:
            return Rejection("invalid_arguments")
    except ProtocolError:
        return Rejection("invalid_arguments")
    if actor.get_component(POSITION) is None:
        return Rejection("missing_position")
    return None


def _transmit(world: RulesWorld, actor: Entity, args: Transmit, rng: Random) -> ActionEffect:
    # The transport commits the envelope after ordinary action resolution, using
    # the starting world. This action acknowledges only local submission.
    return ActionEffect(world)


def _radio_conflicts(
    world: RulesWorld, candidates: tuple[ValidatedAction, ...]
) -> tuple[tuple[int, Rejection], ...]:
    physical = tuple(entry for entry in candidates if entry.intent.action != "transmit")
    transmissions = tuple(entry for entry in candidates if entry.intent.action == "transmit")
    rejections = list(_resource_conflicts(world, physical))
    counts = Counter(entry.intent.actor for entry in transmissions)
    rejections.extend(
        (entry.index, Rejection("multiple_transmissions"))
        for entry in transmissions
        if counts[entry.intent.actor] > 1
    )
    return tuple(sorted(rejections))


def _can_deliver(world: RulesWorld, sender_id: int, recipient_id: int) -> bool:
    """Trusted send-time geometry; never a player-facing connectivity query."""
    sender, recipient = world.get_entity(sender_id), world.get_entity(recipient_id)
    if sender is None or recipient is None or sender_id == recipient_id:
        return False
    sender_radio, recipient_radio = (
        sender.get_operational_component(RADIO),
        recipient.get_operational_component(RADIO),
    )
    sender_position = sender.get_component(POSITION)
    recipient_position = recipient.get_component(POSITION)
    if (
        sender_radio is None
        or recipient_radio is None
        or sender_position is None
        or recipient_position is None
    ):
        return False
    distance = max(
        abs(sender_position.x - recipient_position.x),
        abs(sender_position.y - recipient_position.y),
    )
    return distance <= min(sender_radio.range, recipient_radio.range)


def _check_message_ticks(world: WorldState[RulesWorld]) -> None:
    if any(message.delivery_tick != world.tick + 1 for message in world.data.pending_messages):
        raise ValueError("pending messages must be due at the next committed tick")
    if any(message.delivery_tick != world.tick for message in world.data.received_messages):
        raise ValueError("received messages must belong to the current committed tick")


class RadioRegistry(Registry):
    """The resource registry with one explicit, fixed-latency transport step."""

    def prepare(
        self, start: WorldState[RulesWorld], intents: tuple[ActionIntent, ...]
    ) -> PreparedTick:
        _check_message_ticks(start)
        return super().prepare(start, intents)

    def transition(
        self, world: WorldState[RulesWorld], inputs: tuple[PreparedTick, ...], rng: Random
    ) -> Transition[RulesWorld]:
        _check_message_ticks(world)
        resolved = super().transition(world, inputs, rng)
        applied_indices = {
            dict(event.fields)["input_index"]
            for event in resolved.events
            if event.kind == "action_outcome"
            and dict(event.fields).get("action") == "transmit"
            and dict(event.fields).get("status") == "applied"
        }
        pending = []
        for batch in inputs:
            for entry in batch.entries:
                if not isinstance(entry, ValidatedAction) or entry.index not in applied_indices:
                    continue
                intent = entry.intent
                args = intent.arguments
                assert intent.action == "transmit" and isinstance(args, Transmit)
                if _can_deliver(world.data, intent.actor, args.recipient):
                    pending.append(
                        RadioMessage(
                            intent.actor,
                            args.recipient,
                            world.tick,
                            world.tick + 2,
                            args.payload_json,
                        )
                    )
        delivered = world.data.pending_messages
        updated = replace(
            resolved.data, pending_messages=tuple(pending), received_messages=delivered
        )
        self.check_world(updated)
        delivery_events = tuple(
            Event(
                "radio_delivered",
                (
                    ("sender", message.sender),
                    ("recipient", message.recipient),
                    ("sent_tick", message.sent_tick),
                ),
            )
            for message in delivered
        )
        return Transition(updated, (*resolved.events, *delivery_events))


def make_registry() -> RadioRegistry:
    """Keep resource-v1 intact while composing radio-v1's separate allowance."""
    resources = make_resource_registry()
    return RadioRegistry(
        "radio-v1",
        (*resources.components, RADIO),
        (
            *resources.actions,
            ActionDefinition(
                "transmit", Transmit, _transmit, ("radio.transmit",), _validate_transmit
            ),
        ),
        validate_world=resources.validate_world,
        validate_batch=_radio_conflicts,
    )
