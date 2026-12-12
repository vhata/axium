"""Matched autonomous objectives at a guarded deposit, with damage and recovery.

Run ``uv run --no-sync python -m examples.combat_grid``. The trusted host
constructs scenarios and measures them; player processes get only protocol
observations, private memory and ordinary radio messages.
"""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from axium_engine import Simulation
from axium_protocol import JsonValue, decode_json, encode_json
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.combat import (
    PROTECTION,
    RECOVERY,
    REPAIR,
    STRUCTURE,
    WEAPON,
    WRECKAGE,
    Protection,
    Recovery,
    Repair,
    Structure,
    Weapon,
    make_registry,
)
from axium_rules.controller import controller_capabilities
from axium_rules.radio import RADIO, Radio
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    EXTRACTOR,
    STORAGE,
    Battery,
    Cargo,
    Charger,
    Deposit,
    Extractor,
    Storage,
)
from axium_rules.spatial import (
    CAMERA,
    NONBLOCKING,
    POSITION,
    WALKING,
    Camera,
    Nonblocking,
    Position,
    Walking,
)
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from examples.controller_grid import Session, Turn, advance, replay

SCENARIO = "guarded-deposit-v1"
LETHAL_SCENARIO = "guarded-deposit-lethal-v1"
SOFTWARE_VERSION = "2"
SIMULATION_SEEDS = (11,)
TICKS = 32
BASE_ID, EXPEDITION_ID, GUARD_ID, DEPOSIT_ID = 1, 2, 3, 4
BASE_POSITION, POST_POSITION = Position(1, 3), Position(6, 3)
type Policy = Literal["avoid", "incapacitate", "destroy"]
type Role = Literal["base", "expedition", "guard"]


@dataclass(frozen=True)
class Metrics:
    """Scenario measurements, not engine-defined life or victory classifications."""

    expedition_survived: bool
    guard_structurally_intact: bool
    delivered: int
    recovered: int
    extracted: int
    expedition_energy_spent: int
    total_energy_spent: int
    energy_dissipated: int
    repair_matter: int
    damage_applied: tuple[tuple[int, str, int], ...]
    expedition_losses: tuple[str, ...]
    guard_losses: tuple[str, ...]
    expedition_capabilities: tuple[str, ...]
    guard_capabilities: tuple[str, ...]
    physical_actions_without_radio: int
    physical_actions_without_camera: int
    retired_deployments: tuple[int, ...]
    report_tick: int | None
    report_age: int | None


@dataclass(frozen=True)
class Trial:
    initial: Session
    session: Session
    turns: tuple[Turn, ...]
    metrics: Metrics


def software(role: Role) -> Software:
    script = Path(__file__).parent / "controllers" / "combat_controller.py"
    return Software(
        f"combat-{role}",
        SOFTWARE_VERSION,
        (sys.executable, "-I", "-S", str(script.resolve()), role),
    )


def make_session(
    policy: Policy = "incapacitate", *, lethal: bool = False, seed: int = 11
) -> tuple[Session, Registry]:
    if policy not in ("avoid", "incapacitate", "destroy"):
        raise ValueError("unknown encounter policy")
    size = 9
    terrain = GridTerrain(
        size, tuple(1 <= x <= 7 and 1 <= y <= 5 for y in range(size) for x in range(size))
    )
    world, base_id = RulesWorld(terrain=terrain).create_entity(
        (
            POSITION.make(BASE_POSITION),
            NONBLOCKING.make(Nonblocking()),
            RADIO.make(Radio(8)),
            STORAGE.make(Storage(6, 50)),
            CHARGER.make(Charger(6)),
            REPAIR.make(Repair()),
            PROTECTION.make(Protection()),
            STRUCTURE.make(Structure(), integrity=4, max_integrity=4),
        )
    )
    world, expedition_id = world.create_entity(
        (
            POSITION.make(Position(3, 3)),
            WALKING.make(Walking()),
            CAMERA.make(Camera(4)),
            RADIO.make(Radio(8)),
            BATTERY.make(Battery(30, 30)),
            CARGO.make(Cargo(0, 4)),
            EXTRACTOR.make(Extractor()),
            WEAPON.make(Weapon(2)),
            RECOVERY.make(Recovery()),
            STRUCTURE.make(Structure(), integrity=3, max_integrity=3),
        )
    )
    world, guard_id = world.create_entity(
        (
            POSITION.make(POST_POSITION),
            WALKING.make(Walking()),
            CAMERA.make(Camera(4)),
            RADIO.make(Radio(8)),
            BATTERY.make(Battery(20, 20)),
            CARGO.make(Cargo(2, 4)),
            WEAPON.make(Weapon(2, damage=3 if lethal else 1)),
            STRUCTURE.make(Structure(), integrity=2, max_integrity=2),
        )
    )
    world, deposit_id = world.create_entity(
        (
            POSITION.make(POST_POSITION),
            NONBLOCKING.make(Nonblocking()),
            DEPOSIT.make(Deposit(6)),
        )
    )
    assert (base_id, expedition_id, guard_id, deposit_id) == (
        BASE_ID,
        EXPEDITION_ID,
        GUARD_ID,
        DEPOSIT_ID,
    )
    registry = make_registry()
    registry.check_world(world)
    simulation: Simulation[RulesWorld, PreparedTick] = Simulation(
        world,
        seed=seed,
        ruleset_version=registry.version,
        transition=registry.transition,
    )
    # Home and a guard post are legitimate deployment instructions. Neither
    # software receives a map, hostile identity, remote inventory or fate.
    return Session(
        simulation.snapshot(),
        (
            Deployment(base_id, software("base"), encode_json({"peers": [expedition_id]})),
            Deployment(
                expedition_id,
                software("expedition"),
                encode_json(
                    {
                        "policy": policy,
                        "home": {
                            "entity_id": base_id,
                            "position": {"x": BASE_POSITION.x, "y": BASE_POSITION.y},
                        },
                    }
                ),
            ),
            Deployment(
                guard_id,
                software("guard"),
                encode_json(
                    {
                        "post": {"x": POST_POSITION.x, "y": POST_POSITION.y},
                        "targets": ["structure"]
                        if lethal
                        else ["radio", "camera", "weapon", "walking", "structure"],
                    }
                ),
            ),
        ),
    ), registry


def memory(session: Session, entity_id: int) -> dict[str, JsonValue] | None:
    deployment = next((item for item in session.deployments if item.entity_id == entity_id), None)
    if deployment is None:
        return None
    result = decode_json(deployment.memory_json)
    assert isinstance(result, dict)
    return result


def total_matter(world: RulesWorld) -> int:
    return sum(
        value.amount
        for entity in world.entities
        for value in (
            entity.get_component(CARGO),
            entity.get_component(STORAGE),
            entity.get_component(DEPOSIT),
            entity.get_component(WRECKAGE),
        )
        if value is not None
    )


def total_energy(world: RulesWorld) -> int:
    return sum(
        battery.charge
        for entity in world.entities
        if (battery := entity.get_component(BATTERY)) is not None
    )


def metrics(initial: Session, session: Session, turns: tuple[Turn, ...]) -> Metrics:
    delivered = recovered = extracted = 0
    spent = expedition_spent = charged = repaired = dissipated = 0
    damage: dict[tuple[int, str], int] = {}
    no_radio = no_camera = 0
    losses: dict[int, set[str]] = {EXPEDITION_ID: set(), GUARD_ID: set()}
    before = initial
    for turn in turns:
        starting_worker = before.snapshot.world.data.get_entity(EXPEDITION_ID)
        for stamped in turn.result.events:
            kind, fields = stamped.event.kind, dict(stamped.event.fields)
            if kind in (
                "delivered",
                "recovered",
                "extracted",
                "energy_spent",
                "charged",
            ):
                amount = fields.get("amount")
                assert type(amount) is int
                if kind == "delivered":
                    delivered += amount
                elif kind == "recovered":
                    recovered += amount
                elif kind == "extracted":
                    extracted += amount
                elif kind == "energy_spent":
                    spent += amount
                    if fields.get("actor") == EXPEDITION_ID:
                        expedition_spent += amount
                elif kind == "charged":
                    charged += amount
            elif kind == "repaired":
                matter = fields["matter"]
                assert type(matter) is int
                repaired += matter
            elif kind == "entity_destroyed":
                energy = fields["energy_dissipated"]
                entity_id = fields["entity"]
                assert type(energy) is int and type(entity_id) is int
                dissipated += energy
                if entity_id in losses:
                    losses[entity_id].add("structure")
            elif kind == "hardware_damaged":
                entity_id, component, amount = (
                    fields["entity"],
                    fields["component"],
                    fields["damage"],
                )
                assert type(entity_id) is int and isinstance(component, str) and type(amount) is int
                key = entity_id, component
                damage[key] = damage.get(key, 0) + amount
            if (
                kind == "action_outcome"
                and fields.get("actor") == EXPEDITION_ID
                and fields.get("status") == "applied"
                and fields.get("action") != "transmit"
            ):
                assert starting_worker is not None
                no_radio += starting_worker.get_operational_component(RADIO) is None
                no_camera += starting_worker.get_operational_component(CAMERA) is None
        for entity_id, keys in losses.items():
            entity = turn.result.world.data.get_entity(entity_id)
            if entity is not None:
                keys.update(
                    component.key for component in entity.components if component.integrity == 0
                )
        world = turn.result.world.data
        if total_matter(world) + repaired != total_matter(initial.snapshot.world.data):
            raise ValueError("encounter material accounting does not balance")
        if (
            total_energy(world) + spent + dissipated
            != total_energy(initial.snapshot.world.data) + charged
        ):
            raise ValueError("encounter energy accounting does not balance")
        before = turn.session
    world = session.snapshot.world.data
    expedition_entity, guard_entity = world.get_entity(EXPEDITION_ID), world.get_entity(GUARD_ID)
    assert expedition_entity is not None and guard_entity is not None
    base_memory = memory(session, BASE_ID)
    assert base_memory is not None
    reports = base_memory.get("reports", {})
    assert isinstance(reports, dict)
    report = reports.get(str(EXPEDITION_ID))
    report_tick = report.get("observed_tick") if isinstance(report, dict) else None
    assert report_tick is None or type(report_tick) is int
    return Metrics(
        expedition_entity.get_component(STRUCTURE) is not None,
        guard_entity.get_component(STRUCTURE) is not None,
        delivered,
        recovered,
        extracted,
        expedition_spent,
        spent,
        dissipated,
        repaired,
        tuple(
            (entity_id, component, amount)
            for (entity_id, component), amount in sorted(damage.items())
        ),
        tuple(sorted(losses[EXPEDITION_ID])),
        tuple(sorted(losses[GUARD_ID])),
        controller_capabilities(expedition_entity),
        controller_capabilities(guard_entity),
        no_radio,
        no_camera,
        tuple(
            sorted(
                {item.entity_id for item in initial.deployments}
                - {item.entity_id for item in session.deployments}
            )
        ),
        report_tick,
        None if report_tick is None else session.snapshot.world.tick - 1 - report_tick,
    )


def run_trial(policy: Policy, *, lethal: bool = False, seed: int = 11, ticks: int = TICKS) -> Trial:
    if ticks < 1:
        raise ValueError("at least one tick is required")
    initial, registry = make_session(policy, lethal=lethal, seed=seed)
    current = initial
    turns = []
    for _ in range(ticks):
        turn = advance(current, registry)
        if any(diagnostic.code != "controller_message" for _, diagnostic in turn.diagnostics):
            raise ValueError(f"combat controller failed: {turn.diagnostics!r}")
        turns.append(turn)
        current = turn.session
    records = tuple((turn.inputs, turn.result) for turn in turns)
    if replay(initial.snapshot, registry, records) != current.snapshot:
        raise ValueError("accepted-input replay changed the encounter")
    if ticks > 1 and replay(turns[0].session.snapshot, registry, records[1:]) != current.snapshot:
        raise ValueError("pending-message snapshot continuation changed the encounter")
    return Trial(initial, current, tuple(turns), metrics(initial, current, tuple(turns)))


def show(policy: str, trial: Trial) -> None:
    data = trial.metrics
    print(
        f"{policy:13} survived={data.expedition_survived} "
        f"guard_intact={data.guard_structurally_intact} "
        f"delivered={data.delivered} recovered={data.recovered} extracted={data.extracted} "
        f"expedition_energy_spent={data.expedition_energy_spent} repair_matter={data.repair_matter}"
    )
    print(
        f"  all-entity energy spent={data.total_energy_spent}; "
        f"energy dissipated on destruction={data.energy_dissipated}"
    )
    print(
        f"  expedition losses={data.expedition_losses}; "
        f"final capabilities={data.expedition_capabilities}"
    )
    print(f"  guard losses={data.guard_losses}; final capabilities={data.guard_capabilities}")
    print(f"  damage applied (entity, component, integrity)={data.damage_applied}")
    print(
        f"  physical actions without radio={data.physical_actions_without_radio}, "
        f"without camera={data.physical_actions_without_camera}; "
        f"retired deployments={data.retired_deployments}"
    )
    base_memory = memory(trial.session, BASE_ID)
    assert base_memory is not None
    print("  BASE'S LAST RECEIVED REPORT (dated player knowledge):")
    print(
        "  " + encode_json({"reports": base_memory["reports"], "ages": base_memory["report_ages"]})
    )


def main() -> None:
    print(f"{SCENARIO}; combat-v1; protocol=5; seeds={SIMULATION_SEEDS}; ticks={TICKS}")
    print(
        f"Fixed open room; combat-base/expedition/guard software={SOFTWARE_VERSION}; "
        "memory_schema=1."
    )
    print(
        "Three matched trials: only expedition policy changes. "
        "All controllers use legitimate views."
    )
    print("DEVELOPER measurements below are never controller inputs.")
    for policy in ("avoid", "incapacitate", "destroy"):
        show(policy, run_trial(policy))
    print(f"\n{LETHAL_SCENARIO}: separate lethal exposure, not part of the matched comparison.")
    print("The guard prioritizes structure with damage three; the other hardware and map match.")
    show("lethal", run_trial("destroy", lethal=True))
    print(
        "Each trace replayed and continued from pending-message state; matter and energy balance."
    )
    print("Avoidance preserves hardware; incapacitation permits collection without destruction.")
    print("These four local synthetic trials establish behavior, not universal victory or balance.")


if __name__ == "__main__":
    main()
