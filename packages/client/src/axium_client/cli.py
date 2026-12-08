"""JSON command line for player workflows; process credentials stay out of argv."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from axium_client.client import Client
from axium_client.config import load_config
from axium_client.transport import JSON, ClientError, Object


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="axium",
        description="Manage one trusted Axium civilization through its player HTTP API.",
    )
    parser.add_argument("--url", help="server URL (AXIUM_URL; default http://127.0.0.1:8000)")
    parser.add_argument(
        "--token-file", type=Path, help="bearer token file (AXIUM_TOKEN_FILE or AXIUM_TOKEN)"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds; requests are not retried",
    )
    groups = parser.add_subparsers(dest="group", required=True)
    groups.add_parser("observe", help="current home observation; no remote entity lookup")
    groups.add_parser("targets", help="currently eligible local deployment targets")
    software = groups.add_parser("software", help="immutable controller catalog").add_subparsers(
        dest="action", required=True
    )
    software.add_parser("list")
    publish = software.add_parser("publish", help="publish exact standalone .py source bytes")
    publish.add_argument("source", type=Path)
    publish.add_argument("--identity", required=True)
    publish.add_argument("--version", required=True)
    publish.add_argument("--memory-schema", required=True)
    deployments = groups.add_parser(
        "deployments", help="local installation and administrative receipts"
    ).add_subparsers(dest="action", required=True)
    deployments.add_parser("list")
    for action in ("install", "replace", "remove"):
        operation = deployments.add_parser(action)
        operation.add_argument("entity_id", type=int)
        operation.add_argument(
            "--operation-id", help="stable ID for explicitly retrying the identical request"
        )
        if action != "remove":
            operation.add_argument("--identity", required=True)
            operation.add_argument("--version", required=True)
            operation.add_argument("--memory-mode", choices=("reset", "retain"), required=True)
            operation.add_argument(
                "--memory-file", type=Path, help="replacement JSON memory; reset only"
            )
    backlog = groups.add_parser(
        "backlog", help="player notes, distinct from Axium development queues"
    ).add_subparsers(dest="action", required=True)
    backlog.add_parser("list")
    show = backlog.add_parser("show")
    show.add_argument("entry_id")
    close = backlog.add_parser("close")
    close.add_argument("entry_id")
    for action in ("create", "update"):
        note = backlog.add_parser(action)
        if action == "create":
            note.add_argument(
                "--entry-id", help="stable ID for explicitly retrying the desired note"
            )
        else:
            note.add_argument("entry_id")
        note.add_argument("--title", required=True)
        note.add_argument("--description", default="")
        note.add_argument("--status", choices=("open", "closed"), default="open")
        note.add_argument(
            "--reference", action="append", default=[], help="player-authored reference; repeatable"
        )
    operations = groups.add_parser(
        "ops", help="operator privileges controlling logical tick execution"
    ).add_subparsers(dest="action", required=True)
    for action in ("status", "pause", "resume", "step"):
        operations.add_parser(action)
    interval = operations.add_parser("interval")
    interval.add_argument("seconds", type=float)
    return parser


def _run(client: Client, args: argparse.Namespace) -> Object:
    if args.group == "observe":
        return client.observation()
    if args.group == "targets":
        return client.targets()
    if args.group == "software":
        if args.action == "list":
            return client.software()
        return client.publish(
            args.identity, args.version, args.source.read_bytes(), memory_schema=args.memory_schema
        )
    if args.group == "deployments":
        if args.action == "list":
            return client.deployments()
        if args.action == "remove":
            return client.deploy(
                "remove", args.entity_id, memory_mode="reset", operation_id=args.operation_id
            )
        if args.memory_file is not None and args.memory_mode != "reset":
            raise ClientError("invalid_request", "--memory-file requires --memory-mode reset")
        memory = (
            None
            if args.memory_file is None
            else cast(JSON, json.loads(args.memory_file.read_text(encoding="utf-8")))
        )
        return client.deploy(
            args.action,
            args.entity_id,
            identity=args.identity,
            version=args.version,
            memory_mode=args.memory_mode,
            memory=memory,
            operation_id=args.operation_id,
        )
    if args.group == "backlog":
        if args.action == "list":
            return client.backlog()
        if args.action == "show":
            return client.backlog_entry(args.entry_id)
        if args.action == "close":
            return client.close_backlog(args.entry_id)
        return client.put_backlog(
            title=args.title,
            description=args.description,
            status=args.status,
            references=tuple(args.reference),
            entry_id=args.entry_id,
        )
    operations = {
        "status": client.status,
        "pause": client.pause,
        "resume": client.resume,
        "step": client.step,
    }
    if args.action == "interval":
        return client.set_interval(args.seconds)
    return operations[args.action]()


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        config = load_config(url=args.url, token_file=args.token_file, timeout=args.timeout)
        result = _run(Client.from_config(config), args)
    except ClientError as error:
        print(json.dumps(error.as_dict(), sort_keys=True), file=sys.stderr)
        if error.status is not None:
            return 4
        return 3 if error.code in ("connection_failed", "invalid_response") else 2
    except (OSError, ValueError, UnicodeError, RecursionError):
        # Local file errors can contain private paths/source; keep stderr structured.
        print(
            json.dumps(
                {
                    "error": "invalid_input",
                    "message": "Cannot read valid local input",
                    "status": None,
                }
            ),
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False))
    return 0
