"""Render a seeded world and trusted scripted intents, not a player controller."""

from axium_engine import Simulation
from axium_rules import ActionIntent, RulesWorld
from axium_rules.spatial import POSITION, WALKING, Move, Position, Walking, make_registry
from axium_rules.terrain import generate_terrain

TERRAIN_SEED = 7
SIMULATION_SEED = 11


def render(world: RulesWorld) -> str:
    """Developer view of the complete authoritative world, without filtering."""
    terrain = world.terrain
    assert terrain is not None
    occupants = {
        (position.x, position.y): str(entity.id)
        for entity in world.entities
        if (position := entity.get_component(POSITION)) is not None
    }
    rows = ["  " + "".join(str(x) for x in range(terrain.size))]
    for y in range(terrain.size):
        cells = "".join(
            occupants.get((x, y), "." if terrain.is_traversable(x, y) else "#")
            for x in range(terrain.size)
        )
        rows.append(f"{y} {cells}")
    return "\n".join(rows)


def main() -> None:
    world = RulesWorld(terrain=generate_terrain(7, seed=TERRAIN_SEED, obstacle_percent=25))
    # These cells are traversable for this versioned, fixed-seed scenario.
    for position in (Position(2, 2), Position(2, 4), Position(4, 4), Position(0, 0)):
        world, _ = world.create_entity((POSITION.make(position), WALKING.make(Walking())))
    registry = make_registry()
    registry.check_world(world)
    simulation = Simulation(
        world,
        seed=SIMULATION_SEED,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    scripts = (
        # Obstacle, two independent moves, and a boundary rejection.
        ((1, Move(1, 0)), (2, Move(0, -1)), (3, Move(-1, 0)), (4, Move(0, -1))),
        # Actors 2 and 3 compete for one empty destination; neither wins.
        ((1, Move(0, 1)), (2, Move(0, 1)), (3, Move(-1, 0))),
        # Actors 1 and 2 attempt a swap; actor 3 moves independently.
        ((1, Move(0, 1)), (2, Move(0, -1)), (3, Move(0, 1))),
        # Actor 2 vacates a cell, but actor 1 cannot enter it this tick.
        ((2, Move(0, 1)), (1, Move(0, 1)), (3, Move(-1, 0))),
        # The previously occupied cell is available on the next tick.
        ((1, Move(0, 1)), (2, Move(-1, 0)), (3, Move(0, -1))),
    )
    print(f"grid-demo-v1; terrain_seed={TERRAIN_SEED}; simulation_seed={SIMULATION_SEED}")
    print("Legend: . traversable, # impassable, 1–4 entity IDs")
    print(f"\nTick 0\n{render(simulation.world.data)}")
    for script in scripts:
        intents = tuple(ActionIntent(actor, "move", movement) for actor, movement in script)
        result = simulation.step((registry.prepare(simulation.world, intents),))
        print(f"\nTick {result.world.tick}\n{render(result.world.data)}")
        for event in result.events:
            if event.event.kind == "action_outcome":
                fields = dict(event.event.fields)
                print(
                    f"  input={fields['input_index']} actor={fields['actor']} "
                    f"status={fields['status']} reason={fields['reason']}"
                )


if __name__ == "__main__":
    main()
