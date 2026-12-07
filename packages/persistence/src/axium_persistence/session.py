"""Trusted tick staging shared by examples and durable sessions, without storage I/O."""

from collections.abc import Callable
from dataclasses import dataclass

from axium_engine import Simulation, Snapshot, TickEvent, TickResult, WorldState
from axium_protocol import Observation
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.combat import WRECKAGE
from axium_rules.controller import (
    bind_actions,
    check_controller_registry,
    controller_capabilities,
    observe,
)
from axium_runtime import Deployment, Diagnostic, ExecutionLimits, Invocation, execute

type Executor = Callable[
    [Deployment, int, Observation, tuple[str, ...], ExecutionLimits], Invocation
]

DEFAULT_LIMITS = ExecutionLimits()


@dataclass(frozen=True)
class Session:
    """Trusted continuation with active instance memories, never player salvage.

    Structural destruction retires the deployment and its active memory.
    Earlier Session checkpoints are trusted debugging/replay artifacts only.
    """

    snapshot: Snapshot[RulesWorld]
    deployments: tuple[Deployment, ...]
    previous_events: tuple[TickEvent, ...] = ()


@dataclass(frozen=True)
class Turn:
    session: Session
    result: TickResult[RulesWorld]
    inputs: PreparedTick
    diagnostics: tuple[tuple[int, Diagnostic], ...]
    invocations: tuple[tuple[int, Invocation], ...] = ()


def advance(
    session: Session,
    registry: Registry,
    limits: ExecutionLimits = DEFAULT_LIMITS,
    *,
    execute_fn: Executor = execute,
    observe_fn: Callable[
        [WorldState[RulesWorld], int, tuple[TickEvent, ...]], Observation
    ] = observe,
) -> Turn:
    """Stage controllers and rules, returning a replacement only on success.

    Every request uses one starting world. Instances run by entity ID; each
    response preserves proposal order. One prepared batch decides movement
    conflicts. A candidate simulation keeps world, RNG, memory and previous
    outcomes together if a trusted rule or projection fails. Controller side
    effects outside these values cannot be rolled back.
    """
    check_controller_registry(registry)
    candidate: Simulation[RulesWorld, PreparedTick] = Simulation.from_snapshot(
        session.snapshot, ruleset_version=registry.version, transition=registry.transition
    )
    registry.check_world(candidate.world.data)
    deployments = tuple(sorted(session.deployments, key=lambda item: item.entity_id))
    if len({item.entity_id for item in deployments}) != len(deployments):
        raise ValueError("only one controller deployment is allowed per entity")
    active = []
    views = []
    for deployment in deployments:
        entity = candidate.world.data.get_entity(deployment.entity_id)
        if entity is None:
            raise ValueError("deployment entity does not exist")
        if entity.get_component(WRECKAGE) is not None:
            continue
        active.append(deployment)
        views.append(
            (
                observe_fn(candidate.world, entity.id, session.previous_events),
                controller_capabilities(entity),
            )
        )
    deployments = tuple(active)
    # Construct all views before invoking any controller or resolving any action.
    invocations = tuple(
        execute_fn(deployment, candidate.world.tick, view, capabilities, limits)
        for deployment, (view, capabilities) in zip(deployments, views, strict=True)
    )
    intents = tuple(
        intent
        for deployment, invocation in zip(deployments, invocations, strict=True)
        for intent in bind_actions(registry, deployment.entity_id, invocation.actions)
    )
    replacements = tuple(invocation.replacement for invocation in invocations)
    diagnostics = tuple(
        (deployment.entity_id, diagnostic)
        for deployment, invocation in zip(deployments, invocations, strict=True)
        for diagnostic in invocation.diagnostics
    )
    inputs = registry.prepare(candidate.world, intents)
    result = candidate.step((inputs,))
    # Damage may retire a deployment after its final admitted operation. No
    # memory or termination feed is projected to another controller. Filtering
    # and next-view validation are part of the same candidate transaction.
    surviving = tuple(
        deployment
        for deployment in replacements
        if (entity := result.world.data.get_entity(deployment.entity_id)) is not None
        and entity.get_component(WRECKAGE) is None
    )
    for deployment in surviving:
        observe_fn(result.world, deployment.entity_id, result.events)
    return Turn(
        Session(candidate.snapshot(), surviving, result.events),
        result,
        inputs,
        diagnostics,
        tuple(
            (deployment.entity_id, invocation)
            for deployment, invocation in zip(deployments, invocations, strict=True)
        ),
    )
