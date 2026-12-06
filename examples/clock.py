"""Exercise the clock and event stream with an empty world; no gameplay."""

from random import Random

from axium_engine import Event, Simulation, Transition, WorldState


def idle(world: WorldState[None], inputs: tuple[None, ...], rng: Random) -> Transition[None]:
    return Transition(None, (Event("clock_advanced"),))


def main() -> None:
    simulation = Simulation(None, seed=42, ruleset_version="empty-world-v1", transition=idle)
    for result in simulation.run(3):
        for event in result.events:
            print(f"tick={event.tick} index={event.index} kind={event.event.kind}")


if __name__ == "__main__":
    main()
