"""Immutable radio transport envelopes; these remain authoritative state.

The public adapter exposes only envelopes received by its bound entity.
Payloads are canonical JSON text so checkpoints cannot share mutable data
between independently executing controllers.
"""

from dataclasses import dataclass

from axium_protocol import MAX_SAFE_INTEGER, decode_json, encode_radio_payload


@dataclass(frozen=True)
class RadioMessage:
    sender: int
    recipient: int
    sent_tick: int
    delivery_tick: int
    payload_json: str

    def __post_init__(self) -> None:
        for name, identity in (("sender", self.sender), ("recipient", self.recipient)):
            if type(identity) is not int or not 1 <= identity <= MAX_SAFE_INTEGER:
                raise ValueError(f"message {name} must be a positive interoperable integer")
        if self.sender == self.recipient:
            raise ValueError("radio envelopes require distinct sender and recipient")
        if type(self.sent_tick) is not int or self.sent_tick < 0:
            raise ValueError("message sent_tick must be a nonnegative integer")
        if type(self.delivery_tick) is not int or self.delivery_tick != self.sent_tick + 2:
            raise ValueError("message delivery_tick must be two ticks after sent_tick")
        if type(self.payload_json) is not str:
            raise TypeError("message payload must be canonical JSON text")
        if encode_radio_payload(decode_json(self.payload_json)) != self.payload_json:
            raise ValueError("message payload must be canonical JSON text")


def check_messages(messages: tuple[RadioMessage, ...]) -> None:
    """Each transport cohort contains at most one transmission per sender."""
    if type(messages) is not tuple or any(
        type(message) is not RadioMessage for message in messages
    ):
        raise TypeError("radio messages must be a tuple of RadioMessage values")
    if len({message.sender for message in messages}) != len(messages):
        raise ValueError("duplicate radio message sender in one delivery cohort")
    if len({message.delivery_tick for message in messages}) > 1:
        raise ValueError("radio messages must belong to one delivery cohort")
