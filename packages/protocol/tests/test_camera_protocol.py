"""Version 5 sensory DTO validation without rules or engine types."""

from copy import deepcopy
from typing import cast

import pytest

from axium_protocol import (
    ProtocolError,
    Request,
    decode_request,
    encode_request,
    validate_request,
    validate_response,
)


def request() -> Request:
    return {
        "protocol_version": 5,
        "tick": 0,
        "entity_id": 1,
        "observation": {
            "position": {"x": 0, "y": 0},
            "previous_outcomes": [],
            "camera": {
                "range": 1,
                "cells": [
                    {"position": {"x": 0, "y": 0}, "traversable": True},
                    {"position": {"x": 1, "y": 0}, "traversable": True},
                    {"position": {"x": 0, "y": 1}, "traversable": False},
                ],
                "entities": [{"entity_id": 2, "position": {"x": 1, "y": 0}}],
            },
        },
        "capabilities": ["grid.camera"],
        "memory": None,
    }


def test_roundtrip_and_old_or_future_versions_rejected() -> None:
    assert decode_request(encode_request(request())) == request()
    for version in (1, 2, 3, 4, 6):
        incoming = request()
        incoming["protocol_version"] = version
        with pytest.raises(ProtocolError, match="Unsupported"):
            validate_request(incoming)
        with pytest.raises(ProtocolError, match="Unsupported"):
            validate_response({"protocol_version": version, "actions": [], "memory": None})


@pytest.mark.parametrize(
    "field,value",
    [
        ("range", 0),
        ("range", True),
        ("range", 1.5),
        ("range", -1),
        ("size", 7),
        ("registry", {}),
        ("cells", []),
        ("entities", {}),
        ("cells", [{"position": {"x": 0, "y": 0}, "traversable": 1}]),
    ],
)
def test_malformed_camera_fields(field: str, value: object) -> None:
    incoming = request()
    camera = cast(dict[str, object], incoming["observation"]["camera"])
    camera[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)


def test_camera_requires_hardware_and_position() -> None:
    for field, value in (
        ("capabilities", []),
        (
            "observation",
            {
                "position": None,
                "previous_outcomes": [],
                "camera": request()["observation"]["camera"],
            },
        ),
    ):
        incoming = cast(dict[str, object], request())
        incoming[field] = value
        with pytest.raises(ProtocolError):
            validate_request(incoming)
    missing = request()
    del missing["observation"]["camera"]
    with pytest.raises(ProtocolError):
        validate_request(missing)


def test_cells_require_unique_ordered_in_range_coordinates() -> None:
    for position in ({"x": -1, "y": 0}, {"x": 2, "y": 0}, {"x": True, "y": 0}):
        incoming = request()
        cast(dict[str, object], incoming["observation"]["camera"]["cells"][1])["position"] = (
            position
        )
        with pytest.raises(ProtocolError):
            validate_request(incoming)
    for modification in ("duplicate", "reverse", "extra"):
        incoming = request()
        cells = incoming["observation"]["camera"]["cells"]
        if modification == "duplicate":
            cells.append(deepcopy(cells[0]))
        elif modification == "reverse":
            cells.reverse()
        else:
            cast(dict[str, object], cells[0])["components"] = []
        with pytest.raises(ProtocolError):
            validate_request(incoming)


@pytest.mark.parametrize(
    "entity",
    [
        {"entity_id": 1, "position": {"x": 1, "y": 0}},
        {"entity_id": True, "position": {"x": 1, "y": 0}},
        {"entity_id": 2, "position": {"x": 0, "y": 1}},
        {"entity_id": 2, "position": {"x": 1, "y": 1}},
        {"entity_id": 2, "position": {"x": 1, "y": 0}, "components": []},
    ],
)
def test_entities_cannot_have_private_fields_or_invalid_positions(entity: object) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["camera"])["entities"] = [entity]
    with pytest.raises(ProtocolError):
        validate_request(incoming)


def test_duplicate_entities_rejected() -> None:
    incoming = request()
    entities = incoming["observation"]["camera"]["entities"]
    entities.append(deepcopy(entities[0]))
    with pytest.raises(ProtocolError):
        validate_request(incoming)


def test_nonblocking_services_and_colocation_are_observable_without_quantities() -> None:
    incoming = request()
    incoming["observation"]["camera"]["entities"] = [
        {
            "entity_id": 2,
            "position": {"x": 0, "y": 0},
            "blocking": False,
            "services": ["charging", "manufacturing", "storage"],
        },
        {"entity_id": 3, "position": {"x": 0, "y": 0}, "blocking": False, "services": ["deposit"]},
    ]
    assert decode_request(encode_request(incoming)) == incoming


@pytest.mark.parametrize(
    "field,value",
    [
        ("blocking", True),
        ("blocking", 0),
        ("blocking", None),
        ("services", []),
        ("services", ["storage", "deposit"]),
        ("services", ["deposit", "deposit"]),
        ("services", ["battery"]),
        ("services", [{"deposit": 10}]),
        ("amount", 99),
        ("cargo", {"amount": 4, "capacity": 4}),
    ],
)
def test_camera_metadata_never_contains_quantities_or_arbitrary_components(
    field: str, value: object
) -> None:
    incoming = request()
    cast(dict[str, object], incoming["observation"]["camera"]["entities"][0])[field] = value
    with pytest.raises(ProtocolError):
        validate_request(incoming)
