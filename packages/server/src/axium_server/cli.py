"""Local operator entry point; never accepts uploaded or arbitrary controller code."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from axium_persistence import PersistenceError, Store, hash_session, hash_snapshot
from axium_persistence.codec import JSON
from axium_rules.combat import make_registry
from axium_server.ownership import WorldInUse, WorldLease
from axium_server.starter import DEFAULT_SEED, SCENARIO, initialize


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="axium-server")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("init", help="explicitly create a new durable civilization")
    create.add_argument("--data-dir", required=True, type=Path)
    create.add_argument("--scenario", choices=(SCENARIO,), default=SCENARIO)
    create.add_argument("--seed", type=int, default=DEFAULT_SEED)
    create.add_argument("--interval", type=float, default=5.0)
    create.add_argument("--running", action="store_true", help="start ticking when served")
    serve = commands.add_parser("serve", help="serve an existing world with one owner process")
    serve.add_argument("--data-dir", required=True, type=Path)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    inspect = commands.add_parser(
        "inspect", help="offline trusted diagnostics; refuses a running world's ownership lease"
    )
    inspect.add_argument("--data-dir", required=True, type=Path)
    upgrade = commands.add_parser(
        "upgrade", help="import a verified source handoff into a new directory"
    )
    upgrade.add_argument("--bundle", required=True, type=Path)
    upgrade.add_argument("--data-dir", required=True, type=Path)
    validate = commands.add_parser("validate", help="offline complete civilization validation")
    validate.add_argument("--data-dir", required=True, type=Path)
    for command in (upgrade, validate):
        command.add_argument(
            "--full-provenance",
            action="store_true",
            help="include all upgrade source metadata and the source-file hash manifest",
        )
    return parser


def _print_validation(result: dict[str, JSON], *, full_provenance: bool) -> None:
    provenance = result["provenance"]
    if not full_provenance and isinstance(provenance, dict):
        source = provenance["source"]
        assert isinstance(source, dict)
        summary: JSON = {key: source[key] for key in ("revision", "tick")}
        result = {**result, "provenance": {**provenance, "source": summary}}
    print(json.dumps(result, sort_keys=True))


def _single_worker() -> None:
    for key in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        if key in os.environ and os.environ[key] != "1":
            raise ValueError(f"{key} must be 1; Axium supports exactly one server process")
    if os.environ.get("UVICORN_RELOAD", "").lower() not in ("", "0", "false"):
        raise ValueError("UVICORN_RELOAD is unsupported for authoritative sessions")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "init":
            path = initialize(
                args.data_dir,
                scenario=args.scenario,
                seed=args.seed,
                interval=args.interval,
                paused=not args.running,
            )
            print(
                json.dumps(
                    {"database": str(path), "state": "running" if args.running else "paused"}
                )
            )
        elif args.command == "serve":
            _single_worker()
            if not 1 <= args.port <= 65535:
                raise ValueError("port must be in [1, 65535]")
            # Imported only here: offline initialization/diagnostics never need
            # an ASGI lifecycle or spawn a production coordinator.
            import uvicorn

            from axium_server.app import create_app

            logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s")
            logging.getLogger("axium_server").setLevel(logging.INFO)
            uvicorn.run(
                create_app(args.data_dir),
                host=args.host,
                port=args.port,
                workers=1,
                reload=False,
                timeout_graceful_shutdown=30,
                access_log=False,
            )
        elif args.command == "upgrade":
            from axium_server.upgrade import migrate

            try:
                result = migrate(args.bundle, args.data_dir)
            except FileExistsError as error:
                print(
                    f"axium-server: output path already exists: {error.filename}", file=sys.stderr
                )
                return 1
            _print_validation(result, full_provenance=args.full_provenance)
        elif args.command == "validate":
            from axium_server.upgrade import validate_world

            directory = args.data_dir.resolve()
            with WorldLease.existing(directory):
                _print_validation(validate_world(directory), full_provenance=args.full_provenance)
        else:
            data_dir = args.data_dir.resolve()
            with (
                WorldLease.existing(data_dir),
                Store.open(data_dir / "world.sqlite3", make_registry()) as store,
            ):
                print(
                    json.dumps(
                        {
                            **store.version_info(),
                            "developer_diagnostics": True,
                            "committed_tick": store.session.snapshot.world.tick,
                            "session_hash": hash_session(store.session),
                            "snapshot_hash": hash_snapshot(store.session.snapshot),
                            "deployments": len(store.session.deployments),
                        },
                        sort_keys=True,
                    )
                )
    except ValidationError:
        print("axium-server: invalid civilization metadata", file=sys.stderr)
        return 1
    except (OSError, ValueError, PersistenceError, sqlite3.Error, WorldInUse) as error:
        print(f"axium-server: {error}", file=sys.stderr)
        return 1
    return 0
