"""Trusted local coordinator; controllers receive only filtered protocol data.

Run with ``uv run --no-sync python -m examples.controller_grid``. The terminal
render is a developer view of authoritative state, never a controller input.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

from axium_engine import Simulation, Snapshot, TickEvent, TickResult
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.controller import bind_actions, check_controller_registry, observe
from axium_rules.spatial import POSITION, WALKING, Position, Walking, make_registry
from axium_rules.terrain import generate_terrain
from axium_runtime import Deployment, Diagnostic, ExecutionLimits, Software, execute
from examples.grid import render

DEFAULT_LIMITS = ExecutionLimits()


@dataclass(frozen=True)
class Session:
    """Trusted in-memory continuation, including each instance's local memory."""

    snapshot: Snapshot[RulesWorld]
    deployments: tuple[Deployment, ...]
    previous_events: tuple[TickEvent, ...] = ()


@dataclass(frozen=True)
class Turn:
    session: Session
    result: TickResult[RulesWorld]
    inputs: PreparedTick
    diagnostics: tuple[tuple[int, Diagnostic], ...]


def advance(session: Session, registry: Registry, limits: ExecutionLimits = DEFAULT_LIMITS) -> Turn:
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
    views = []
    for deployment in deployments:
        entity = candidate.world.data.get_entity(deployment.entity_id)
        if entity is None:
            raise ValueError("deployment entity does not exist")
        views.append(
            (
                observe(candidate.world, entity.id, session.previous_events),
                registry.capabilities(entity),
            )
        )
    # Construct all views before invoking any controller or resolving any action.
    invocations = tuple(
        execute(deployment, candidate.world.tick, view, capabilities, limits)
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
    # Verify the next projections before publishing any of the staged values.
    for deployment in replacements:
        observe(result.world, deployment.entity_id, result.events)
    return Turn(
        Session(candidate.snapshot(), replacements, result.events), result, inputs, diagnostics
    )


def make_session() -> tuple[Session, Registry]:
    registry = make_registry()
    world = RulesWorld(terrain=generate_terrain(7, seed=7, obstacle_percent=25))
    for position in (Position(2, 2), Position(2, 4)):
        world, _ = world.create_entity((POSITION.make(position), WALKING.make(Walking())))
    registry.check_world(world)
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world, seed=11, ruleset_version=registry.version, transition=registry.transition
    )
    script = Path(__file__).parent / "controllers" / "wander.py"
    software = Software("wander", "1", (sys.executable, "-I", "-S", str(script.resolve())))
    return Session(
        simulation.snapshot(), (Deployment(1, software), Deployment(2, software))
    ), registry


def main() -> None:
    session, registry = make_session()
    print("controller-grid-v1; rules=grid-v1; terrain_seed=7; simulation_seed=11; wander=1")
    print("Developer view: . traversable, # impassable, digits entity IDs")
    print(f"\nTick 0\n{render(session.snapshot.world.data)}")
    for _ in range(12):
        turn = advance(session, registry)
        session = turn.session
        print(f"\nTick {session.snapshot.world.tick}\n{render(session.snapshot.world.data)}")
        for deployment in session.deployments:
            view = observe(session.snapshot.world, deployment.entity_id, session.previous_events)
            print(f"  entity={deployment.entity_id} outcomes={view['previous_outcomes']}")
            print(f"    memory={deployment.memory_json}")
        for entity_id, diagnostic in turn.diagnostics:
            # repr avoids interpreting controller diagnostic escape sequences.
            print(f"  entity={entity_id} {diagnostic.code}: {diagnostic.message!r}")


if __name__ == "__main__":
    main()
