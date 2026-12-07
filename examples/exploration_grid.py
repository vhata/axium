"""Small matched headless comparison, not a laboratory or player telemetry UI.

Run: uv run --no-sync python -m examples.exploration_grid
"""

import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from axium_engine import Simulation, WorldState
from axium_protocol import Observation, VisibleCell, decode_json
from axium_rules import Component, PreparedTick, Registry, RulesWorld
from axium_rules.controller import observe
from axium_rules.spatial import CAMERA, POSITION, WALKING, Camera, Position, Walking, make_registry
from axium_rules.terrain import GridTerrain, generate_terrain
from axium_runtime import Deployment, Software
from examples.controller_grid import Session, advance, replay
from examples.grid import render

SCENARIO = "camera-exploration-v2"
SEEDS = (0, 1, 2)
TICKS = 64
SIMULATION_SEED = 11
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))


@dataclass(frozen=True)
class Trial:
    session: Session
    viewed_world: WorldState[RulesWorld]
    last_view: Observation
    visited: frozenset[Position]
    reachable: int
    failed_moves: int
    observed_cells: int


def make_session(seed: int, controller: str, *, camera: bool) -> tuple[Session, Registry]:
    terrain = generate_terrain(9, seed=seed, obstacle_percent=25)
    spawn = next(
        Position(x, y)
        for y in range(terrain.size)
        for x in range(terrain.size)
        if terrain.is_traversable(x, y)
    )
    components: tuple[Component, ...] = (POSITION.make(spawn), WALKING.make(Walking()))
    if camera:
        components += (CAMERA.make(Camera(2)),)
    world, entity_id = RulesWorld(terrain=terrain).create_entity(components)
    registry = make_registry()
    registry.check_world(world)
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world,
        seed=SIMULATION_SEED,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    script = Path(__file__).parent / "controllers" / f"{controller}.py"
    software = Software(
        controller,
        "5" if controller == "wander" else "4",
        (sys.executable, "-I", "-S", str(script.resolve())),
    )
    return Session(simulation.snapshot(), (Deployment(entity_id, software),)), registry


def reachable_cells(terrain: GridTerrain, origin: Position) -> int:
    """Host-only metric denominator. Never supplied to player software."""
    pending = deque([origin])
    seen = {origin}
    while pending:
        cell = pending.popleft()
        for dx, dy in DIRECTIONS:
            neighbor = Position(cell.x + dx, cell.y + dy)
            if (
                neighbor not in seen
                and terrain.contains(neighbor.x, neighbor.y)
                and terrain.is_traversable(neighbor.x, neighbor.y)
            ):
                seen.add(neighbor)
                pending.append(neighbor)
    return len(seen)


def run_trial(seed: int, controller: str, *, camera: bool, ticks: int = TICKS) -> Trial:
    if ticks < 1:
        raise ValueError("comparison needs at least one invocation")
    session, registry = make_session(seed, controller, camera=camera)
    start = session.snapshot
    terrain = start.world.data.terrain
    origin = start.world.data.entities[0].get_component(POSITION)
    assert terrain is not None and origin is not None
    visited = {origin}
    observed: set[tuple[int, int]] = set()
    failed = 0
    records = []
    for _ in range(ticks):
        viewed_world = session.snapshot.world
        last_view = observe(viewed_world, 1, session.previous_events)
        cells = last_view["camera"]["cells"] if "camera" in last_view else []
        for cell in cells:
            observed.add((cell["position"]["x"], cell["position"]["y"]))
        turn = advance(session, registry)
        if any(diagnostic.code != "controller_message" for _, diagnostic in turn.diagnostics):
            raise ValueError(f"controller execution failed: {turn.diagnostics!r}")
        session = turn.session
        records.append((turn.inputs, turn.result))
        position = session.snapshot.world.data.entities[0].get_component(POSITION)
        assert position is not None
        visited.add(position)
        outcomes = observe(session.snapshot.world, 1, session.previous_events)["previous_outcomes"]
        failed += sum(
            item["action"] == "move" and item["status"] == "rejected" for item in outcomes
        )
    if replay(start, registry, tuple(records)) != session.snapshot:
        raise ValueError("accepted-input replay changed final world or RNG")
    return Trial(
        session,
        viewed_world,
        last_view,
        frozenset(visited),
        reachable_cells(terrain, origin),
        failed,
        len(observed),
    )


def remembered_cells(trial: Trial) -> list[VisibleCell]:
    memory = decode_json(trial.session.deployments[0].memory_json)
    if not isinstance(memory, dict) or "cells" not in memory:
        return []
    cells = memory["cells"]
    assert isinstance(cells, list)
    result: list[VisibleCell] = []
    for cell in cells:
        assert isinstance(cell, dict)
        position, traversable = cell["position"], cell["traversable"]
        assert isinstance(position, dict) and type(traversable) is bool
        x, y = position["x"], position["y"]
        assert type(x) is int and type(y) is int
        result.append({"position": {"x": x, "y": y}, "traversable": traversable})
    return result


def render_knowledge(cells: list[VisibleCell], view: Observation) -> str:
    """Render only supplied knowledge, deriving extents without a world argument."""
    known = {
        (cell["position"]["x"], cell["position"]["y"]): "." if cell["traversable"] else "#"
        for cell in cells
    }
    position = view["position"]
    if position is not None:
        known[position["x"], position["y"]] = "@"
    if not known:
        return "(no known cells)"
    min_x, max_x = min(x for x, _ in known), max(x for x, _ in known)
    min_y, max_y = min(y for _, y in known), max(y for _, y in known)
    return f"extent x={min_x}..{max_x}, y={min_y}..{max_y}\n" + "\n".join(
        "".join(known.get((x, y), "?") for x in range(min_x, max_x + 1))
        for y in range(min_y, max_y + 1)
    )


def main() -> None:
    print(f"{SCENARIO}; grid-v3; protocol=5; simulation_seed={SIMULATION_SEED}")
    print(f"terrain_seeds={SEEDS}; size=9; obstacles=25%; ticks={TICKS}; camera_range=2")
    print("wander=5; explore=4; memory_schema=1; one run per seed/arm, nine runs total")
    print("Matched terrain, spawn and tick budget; camera presence/software vary as labeled.")
    print("Host-only coverage = unique visited / reachable floor; observed counts delivered cells.")
    print("seed software camera visited/reachable coverage failed_moves observed_cells")
    example: Trial | None = None
    for seed in SEEDS:
        for controller, camera in (("wander", False), ("explore", False), ("explore", True)):
            trial = run_trial(seed, controller, camera=camera)
            print(
                f"{seed:4} {controller:8} {str(camera):6} "
                f"{len(trial.visited):2}/{trial.reachable:<2} "
                f"{len(trial.visited) / trial.reachable:7.1%} "
                f"{trial.failed_moves:12} {trial.observed_cells:14}"
            )
            if seed == SEEDS[0] and controller == "explore" and camera:
                example = trial
    assert example is not None
    print(f"\nSeed 0 explorer maps at delivered starting tick {example.viewed_world.tick}:")
    print("DEVELOPER authoritative map (never sent to controller):")
    print(render(example.viewed_world.data))
    print("CONTROLLER currently visible terrain: . floor, # wall, ? unknown, @ self")
    print(render_knowledge(example.last_view["camera"]["cells"], example.last_view))
    print("CONTROLLER remembered terrain after that invocation (own memory only):")
    print(render_knowledge(remembered_cells(example), example.last_view))
    print("\nAll runs replayed without controllers; world, events and RNG match.")
    print("Small synthetic hardware/software comparison; gameplay balance remains untested.")


if __name__ == "__main__":
    main()
