"""Matched radio expedition: stale base reports and independent local fallback.

Run ``uv run --no-sync python -m examples.communication_grid``. Only the trusted
host sees the developer network/map panels. The controller programs receive
ordinary filtered observations and exchange data solely through radio actions.
"""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from axium_engine import Simulation
from axium_protocol import JsonValue, decode_json, encode_json
from axium_rules import PreparedTick, Registry, RulesWorld
from axium_rules.radio import RADIO, Radio, make_registry
from axium_rules.resources import (
    BATTERY,
    CARGO,
    CHARGER,
    DEPOSIT,
    STORAGE,
    Charger,
    Deposit,
    Storage,
    worker_components,
)
from axium_rules.spatial import NONBLOCKING, POSITION, Nonblocking, Position
from axium_rules.terrain import GridTerrain
from axium_runtime import Deployment, Software
from examples.controller_grid import Session, Turn, advance, replay
from examples.resource_grid import render_authority, total_energy, total_matter

SCENARIO = "communication-expedition-v1"
SIMULATION_SEED = 11
TICKS = 40
BASE_ID, EXPEDITION_ID = 1, 2
BASE_POSITION = Position(1, 7)
RADIO_RANGE = 3
type Policy = Literal["resilient", "wait"]


@dataclass(frozen=True)
class Frame:
    """Developer evidence; controller knowledge fields come only from its memory."""

    tick: int
    position: Position
    in_range: bool
    base_report_tick: int | None
    base_report_age: int | None
    base_status: str
    expedition_mode: str
    contact_lost: bool
    physical_actions: int


@dataclass(frozen=True)
class Metrics:
    delivered: int
    energy_spent: int
    ticks_out_of_range: int
    disconnected_actions: int
    first_missing_report: int | None
    first_detected_loss: int | None
    recontacts: int
    final_cargo: int
    final_energy: int
    final_mode: str


@dataclass(frozen=True)
class Trial:
    initial: Session
    session: Session
    turns: tuple[Turn, ...]
    frames: tuple[Frame, ...]
    metrics: Metrics


def software(name: Literal["base", "expedition"]) -> Software:
    script = Path(__file__).parent / "controllers" / f"{name}.py"
    return Software(name, "2", (sys.executable, "-I", "-S", str(script.resolve())))


def make_session(policy: Policy = "resilient") -> tuple[Session, Registry]:
    if policy not in ("resilient", "wait"):
        raise ValueError("unknown disconnected expedition policy")
    size = 15
    floor = {(x, 7) for x in range(1, 13)}
    terrain = GridTerrain(size, tuple((x, y) in floor for y in range(size) for x in range(size)))
    world, base_id = RulesWorld(terrain=terrain).create_entity(
        (
            POSITION.make(BASE_POSITION),
            NONBLOCKING.make(Nonblocking()),
            RADIO.make(Radio(RADIO_RANGE)),
            STORAGE.make(Storage(0, 40)),
            CHARGER.make(Charger(6)),
        )
    )
    world, expedition_id = world.create_entity(
        (*worker_components(BASE_POSITION, 24), RADIO.make(Radio(RADIO_RANGE)))
    )
    for position, amount in ((Position(4, 7), 1), (Position(11, 7), 30)):
        world, _ = world.create_entity(
            (
                POSITION.make(position),
                NONBLOCKING.make(Nonblocking()),
                DEPOSIT.make(Deposit(amount)),
            )
        )
    assert (base_id, expedition_id) == (BASE_ID, EXPEDITION_ID)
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
            Deployment(base_id, software("base"), encode_json({"peers": [expedition_id]})),
            Deployment(
                expedition_id,
                software("expedition"),
                encode_json(
                    {
                        "home": {
                            "entity_id": base_id,
                            "position": {"x": BASE_POSITION.x, "y": BASE_POSITION.y},
                        },
                        "policy": policy,
                    }
                ),
            ),
        ),
    ), registry


def memory(session: Session, entity_id: int) -> dict[str, JsonValue]:
    deployment = next(item for item in session.deployments if item.entity_id == entity_id)
    result = decode_json(deployment.memory_json)
    assert isinstance(result, dict)
    return result


def frame(before: Session, turn: Turn) -> Frame:
    worker = before.snapshot.world.data.get_entity(EXPEDITION_ID)
    assert worker is not None
    position = worker.get_component(POSITION)
    assert position is not None
    base, expedition = memory(turn.session, BASE_ID), memory(turn.session, EXPEDITION_ID)
    reports, statuses = base["reports"], base["status"]
    assert isinstance(reports, dict) and isinstance(statuses, dict)
    report, status = reports.get(str(EXPEDITION_ID)), statuses[str(EXPEDITION_ID)]
    assert isinstance(status, dict) and isinstance(status["state"], str)
    report_tick = report.get("observed_tick") if isinstance(report, dict) else None
    age = status["age"]
    assert (report_tick is None or type(report_tick) is int) and (age is None or type(age) is int)
    mode, lost = expedition["mode"], expedition["contact_lost"]
    assert isinstance(mode, str) and type(lost) is bool
    applied = sum(
        fields.get("actor") == EXPEDITION_ID
        and fields.get("status") == "applied"
        and fields.get("action") != "transmit"
        for event in turn.result.events
        if event.event.kind == "action_outcome"
        for fields in (dict(event.event.fields),)
    )
    return Frame(
        before.snapshot.world.tick,
        position,
        max(abs(position.x - BASE_POSITION.x), abs(position.y - BASE_POSITION.y)) <= RADIO_RANGE,
        report_tick,
        age,
        status["state"],
        mode,
        lost,
        applied,
    )


def metrics(
    initial: Session, current: Session, turns: tuple[Turn, ...], frames: tuple[Frame, ...]
) -> Metrics:
    delivered = spent = charged = 0
    for turn in turns:
        for stamped in turn.result.events:
            if stamped.event.kind in ("delivered", "energy_spent", "charged"):
                amount = dict(stamped.event.fields)["amount"]
                assert type(amount) is int
                if stamped.event.kind == "delivered":
                    delivered += amount
                elif stamped.event.kind == "energy_spent":
                    spent += amount
                else:
                    charged += amount
    world = current.snapshot.world.data
    if total_matter(world) != total_matter(initial.snapshot.world.data):
        raise ValueError("matter accounting changed during radio expedition")
    if total_energy(world) + spent != total_energy(initial.snapshot.world.data) + charged:
        raise ValueError("energy accounting changed during radio expedition")
    worker = world.get_entity(EXPEDITION_ID)
    assert worker is not None
    battery, cargo = worker.get_component(BATTERY), worker.get_component(CARGO)
    assert battery is not None and cargo is not None
    onboard = memory(current, EXPEDITION_ID)
    recontacts, mode = onboard["recontacts"], onboard["mode"]
    assert type(recontacts) is int and isinstance(mode, str)
    return Metrics(
        delivered,
        spent,
        sum(not item.in_range for item in frames),
        sum(item.physical_actions for item in frames if item.contact_lost),
        next((item.tick for item in frames if item.base_status == "missing"), None),
        next((item.tick for item in frames if item.contact_lost), None),
        recontacts,
        cargo.amount,
        battery.charge,
        mode,
    )


def run_trial(policy: Policy, *, ticks: int = TICKS) -> Trial:
    if ticks < 1:
        raise ValueError("at least one tick is required")
    initial, registry = make_session(policy)
    current = initial
    turns, frames = [], []
    for _ in range(ticks):
        turn = advance(current, registry)
        if any(diagnostic.code != "controller_message" for _, diagnostic in turn.diagnostics):
            raise ValueError(f"controller failed: {turn.diagnostics!r}")
        frames.append(frame(current, turn))
        turns.append(turn)
        current = turn.session
    records = tuple((turn.inputs, turn.result) for turn in turns)
    if replay(initial.snapshot, registry, records) != current.snapshot:
        raise ValueError("accepted-input replay changed the expedition")
    if ticks > 1 and replay(turns[0].session.snapshot, registry, records[1:]) != current.snapshot:
        raise ValueError("continuation from a pending-message checkpoint changed the expedition")
    return Trial(
        initial,
        current,
        tuple(turns),
        tuple(frames),
        metrics(initial, current, tuple(turns), tuple(frames)),
    )


def main() -> None:
    print(f"{SCENARIO}; radio-v1; protocol=5; simulation_seed={SIMULATION_SEED}")
    print(f"Fixed corridor; ticks={TICKS}; base_software=2; expedition_software=2; memory_schema=1")
    print("Two matched trials: only the expedition's missing-heartbeat fallback differs.")
    print("Base knows its initial peer ID; expedition knows home ID/location. No remote updates.")
    print("DEVELOPER results (not base knowledge):")
    print(
        "policy delivered energy out_of_range disconnected_actions "
        "missing loss recontacts cargo final_mode"
    )
    resilient: Trial | None = None
    for policy in ("resilient", "wait"):
        trial = run_trial(policy)
        m = trial.metrics
        print(
            f"{policy:9} {m.delivered:9} {m.energy_spent:6} {m.ticks_out_of_range:12} "
            f"{m.disconnected_actions:20} {m.first_missing_report!s:7} {m.first_detected_loss!s:4} "
            f"{m.recontacts:10} {m.final_cargo:5} {m.final_mode}"
        )
        if policy == "resilient":
            resilient = trial
    assert resilient is not None
    print(
        "\nResilient timeline: DEVELOPER position/link | "
        "BASE last-known report | EXPEDITION decision"
    )
    previous: tuple[bool, str, str] | None = None
    for item in resilient.frames:
        state = (item.in_range, item.base_status, item.expedition_mode)
        if state == previous:
            continue
        previous = state
        print(
            f"tick={item.tick:2} developer_x={item.position.x:2} "
            f"developer_in_range={item.in_range!s:5} | "
            f"report_tick={item.base_report_tick!s:4} age={item.base_report_age!s:4} "
            f"{item.base_status:15} | "
            f"{item.expedition_mode}"
        )
    print(
        f"\nDEVELOPER world at tick {resilient.session.snapshot.world.tick}; "
        "never provided to base software:"
    )
    print(render_authority(resilient.session.snapshot.world.data))
    print(
        f"BASE memory after observation tick {resilient.frames[-1].tick}: "
        "retained report and its age (not live remote truth):"
    )
    base_memory = memory(resilient.session, BASE_ID)
    print(encode_json({"reports": base_memory["reports"], "status": base_memory["status"]}))
    print(
        "Both traces replayed, including continuation from pending messages; accounting balances."
    )
    print(
        "The wait policy remains alive with cargo but cannot progress "
        "while awaiting unreachable contact."
    )
    print(
        "Two synthetic trials demonstrate this policy trade-off, "
        "not general superiority or game balance."
    )


if __name__ == "__main__":
    main()
