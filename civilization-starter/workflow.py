"""Player workflow using only axium-client and the documented management API.

Run ``python workflow.py run`` against a fresh paused starter world, then
``python workflow.py verify`` after its operator restarts the service. The
workflow owns source edits and administrative receipts in this directory;
it never reads the server database, artifact directory or private memories.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

from axium_client import Client, ClientError, load_config
from axium_client.transport import JSON, Object


def _number(value: JSON) -> int:
    assert type(value) is int
    return value


def _targets(client: Client) -> list[Object]:
    items = client.targets()["targets"]
    assert isinstance(items, list) and all(isinstance(item, dict) for item in items)
    return cast(list[Object], items)


def _step_until(client: Client, predicate: Callable[[], bool], *, maximum: int = 160) -> None:
    # The explicit bound is a demonstration allowance, not a gameplay limit.
    for _ in range(maximum):
        if predicate():
            return
        client.step()
    raise RuntimeError("Starter did not reach the expected observed condition")


def run(client: Client, directory: Path) -> Object:
    status = client.pause()
    if _number(status["committed_tick"]) != 0:
        raise RuntimeError("Use a fresh paused starter world for this reproducible demonstration")
    home = client.observation()
    home_id = _number(home["home_entity_id"])
    observed = home["observation"]
    assert isinstance(observed, dict) and isinstance(observed["position"], dict)
    home_position = observed["position"]
    initial_targets = _targets(client)
    known_workers = [
        _number(item["entity_id"]) for item in initial_targets if item["entity_id"] != home_id
    ]
    assert known_workers
    original_worker = known_workers[0]
    factory = directory / "factory.py"
    original = factory.read_bytes()
    if b"BUILD_LIMIT = 0" not in original:
        raise RuntimeError("Begin with the supplied factory.py BUILD_LIMIT = 0")
    v1 = client.publish("player-factory", "1", original, memory_schema="player-factory-v1")
    first = client.deploy(
        "replace", home_id, identity="player-factory", version="1", memory_mode="reset", memory={}
    )

    def stocked() -> bool:
        observation = client.observation()["observation"]
        assert isinstance(observation, dict)
        storage = observation.get("storage")
        return isinstance(storage, dict) and _number(storage["amount"]) >= 6

    _step_until(client, stocked)
    before = {_number(item["entity_id"]) for item in _targets(client)}
    changed = original.replace(b"BUILD_LIMIT = 0", b"BUILD_LIMIT = 1", 1)
    factory.write_bytes(changed)  # Actual independent player source change.
    for _ in range(3):
        client.step()
    assert not ({_number(item["entity_id"]) for item in _targets(client)} - before)
    published = client.software()["software"]
    assert isinstance(published, list)
    assert any(
        isinstance(item, dict)
        and item["identity"] == "player-factory"
        and item["version"] == "1"
        and item["sha256"] == v1["sha256"]
        for item in published
    )
    v2 = client.publish("player-factory", "2", changed, memory_schema="player-factory-v1")
    assert v2["sha256"] != v1["sha256"]
    replacement = client.deploy(
        "replace", home_id, identity="player-factory", version="2", memory_mode="retain"
    )

    def newborns() -> list[Object]:
        return [
            item
            for item in _targets(client)
            if _number(item["entity_id"]) not in {home_id, *known_workers}
        ]

    _step_until(client, lambda: bool(newborns()), maximum=20)
    child = _number(newborns()[0]["entity_id"])
    client.publish(
        "player-patrol",
        "1",
        (directory / "patrol.py").read_bytes(),
        memory_schema="player-patrol-v1",
    )
    installation = client.deploy(
        "install",
        child,
        identity="player-patrol",
        version="1",
        memory_mode="reset",
        memory={"home": home_position},
    )
    for _ in range(10):
        client.step()
    _step_until(
        client,
        lambda: original_worker not in {_number(item["entity_id"]) for item in _targets(client)},
        maximum=30,
    )
    try:
        client.deploy("remove", original_worker, memory_mode="reset")
    except ClientError as error:
        if error.code != "deployment_target_unavailable":
            raise
    else:
        raise RuntimeError("A target outside local service reach unexpectedly accepted deployment")
    note = client.put_backlog(
        title="Coordinate gathering and home patrol",
        description="The new patrol can occupy the gatherer's route; compare traffic policies.",
        references=(
            "software:player-factory@2",
            "software:player-patrol@1",
            f"observed-tick:{client.observation()['tick']}",
        ),
    )
    entry_id = note["entry_id"]
    assert isinstance(entry_id, str)
    closed = client.close_backlog(entry_id)
    assert closed["status"] == "closed"
    final = client.pause()
    evidence: Object = {
        "committed_tick": final["committed_tick"],
        "home_entity_id": home_id,
        "new_entity_id": child,
        "receipt_ids": [
            first["operation_id"],
            replacement["operation_id"],
            installation["operation_id"],
        ],
        "backlog_entry_id": entry_id,
        "v1_sha256": v1["sha256"],
        "v2_sha256": v2["sha256"],
        "source_edit_preserved_published_v1": True,
        "remote_target_rejected": True,
    }
    (directory / "workflow-state.json").write_text(json.dumps(evidence, indent=2) + "\n")
    return evidence


def verify(client: Client, directory: Path) -> Object:
    saved = cast(Object, json.loads((directory / "workflow-state.json").read_text()))
    status = client.status()
    assert status["state"] == "paused" and status["committed_tick"] == saved["committed_tick"]
    records = client.deployments()["records"]
    assert isinstance(records, list) and isinstance(saved["receipt_ids"], list)
    ids = {
        item["operation_id"]
        for item in records
        if isinstance(item, dict) and isinstance(item.get("operation_id"), str)
    }
    assert all(value in ids for value in saved["receipt_ids"])
    entry_id = saved["backlog_entry_id"]
    assert isinstance(entry_id, str) and client.backlog_entry(entry_id)["status"] == "closed"
    catalog = client.software()["software"]
    assert isinstance(catalog, list)
    hashes = {
        item["sha256"]
        for item in catalog
        if isinstance(item, dict) and isinstance(item.get("sha256"), str)
    }
    assert saved["v1_sha256"] in hashes and saved["v2_sha256"] in hashes
    return {"restart_continuity": "verified", "committed_tick": saved["committed_tick"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url")
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("command", choices=("run", "verify"))
    args = parser.parse_args()
    client = Client.from_config(load_config(url=args.url, token_file=args.token_file))
    directory = Path(__file__).resolve().parent
    result = run(client, directory) if args.command == "run" else verify(client, directory)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
