"""Demonstrate trusted entity/component/action contracts; not a player controller."""

from axium_engine import Simulation
from axium_rules import ActionIntent, RulesWorld
from axium_rules.illustrative import COUNTER, LABEL, Add, Counter, Label, Rename, make_registry


def main() -> None:
    registry = make_registry()
    world, entity_id = RulesWorld().create_entity(
        (LABEL.make(Label("original")), COUNTER.make(Counter()))
    )
    simulation = Simulation(
        world, seed=42, ruleset_version=registry.version, transition=registry.transition
    )
    intents = (
        ActionIntent(entity_id, "rename", Rename("renamed")),
        ActionIntent(entity_id, "add_counter", Add(3)),
        ActionIntent(entity_id, "remove_counter"),
        ActionIntent(entity_id, "add_counter", Add(1)),
    )
    batch = registry.prepare(simulation.world, intents)
    result = simulation.step((batch,))
    for event in result.events:
        if event.event.kind == "action_outcome":
            fields = dict(event.event.fields)
            print(
                f"tick={event.tick} input={fields['input_index']} action={fields['action']} "
                f"status={fields['status']} reason={fields['reason']}"
            )
    for entity in result.world.data.entities:
        print(f"entity={entity.id} components={entity.components}")


if __name__ == "__main__":
    main()
