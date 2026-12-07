"""Trusted local coordinator; controllers receive only filtered protocol data.

Run with ``uv run --no-sync python -m examples.controller_grid``. The terminal
render is a developer view of authoritative state, never a controller input.
"""

import sys
from dataclasses import dataclass, replace
from pathlib import Path

from axium_engine import Simulation, Snapshot, TickEvent, TickResult
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.combat import WRECKAGE
from axium_rules.controller import (
    bind_actions,
    check_controller_registry,
    controller_capabilities,
    observe,
)
from axium_rules.spatial import POSITION, WALKING, Position, Walking, make_registry
from axium_rules.terrain import generate_terrain
from axium_runtime import Deployment, Diagnostic, ExecutionLimits, Software, execute
from examples.grid import render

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
                observe(candidate.world, entity.id, session.previous_events),
                controller_capabilities(entity),
            )
        )
    deployments = tuple(active)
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
        observe(result.world, deployment.entity_id, result.events)
    return Turn(
        Session(candidate.snapshot(), surviving, result.events), result, inputs, diagnostics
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
    software = Software("wander", "5", (sys.executable, "-I", "-S", str(script.resolve())))
    return Session(
        simulation.snapshot(), (Deployment(1, software), Deployment(2, software))
    ), registry


def replay(
    start: Snapshot[RulesWorld],
    registry: Registry,
    records: tuple[tuple[PreparedTick, TickResult[RulesWorld]], ...],
) -> Snapshot[RulesWorld]:
    """Verify authoritative state and events without executing any controllers."""
    simulation = Simulation.from_snapshot(
        start, ruleset_version=registry.version, transition=registry.transition
    )
    for inputs, expected in records:
        if simulation.step((inputs,)) != expected:
            raise ValueError("recorded results do not match accepted-input replay")
    return simulation.snapshot()


def main() -> None:
    session, registry = make_session()
    initial = session.snapshot
    records = []
    wander = session.deployments[0].software
    failure = Software(
        "intentional-failure", "1", (sys.executable, "-I", "-S", "-c", "raise SystemExit(3)")
    )
    print(
        "controller-grid-v3; rules=grid-v3; protocol=5; "
        "terrain_seed=7; simulation_seed=11; wander=5"
    )
    print("Developer view: . traversable, # impassable, digits entity IDs")
    print(f"\nTick 0\n{render(session.snapshot.world.data)}")
    for tick in range(12):
        if tick == 4:
            print("\nDeploy intentional-failure version 1 to entity 1 for one invocation.")
            session = replace(
                session,
                deployments=(
                    replace(session.deployments[0], software=failure),
                    session.deployments[1],
                ),
            )
        before_memory = session.deployments[0].memory_json
        turn = advance(session, registry)
        records.append((turn.inputs, turn.result))
        session = turn.session
        print(f"\nTick {session.snapshot.world.tick}\n{render(session.snapshot.world.data)}")
        for deployment in session.deployments:
            view = observe(session.snapshot.world, deployment.entity_id, session.previous_events)
            print(f"  entity={deployment.entity_id} outcomes={view['previous_outcomes']}")
            print(f"    memory={deployment.memory_json}")
        for entity_id, diagnostic in turn.diagnostics:
            # repr avoids interpreting controller diagnostic escape sequences.
            print(f"  entity={entity_id} {diagnostic.code}: {diagnostic.message!r}")
        if tick == 4:
            retained = session.deployments[0].memory_json == before_memory
            print(f"  Failed instance memory retained: {retained}; world tick committed.")
            # A trusted local redeployment explicitly retains the old memory.
            session = replace(
                session,
                deployments=(
                    replace(session.deployments[0], software=wander),
                    session.deployments[1],
                ),
            )
    if replay(initial, registry, tuple(records)) != session.snapshot:
        raise ValueError("replay did not reproduce the final world and RNG")
    print("\nReplayed 12 ticks from recorded accepted inputs without executing controllers.")
    print(
        "World state, events and RNG match; controller memory and diagnostics are separate records."
    )


if __name__ == "__main__":
    main()
