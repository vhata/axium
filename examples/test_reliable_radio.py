"""Player software under real radio loss and failed subprocess invocations."""

import pytest

from axium_rules.spatial import POSITION, Position
from examples.communication_grid import BASE_ID, EXPEDITION_ID, memory
from examples.controllers.reliable_report import JsonValue, decide
from examples.reliable_radio import REPORT_ID, run


def test_expired_ack_and_lost_retry_lead_to_one_count_and_two_acks() -> None:
    turns = run()
    assert turns == run()
    assert [
        (tick, actor, diagnostic.code)
        for tick, turn in enumerate(turns)
        for actor, diagnostic in turn.diagnostics
    ] == [(4, EXPEDITION_ID, "crashed")]
    assert [
        (tick, actor, action["arguments"]["payload"])
        for tick, turn in enumerate(turns)
        for actor, invocation in turn.invocations
        for action in invocation.actions
        if action["action"] == "transmit"
    ] == [
        (0, EXPEDITION_ID, {"kind": "departure", "id": REPORT_ID}),
        (2, BASE_ID, {"kind": "ack", "id": REPORT_ID}),
        (5, EXPEDITION_ID, {"kind": "departure", "id": REPORT_ID}),
        (9, EXPEDITION_ID, {"kind": "departure", "id": REPORT_ID}),
        (11, BASE_ID, {"kind": "ack", "id": REPORT_ID}),
    ]
    # The first ACK expires during the crash. The next transmission is
    # accepted four cells from home (range three) and never reaches the base.
    worlds = [turn.session.snapshot.world.data for turn in turns]
    assert worlds[3].received_messages[0].recipient == EXPEDITION_ID
    assert not worlds[4].received_messages
    assert memory(turns[3].session, EXPEDITION_ID) == memory(turns[4].session, EXPEDITION_ID)
    unit = worlds[4].get_entity(EXPEDITION_ID)
    assert unit and unit.get_component(POSITION) == Position(5, 7)
    assert [
        fields["status"]
        for event in turns[5].result.events
        if event.event.kind == "action_outcome"
        and (fields := dict(event.event.fields))["action"] == "transmit"
    ] == ["applied"]
    assert not worlds[5].pending_messages and not worlds[6].received_messages
    assert [memory(turn.session, BASE_ID)["departures"] for turn in turns] == [0] * 2 + [1] * 14
    assert [memory(turn.session, EXPEDITION_ID)["status"] for turn in turns] == ["waiting"] * 13 + [
        "confirmed"
    ] * 3


@pytest.mark.parametrize(
    ("expedition_failure", "base_failure", "sends", "status"),
    [(None, None, 1, "confirmed"), (4, 11, 3, "unconfirmed")],
)
def test_stop_at_first_ack_or_at_retry_limit(
    expedition_failure: int | None, base_failure: int | None, sends: int, status: str
) -> None:
    turns = run(expedition_failure=expedition_failure, base_failure=base_failure)
    assert [
        (actor, tick, diagnostic.code)
        for tick, turn in enumerate(turns)
        for actor, diagnostic in turn.diagnostics
    ] == [
        (actor, tick, "crashed")
        for actor, tick in ((EXPEDITION_ID, expedition_failure), (BASE_ID, base_failure))
        if tick is not None
    ]
    for turn in turns[-3:]:
        expedition = memory(turn.session, EXPEDITION_ID)
        assert expedition["status"] == status
        assert expedition["sends"] == sends
        assert memory(turn.session, BASE_ID)["departures"] == 1


def test_ignore_unrelated_messages_even_at_deadline() -> None:
    request: dict[str, JsonValue] = {
        "protocol_version": 5,
        "tick": 4,
        "capabilities": ["radio.transmit"],
        "observation": {
            "radio": {
                "messages": [
                    {"sender": 99, "payload": {"kind": "ack", "id": REPORT_ID}},
                    {"sender": BASE_ID, "payload": {"kind": "ack", "id": "other"}},
                ]
            }
        },
        "memory": {
            "role": "expedition",
            "peer": BASE_ID,
            "report_id": REPORT_ID,
            "status": "waiting",
            "sends": 1,
            "due": 4,
        },
    }
    response = decide(request)
    assert response["actions"] == [
        {
            "action": "transmit",
            "arguments": {"recipient": BASE_ID, "payload": {"kind": "departure", "id": REPORT_ID}},
        }
    ]
