"""A missed acknowledgement, an out-of-range retry and a duplicate report.

Run with ``uv run --no-sync python -m examples.reliable_radio``. The trace is a
developer view. Neither controller gets the other one's memory or link state.
"""

import sys
from pathlib import Path

from axium_protocol import encode_json
from axium_runtime import Deployment, Software
from examples.communication_grid import BASE_ID, EXPEDITION_ID, make_session, memory
from examples.controller_grid import Session, Turn, advance, replay

REPORT_ID = "trip-1"


def software(fail_at: int | None) -> Software:
    script = Path(__file__).parent / "controllers" / "reliable_report.py"
    fault = () if fail_at is None else (f"--fail-at={fail_at}",)
    return Software("reliable-report", "1", (sys.executable, "-I", "-S", str(script), *fault))


def run(*, expedition_failure: int | None = 4, base_failure: int | None = None) -> list[Turn]:
    start, registry = make_session()
    base = Deployment(
        BASE_ID,
        software(base_failure),
        encode_json(
            {"role": "base", "peer": EXPEDITION_ID, "report_id": REPORT_ID, "departures": 0}
        ),
    )
    expedition = Deployment(
        EXPEDITION_ID,
        software(expedition_failure),
        encode_json(
            {
                "role": "expedition",
                "peer": BASE_ID,
                "report_id": REPORT_ID,
                "status": "waiting",
                "sends": 0,
                "due": 0,
            }
        ),
    )
    current = Session(start.snapshot, (base, expedition))
    turns = []
    for _ in range(16):
        turn = advance(current, registry)
        turns.append(turn)
        current = turn.session
    records = tuple((turn.inputs, turn.result) for turn in turns)
    assert replay(start.snapshot, registry, records) == current.snapshot
    return turns


def main() -> None:
    turns = run()
    print(f"Developer trace for {REPORT_ID}")
    for tick, turn in enumerate(turns):
        for actor, diagnostic in turn.diagnostics:
            print(f"tick={tick} actor={actor} {diagnostic.code}")
        for actor, invocation in turn.invocations:
            for action in invocation.actions:
                if action["action"] == "transmit":
                    payload = action["arguments"]["payload"]
                    assert isinstance(payload, dict)
                    pending = turn.session.snapshot.world.data.pending_messages
                    queued = any(message.sender == actor for message in pending)
                    print(f"tick={tick} actor={actor} sent={payload['kind']} queued={queued}")
    expedition = memory(turns[-1].session, EXPEDITION_ID)
    base = memory(turns[-1].session, BASE_ID)
    print(
        f"sends={expedition['sends']} status={expedition['status']} departures={base['departures']}"
    )


if __name__ == "__main__":
    main()
