"""A matched, executable resource expedition with explicit local deployment.

Run ``uv run --no-sync python -m examples.resource_grid``. This trusted host
owns scenario setup, metrics and rendering; subprocesses receive only v3
observations and their separate memory. It is not a fleet laboratory.
"""

import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from axium_engine import Simulation, WorldState
from axium_protocol import Observation, VisibleCell, decode_json, encode_json
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.controller import observe
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    FABRICATOR,
    STORAGE,
    UNIT_BATTERY_CAPACITY,
    Charger,
    Deposit,
    Fabricator,
    Storage,
    make_registry,
    worker_components,
)
from axium_rules.spatial import CAMERA, NONBLOCKING, POSITION, Camera, Nonblocking, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from examples.controller_grid import Session, Turn, advance, replay
from examples.exploration_grid import render_knowledge

SCENARIO = "resource-expedition-v1"
SIMULATION_SEED = 11
TICKS = 100
BASE_ID = 1
WORKER_ID = 2
BASE_POSITION = Position(1, 7)
DEPOSIT_POSITION = Position(12, 7)
INITIAL_MATTER = 30
SIZE = 15
type Policy = Literal["safe", "reckless"]


@dataclass(frozen=True)
class Metrics:
    """Developer accounting; none of these aggregate values enters a request."""

    matter_delivered: int
    energy_consumed: int
    successful_returns: int
    failed_actions: int
    stranded_units: int
    manufactured_units: int
    child_actions: int


@dataclass(frozen=True)
class Trial:
    initial: Session
    session: Session
    turns: tuple[Turn, ...]
    viewed_world: WorldState[RulesWorld]
    last_view: Observation
    metrics: Metrics


def software(name: Literal["gather", "manufacture"]) -> Software:
    script = Path(__file__).parent / "controllers" / f"{name}.py"
    return Software(name, "2", (sys.executable, "-I", "-S", str(script.resolve())))


def home_memory(policy: Policy) -> str:
    """Legitimate deployment instructions: home location and software policy."""
    return encode_json(
        {
            "home": {
                "entity_id": BASE_ID,
                "position": {"x": BASE_POSITION.x, "y": BASE_POSITION.y},
            },
            "policy": policy,
        }
    )


def make_session(policy: Policy = "safe") -> tuple[Session, Registry]:
    if policy not in ("safe", "reckless"):
        raise ValueError("policy must be safe or reckless")
    # Hand-authored, fixed terrain; no random map seed or undisclosed selection.
    floor = {(x, 7) for x in range(1, 13)} | {(x, y) for x in range(1, 4) for y in range(6, 9)}
    terrain = GridTerrain(SIZE, tuple((x, y) in floor for y in range(SIZE) for x in range(SIZE)))
    world, base = RulesWorld(terrain=terrain).create_entity(
        (
            POSITION.make(BASE_POSITION),
            NONBLOCKING.make(Nonblocking()),
            CAMERA.make(Camera(2)),
            STORAGE.make(Storage(0, 40)),
            CHARGER.make(Charger(6)),
            FABRICATOR.make(Fabricator()),
        )
    )
    world, worker = world.create_entity(worker_components(BASE_POSITION, UNIT_BATTERY_CAPACITY))
    world, _ = world.create_entity(
        (
            POSITION.make(DEPOSIT_POSITION),
            NONBLOCKING.make(Nonblocking()),
            DEPOSIT.make(Deposit(INITIAL_MATTER)),
        )
    )
    assert (base, worker) == (BASE_ID, WORKER_ID)
    registry = make_registry()
    registry.check_world(world)
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world,
        seed=SIMULATION_SEED,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    return Session(
        simulation.snapshot(),
        (
            Deployment(base, software("manufacture"), '{"limit":1}'),
            Deployment(worker, software("gather"), home_memory(policy)),
        ),
    ), registry


def deploy_new_units(turn: Turn, policy: Policy) -> Session:
    """Host opt-in after commit: install selected software for the next tick.

    Only committed manufacturing events authorize this scenario's deployment.
    A manufactured entity otherwise remains idle. This helper provides no
    remote installation action or controller access to the entity registry.
    """
    deployments = list(turn.session.deployments)
    existing = {deployment.entity_id for deployment in deployments}
    for stamped in turn.result.events:
        if stamped.event.kind != "manufactured":
            continue
        fields = dict(stamped.event.fields)
        entity_id = fields["entity"]
        assert type(entity_id) is int and fields["base"] == BASE_ID
        assert turn.session.snapshot.world.data.get_entity(entity_id) is not None
        if entity_id not in existing:
            deployments.append(Deployment(entity_id, software("gather"), home_memory(policy)))
            existing.add(entity_id)
    return replace(
        turn.session, deployments=tuple(sorted(deployments, key=lambda item: item.entity_id))
    )


def total_matter(world: RulesWorld) -> int:
    return sum(
        value.amount
        for entity in world.entities
        for value in (
            entity.get_component(DEPOSIT),
            entity.get_component(CARGO),
            entity.get_component(STORAGE),
        )
        if value is not None
    )


def total_energy(world: RulesWorld) -> int:
    return sum(
        battery.charge
        for entity in world.entities
        if (battery := entity.get_component(BATTERY)) is not None
    )


def metrics(initial: Session, current: Session, turns: tuple[Turn, ...]) -> Metrics:
    """Check whole-expedition conservation, including explicitly supplied power."""
    delivered = spent = charged = built_matter = returns = failed = 0
    children: set[int] = set()
    child_actions = 0
    for turn in turns:
        for stamped in turn.result.events:
            kind, fields = stamped.event.kind, dict(stamped.event.fields)
            if kind in ("delivered", "energy_spent", "charged"):
                amount = fields["amount"]
                assert type(amount) is int
                if kind == "delivered":
                    delivered += amount
                    returns += 1  # One positive delivery action is one completed return.
                elif kind == "energy_spent":
                    spent += amount
                else:
                    charged += amount
            elif kind == "manufactured":
                entity_id, matter = fields["entity"], fields["matter"]
                assert type(entity_id) is int and type(matter) is int
                children.add(entity_id)
                built_matter += matter
            elif kind == "action_outcome":
                failed += fields["status"] == "rejected"
                child_actions += fields["status"] == "applied" and fields["actor"] in children
    world = current.snapshot.world.data
    if total_matter(world) + built_matter != total_matter(initial.snapshot.world.data):
        raise ValueError("material accounting does not balance")
    if total_energy(world) + spent != total_energy(initial.snapshot.world.data) + charged:
        raise ValueError("energy accounting does not balance")
    charger_positions = [
        entity.get_component(POSITION)
        for entity in world.entities
        if entity.get_component(CHARGER) is not None
    ]
    stranded = 0
    for entity in world.entities:
        battery, position = entity.get_component(BATTERY), entity.get_component(POSITION)
        if battery is not None and battery.charge == 0 and position is not None:
            stranded += not any(
                home is not None and abs(home.x - position.x) + abs(home.y - position.y) <= 1
                for home in charger_positions
            )
    return Metrics(delivered, spent, returns, failed, stranded, len(children), child_actions)


def run_trial(policy: Policy, *, ticks: int = TICKS) -> Trial:
    if ticks < 1:
        raise ValueError("the demonstration needs at least one tick")
    initial, registry = make_session(policy)
    current = initial
    turns = []
    for _ in range(ticks):
        viewed_world = current.snapshot.world
        last_view = observe(viewed_world, WORKER_ID, current.previous_events)
        turn = advance(current, registry)
        if any(diagnostic.code != "controller_message" for _, diagnostic in turn.diagnostics):
            raise ValueError(f"controller execution failed: {turn.diagnostics!r}")
        turns.append(turn)
        current = deploy_new_units(turn, policy)
    records = tuple((turn.inputs, turn.result) for turn in turns)
    if replay(initial.snapshot, registry, records) != current.snapshot:
        raise ValueError("accepted-input replay changed world or RNG")
    return Trial(
        initial,
        current,
        tuple(turns),
        viewed_world,
        last_view,
        metrics(initial, current, tuple(turns)),
    )


def remembered_cells(session: Session, entity_id: int = WORKER_ID) -> list[VisibleCell]:
    deployment = next(item for item in session.deployments if item.entity_id == entity_id)
    memory = decode_json(deployment.memory_json)
    assert isinstance(memory, dict)
    cells = memory.get("cells", [])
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


def render_authority(world: RulesWorld) -> str:
    terrain = world.terrain
    assert terrain is not None
    cells = {
        (x, y): "." if terrain.is_traversable(x, y) else "#"
        for y in range(terrain.size)
        for x in range(terrain.size)
    }
    for entity in world.entities:
        position = entity.get_component(POSITION)
        assert position is not None
        symbol = "U" if entity.get_component(BATTERY) is not None else "D"
        if entity.get_component(STORAGE) is not None:
            symbol = "B"
        cells[position.x, position.y] = symbol
    return "\n".join("".join(cells[x, y] for x in range(terrain.size)) for y in range(terrain.size))


def main() -> None:
    print(f"{SCENARIO}; resource-v1; protocol=4; simulation_seed={SIMULATION_SEED}")
    print(f"Fixed corridor map; ticks={TICKS}; gather=2; manufacture=2; memory_schema=1")
    print("Two matched arms, one run each: only the gatherer's return-energy policy differs.")
    print("Home instructions include its ID/location; terrain and deposits start unknown.")
    print(
        "DEVELOPER metrics; returns count positive deliveries; "
        "stranded = zero charge away from power."
    )
    print("policy delivered consumed returns failed stranded manufactured child_actions")
    safe: Trial | None = None
    for policy in ("safe", "reckless"):
        trial = run_trial(policy)
        m = trial.metrics
        print(
            f"{policy:8} {m.matter_delivered:9} {m.energy_consumed:8} "
            f"{m.successful_returns:7} {m.failed_actions:6} {m.stranded_units:8} "
            f"{m.manufactured_units:12} {m.child_actions:13}"
        )
        if policy == "safe":
            safe = trial
    assert safe is not None
    print(f"\nMaps for original safe gatherer at delivered starting tick {safe.viewed_world.tick}:")
    print("DEVELOPER authoritative map: B base, D deposit, U unit (unit overlays shared fixture).")
    print(render_authority(safe.viewed_world.data))
    print("CONTROLLER currently visible terrain: . floor, # wall, ? unknown, @ self")
    print(render_knowledge(safe.last_view["camera"]["cells"], safe.last_view))
    print("CONTROLLER remembered terrain after invocation, from its own memory only:")
    print(render_knowledge(remembered_cells(safe.session), safe.last_view))
    print("\nBoth accepted-input traces replayed; material and supplied-power accounting balance.")
    print(
        "New units are explicitly deployed after creation, then charge and navigate autonomously."
    )
    print(
        "This small policy can wait behind other units; it is not a general fleet traffic solution."
    )


if __name__ == "__main__":
    main()
