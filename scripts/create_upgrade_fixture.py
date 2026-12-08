"""Create and export a disposable 0.9c upgrade fixture with the source runtime.

This developer-only script runs ordinary independent player software; its
trusted inspection is never forwarded to a controller. Pass a NEW directory.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

from axium_persistence import Store
from axium_rules.combat import make_registry
from axium_server.ownership import WorldLease
from axium_server.player import Player
from axium_server.player_models import BacklogRequest, DeploymentRequest, PublishRequest
from axium_server.player_store import PlayerStore
from axium_server.settings import Settings, SettingsStore
from axium_server.starter import initialize


def create(root: Path) -> dict[str, int]:
    root = root.resolve()
    root.mkdir(mode=0o700)
    source = root / "source"
    initialize(source, interval=7.0)
    # This credential belongs only to a disposable regression world. It is
    # deliberately public fixture data, never a retained-world credential.
    (source / "management.token").write_text("synthetic-upgrade-fixture-credential-000000000000\n")
    independent = root / "player-source"
    independent.mkdir()
    factory = (Path(__file__).resolve().parents[1] / "civilization-starter/factory.py").read_bytes()
    (independent / "factory-v1.py").write_bytes(factory)
    (independent / "factory-v2.py").write_bytes(
        factory.replace(b"BUILD_LIMIT = 0", b"BUILD_LIMIT = 1")
    )
    scout = (
        b"import json, sys\nr=json.load(sys.stdin)\nm=r['memory']\n"
        b"m['visits'] += 1\nm['last_tick'] = r['tick']\n"
        b"print(json.dumps({'protocol_version':5,'actions':[],'memory':m}))\n"
    )
    (independent / "scout-v1.py").write_bytes(scout)
    (independent / "scout-v2.py").write_bytes(scout + b"# Explicit second immutable version.\n")
    with WorldLease(source), Store.open(source / "world.sqlite3", make_registry()) as store:
        metadata = PlayerStore(source)
        try:
            player = Player(store, metadata)
            for identity in ("factory", "scout"):
                for version in ("1", "2"):
                    metadata.publish(
                        PublishRequest(
                            identity="fixture-" + identity,
                            version=version,
                            memory_schema="fixture-" + identity + "-v1",
                            source_base64=base64.b64encode(
                                (independent / f"{identity}-v{version}.py").read_bytes()
                            ).decode("ascii"),
                        )
                    )
            player.deploy(
                DeploymentRequest(
                    operation_id="factory-v1",
                    action="replace",
                    entity_id=metadata.home,
                    identity="fixture-factory",
                    version="1",
                    memory_mode="reset",
                    memory={"built": 0},
                )
            )
            player.deploy(
                DeploymentRequest(
                    operation_id="factory-v2",
                    action="replace",
                    entity_id=metadata.home,
                    identity="fixture-factory",
                    version="2",
                    memory_mode="retain",
                )
            )
            child: int | None = None
            for _ in range(400):
                turn = store.advance()
                player.track(turn.result.events)
                manufactured = sorted(player.owned - metadata.owned)
                if manufactured:
                    child = manufactured[0]
                    break
            if child is None:
                raise RuntimeError("independent software did not manufacture within 400 ticks")
            player.deploy(
                DeploymentRequest(
                    operation_id="scout-install",
                    action="install",
                    entity_id=child,
                    identity="fixture-scout",
                    version="1",
                    memory_mode="reset",
                    memory={"visits": 5, "notes": ["manufactured at home"]},
                )
            )
            for _ in range(2):
                turn = store.advance()
                player.track(turn.result.events)
            player.deploy(
                DeploymentRequest(
                    operation_id="scout-retain",
                    action="replace",
                    entity_id=child,
                    identity="fixture-scout",
                    version="2",
                    memory_mode="retain",
                )
            )
            tick = store.session.snapshot.world.tick
            metadata.put_backlog(
                "investigate-route",
                BacklogRequest(
                    title="Investigate the next expedition",
                    description="Retain source telemetry before changing the route.",
                    references=[f"entity:{child}", "software:fixture-scout:2"],
                ),
                tick,
            )
            settings = SettingsStore(source / "world.sqlite3")
            try:
                settings.save(Settings(interval=7.0, paused=False))
            finally:
                settings.close()
            result = {"tick": tick, "revision": store.revision, "manufactured_entity": child}
        finally:
            metadata.close()
    subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).with_name("export_world.py")),
            "--data-dir",
            str(source),
            "--output",
            str(root / "bundle"),
        ],
        check=True,
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(create(args.output), sort_keys=True))


if __name__ == "__main__":
    main()
