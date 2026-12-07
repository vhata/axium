"""Protocol-v5 hardware observations contain only explicit gameplay data."""

from copy import deepcopy
from typing import cast

import pytest

from axium_protocol import (
    MAX_SAFE_INTEGER,
    PROTOCOL_VERSION,
    ComponentCondition,
    ProtocolError,
    Request,
    decode_request,
    encode_request,
    validate_request,
)


def condition(key: str, integrity: int = 1, maximum: int = 1) -> ComponentCondition:
    return {
        "component": key,
        "integrity": integrity,
        "maximum": maximum,
        "functional": integrity > 0,
    }


def request() -> Request:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "tick": 4,
        "entity_id": 1,
        "observation": {
            "position": {"x": 0, "y": 0},
            "previous_outcomes": [],
            "hardware": [
                condition("camera"),
                condition("radio", 0),
                condition("recovery"),
                condition("repair"),
                condition("walking", 0),
                condition("weapon", 2, 3),
            ],
            "weapon": {"range": 2, "damage": 1, "energy_cost": 2},
            "camera": {
                "range": 2,
                "cells": [
                    {"position": {"x": 0, "y": 0}, "traversable": True},
                    {"position": {"x": 1, "y": 0}, "traversable": True},
                ],
                "entities": [
                    {
                        "entity_id": 2,
                        "position": {"x": 1, "y": 0},
                        "services": ["repair"],
                        "hardware": [condition("camera", 0), condition("structure", 2, 3)],
                    }
                ],
            },
            "nearby": [
                {"entity_id": 2, "position": {"x": 1, "y": 0}, "recovery": {"amount": 4}},
                {
                    "entity_id": 3,
                    "position": {"x": 0, "y": 0},
                    "repair": {"hardware": [condition("walking", 0)]},
                },
            ],
        },
        "capabilities": ["combat.attack", "combat.recover", "combat.repair", "grid.camera"],
        "memory": {"last_radio_report": {"observed_tick": 1}},
    }


def test_damaged_hardware_and_local_interactions_roundtrip() -> None:
    incoming = request()
    assert decode_request(encode_request(incoming)) == incoming
    # Installed radios and locomotion remain inspectable when nonfunctional,
    # without a radio view or an operational movement capability.
    assert "radio" not in incoming["observation"]
    assert "grid.move" not in incoming["capabilities"]
    incoming["observation"]["weapon"]["energy_cost"] = 1
    incoming["observation"]["nearby"][0]["recovery"]["amount"] = 0
    assert validate_request(incoming) == incoming


@pytest.mark.parametrize("field", ["hardware", "nearby"])
def test_optional_damage_fields_can_be_omitted(field: str) -> None:
    incoming = request()
    del cast(dict[str, object], incoming["observation"])[field]
    assert validate_request(incoming) == incoming


def hardware(incoming: Request, location: str) -> list[ComponentCondition]:
    if location == "own":
        return incoming["observation"]["hardware"]
    if location == "camera":
        return incoming["observation"]["camera"]["entities"][0]["hardware"]
    return incoming["observation"]["nearby"][1]["repair"]["hardware"]


@pytest.mark.parametrize("location", ["own", "camera", "repair"])
@pytest.mark.parametrize(
    "field,value",
    [
        ("component", "private-memory"),
        ("component", []),
        ("integrity", -1),
        ("integrity", True),
        ("integrity", 1.0),
        ("integrity", MAX_SAFE_INTEGER + 1),
        ("maximum", 0),
        ("maximum", True),
        ("maximum", MAX_SAFE_INTEGER + 1),
        ("functional", 1),
        ("functional", None),
        ("memory", {"secret": "private"}),
        ("software", "/host/controller.py"),
    ],
)
def test_component_conditions_reject_malformed_or_private_data(
    location: str, field: str, value: object
) -> None:
    incoming = request()
    cast(dict[str, object], hardware(incoming, location)[0])[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize("location", ["own", "camera", "repair"])
def test_hardware_bounds_and_binary_threshold_are_consistent(location: str) -> None:
    incoming = request()
    hardware(incoming, location)[0]["integrity"] = 4
    with pytest.raises(ProtocolError, match="exceeds maximum"):
        validate_request(incoming)
    incoming = request()
    entry = hardware(incoming, location)[0]
    entry["functional"] = not entry["functional"]
    with pytest.raises(ProtocolError, match="match component integrity"):
        validate_request(incoming)


@pytest.mark.parametrize("location", ["own", "camera", "repair"])
@pytest.mark.parametrize("mutation", ["duplicate", "unsorted"])
def test_hardware_lists_are_unique_and_sorted(location: str, mutation: str) -> None:
    incoming = request()
    entries = hardware(incoming, location)
    if mutation == "duplicate":
        entries.append(deepcopy(entries[0]))
    else:
        entries.append(condition("weapon"))
        entries.reverse()
    with pytest.raises(ProtocolError, match="unique and sorted"):
        validate_request(incoming)


@pytest.mark.parametrize("location", ["camera", "repair"])
@pytest.mark.parametrize("key", ["battery", "cargo", "storage", "protection", "recovery"])
def test_other_entities_only_expose_identifiable_outer_hardware(location: str, key: str) -> None:
    incoming = request()
    hardware(incoming, location)[:] = [condition(key)]
    with pytest.raises(ProtocolError, match="unknown or private"):
        validate_request(incoming)


@pytest.mark.parametrize("mutation", ["disabled_capability", "missing_capability"])
def test_own_operational_capabilities_match_supplied_conditions(mutation: str) -> None:
    incoming = request()
    if mutation == "disabled_capability":
        incoming["capabilities"].append("grid.move")
    else:
        incoming["capabilities"].remove("combat.recover")
    with pytest.raises(ProtocolError, match="operational capability"):
        validate_request(incoming)


@pytest.mark.parametrize(
    "field,value",
    [
        ("range", 0),
        ("range", True),
        ("range", MAX_SAFE_INTEGER + 1),
        ("damage", 0),
        ("damage", False),
        ("damage", 1.5),
        ("energy_cost", -1),
        ("energy_cost", 0),
        ("energy_cost", True),
        ("energy_cost", MAX_SAFE_INTEGER + 1),
        ("target", 2),
    ],
)
def test_weapon_metadata_is_bounded_and_contains_no_target_state(field: str, value: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["weapon"])[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)


@pytest.mark.parametrize("mutation", ["no_metadata", "no_capability"])
def test_weapon_metadata_matches_attack_capability(mutation: str) -> None:
    incoming = request()
    del incoming["observation"]["hardware"]
    if mutation == "no_metadata":
        del incoming["observation"]["weapon"]
    else:
        incoming["capabilities"].remove("combat.attack")
    with pytest.raises(ProtocolError, match="attack capability"):
        validate_request(incoming)


@pytest.mark.parametrize("capability", ["combat.recover", "combat.repair"])
def test_contacts_require_their_interaction_hardware(capability: str) -> None:
    incoming = request()
    del incoming["observation"]["hardware"]
    incoming["capabilities"].remove(capability)
    with pytest.raises(ProtocolError, match="corresponding hardware"):
        validate_request(incoming)


@pytest.mark.parametrize("amount", [-1, True, 0.5, MAX_SAFE_INTEGER + 1])
def test_recovery_amount_is_finite_integral_matter(amount: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["nearby"][0]["recovery"])["amount"] = amount
    with pytest.raises(ProtocolError):
        validate_request(incoming)


def test_recovery_does_not_expose_remote_resources_or_software() -> None:
    incoming = request()
    incoming["observation"]["nearby"][0]["position"]["x"] = 2
    with pytest.raises(ProtocolError, match="interaction distance"):
        validate_request(incoming)
    incoming = request()
    cast(dict[str, object], incoming["observation"]["nearby"][0]["recovery"])["software"] = {}
    with pytest.raises(ProtocolError, match="unknown fields"):
        validate_request(incoming)


def test_damage_diagnostics_cannot_be_smuggled_into_action_outcomes() -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"])["previous_outcomes"] = [
        {"index": 0, "action": "attack", "status": "applied", "reason": None, "destroyed": 2}
    ]
    with pytest.raises(ProtocolError, match="unknown fields"):
        validate_request(incoming)
