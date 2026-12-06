"""Trusted grid-to-protocol conversion; registration alone never grants access.

These functions run in the authority, never inside a controller. Only movement
has a wire conversion in this increment. New rules need explicit conversions
and observation policy before this adapter can expose them.
"""

from typing import Literal

from axium_engine import TickEvent, WorldState
from axium_protocol import Action, Observation, Outcome
from axium_rules import ActionIntent, Entity, Registry, RulesWorld
from axium_rules.sensors import camera_view
from axium_rules.spatial import CAMERA, POSITION, WALKING, Move


def controller_capabilities(entity: Entity) -> tuple[str, ...]:
    """Explicit public capabilities; arbitrary registry metadata stays trusted."""
    capabilities = []
    if entity.get_component(CAMERA) is not None:
        capabilities.append("grid.camera")
    if entity.get_component(WALKING) is not None:
        capabilities.append("grid.move")
    return tuple(capabilities)


def check_controller_registry(registry: Registry) -> None:
    if (
        tuple(action.key for action in registry.actions) != ("move",)
        or registry.actions[0].arguments_type is not Move
    ):
        raise ValueError("the controller adapter requires a movement-only registry using Move")


def observe(
    world: WorldState[RulesWorld],
    entity_id: int,
    previous_events: tuple[TickEvent, ...] = (),
) -> Observation:
    """Project own state and component-granted vision into fresh JSON values.

    Environmental refusals deliberately conceal whether terrain, occupancy or
    competing proposals caused failure. Indices are local to this controller;
    neither global event nor global action ordinals cross the boundary.
    """
    entity = world.data.get_entity(entity_id)
    if entity is None:
        raise ValueError("deployment entity does not exist")
    position = entity.get_component(POSITION)
    outcomes: list[Outcome] = []
    for event in previous_events:
        if event.tick != world.tick or event.event.kind != "action_outcome":
            continue
        fields = dict(event.event.fields)
        if fields.get("actor") != entity_id:
            continue
        action, status = fields["action"], fields["status"]
        if not isinstance(action, str) or not action or status not in ("applied", "rejected"):
            raise ValueError("invalid trusted action outcome")
        if status == "applied":
            outcomes.append(
                {"index": len(outcomes), "action": action, "status": "applied", "reason": None}
            )
            continue
        raw_reason = fields.get("reason")
        public_reason: Literal["blocked", "invalid_action", "unavailable"]
        if raw_reason in (
            "out_of_bounds",
            "impassable_terrain",
            "occupied",
            "destination_conflict",
        ):
            public_reason = "blocked"
        elif raw_reason in ("unknown_action", "invalid_arguments", "multiple_moves"):
            public_reason = "invalid_action"
        else:
            public_reason = "unavailable"
        outcomes.append(
            {
                "index": len(outcomes),
                "action": action,
                "status": "rejected",
                "reason": public_reason,
            }
        )
    observation: Observation = {
        "position": None if position is None else {"x": position.x, "y": position.y},
        "previous_outcomes": outcomes,
    }
    camera = camera_view(world.data, entity_id)
    if camera is not None:
        observation["camera"] = camera
    return observation


def bind_actions(
    registry: Registry, entity_id: int, proposals: tuple[Action, ...]
) -> tuple[ActionIntent, ...]:
    """Bind validated protocol proposals to their deployment's authoritative ID.

    Structurally valid but unknown actions or invalid movement arguments remain
    proposals: the existing rules pipeline produces their rejected outcomes.
    The fixed action-set guard prevents unknown names from calling a future
    trusted action with None arguments.
    """
    check_controller_registry(registry)
    intents = []
    for proposal in proposals:
        arguments = proposal["arguments"]
        movement = None
        if proposal["action"] == "move" and arguments.keys() == {"dx", "dy"}:
            dx, dy = arguments["dx"], arguments["dy"]
            if type(dx) is int and type(dy) is int:
                movement = Move(dx, dy)
        intents.append(ActionIntent(entity_id, proposal["action"], movement))
    return tuple(intents)
