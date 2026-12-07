"""Protocol-v3 own resources and hardware-gated local contact records."""

from copy import deepcopy
from typing import cast

import pytest

from axium_protocol import (
    ProtocolError,
    Request,
    decode_request,
    encode_request,
    validate_request,
)


def request() -> Request:
    return {
        "protocol_version": 3,
        "tick": 0,
        "entity_id": 1,
        "observation": {
            "position": {"x": 2, "y": 2},
            "previous_outcomes": [],
            "battery": {"charge": 0, "capacity": 24},
            "cargo": {"amount": 1, "capacity": 4},
            "nearby": [
                {"entity_id": 2, "position": {"x": 2, "y": 2}, "deposit": {"amount": 3}},
                {
                    "entity_id": 3,
                    "position": {"x": 2, "y": 3},
                    "storage": {"amount": 5, "capacity": 20},
                    "charger": {"rate": 8},
                },
            ],
        },
        "capabilities": ["resource.charge", "resource.deliver", "resource.extract"],
        "memory": None,
    }


def test_local_contact_and_empty_battery_roundtrip() -> None:
    incoming = request()
    assert decode_request(encode_request(incoming)) == incoming
    # Own storage is self-state even without camera or manufacturing hardware.
    incoming["observation"]["storage"] = {"amount": 3, "capacity": 10}
    incoming["observation"]["nearby"] = []
    assert decode_request(encode_request(incoming)) == incoming


@pytest.mark.parametrize(
    ("field", "state"),
    [
        ("battery", {"charge": -1, "capacity": 24}),
        ("battery", {"charge": 25, "capacity": 24}),
        ("battery", {"charge": True, "capacity": 24}),
        ("battery", {"charge": 1, "capacity": 0}),
        ("battery", {"charge": 1, "capacity": 24.0}),
        ("battery", {"charge": 1, "capacity": 24, "source": 2}),
        ("cargo", {"amount": -1, "capacity": 4}),
        ("cargo", {"amount": 5, "capacity": 4}),
        ("storage", {"amount": 1, "capacity": True}),
        ("storage", {"amount": 2, "capacity": 1}),
        ("storage", {"amount": 0, "capacity": 0}),
    ],
)
def test_invalid_own_resource_state(field: str, state: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"])[field] = state
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize(
    "capability,field", [("resource.charge", "battery"), ("resource.deliver", "cargo")]
)
def test_own_resource_fields_match_hardware(capability: str, field: str) -> None:
    incoming = request()
    incoming["capabilities"].remove(capability)
    with pytest.raises(ProtocolError):
        validate_request(incoming)
    incoming = request()
    del cast(dict[str, object], incoming["observation"])[field]
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize(
    "capability,field",
    [("resource.extract", None), ("resource.deliver", "cargo"), ("resource.charge", "battery")],
)
def test_local_contacts_require_matching_hardware(capability: str, field: str | None) -> None:
    incoming = request()
    incoming["capabilities"].remove(capability)
    if field is not None:
        del cast(dict[str, object], incoming["observation"])[field]
    with pytest.raises(ProtocolError, match="corresponding hardware"):
        validate_request(incoming)


@pytest.mark.parametrize("position", [{"x": 2, "y": 4}, {"x": 3, "y": 3}, {"x": -1, "y": 2}])
def test_local_contacts_do_not_allow_remote_or_diagonal_quantities(position: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["nearby"][0])["position"] = position
    with pytest.raises(ProtocolError, match="distance"):
        validate_request(incoming)
    incoming = request()
    incoming["observation"]["position"] = None
    with pytest.raises(ProtocolError, match="position"):
        validate_request(incoming)


@pytest.mark.parametrize("mutation", ["empty", "self", "duplicate", "unordered", "extra"])
def test_contacts_have_only_unique_sorted_accessible_entries(mutation: str) -> None:
    incoming = request()
    nearby = incoming["observation"]["nearby"]
    if mutation == "empty":
        del nearby[0]["deposit"]
    elif mutation == "self":
        nearby[0]["entity_id"] = 1
    elif mutation == "duplicate":
        nearby.append(deepcopy(nearby[0]))
    elif mutation == "unordered":
        nearby.reverse()
    else:
        cast(dict[str, object], nearby[0])["components"] = []
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize(
    "field,state",
    [
        ("deposit", {"amount": -1}),
        ("deposit", {"amount": True}),
        ("deposit", {"amount": 1, "capacity": 3}),
        ("storage", {"amount": 2, "capacity": 1}),
        ("charger", {"rate": 0}),
        ("charger", {"rate": True}),
        ("charger", {"rate": 1, "reserve": 999}),
    ],
)
def test_local_quantities_are_strict(field: str, state: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["nearby"][0])[field] = state
    with pytest.raises(ProtocolError):
        validate_request(incoming)
