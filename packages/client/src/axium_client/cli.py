"""JSON command line for player workflows; process credentials stay out of argv."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from axium_client.client import Client
from axium_client.config import load_config
from axium_client.transport import JSON, ClientError, Object


def _command(
    commands: argparse._SubParsersAction[argparse.ArgumentParser], name: str, summary: str
) -> argparse.ArgumentParser:
    """Add a subcommand whose one-line summary also heads its own --help."""
    return commands.add_parser(name, help=summary, description=summary)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="axium",
        description=(
            "Play an Axium world from the command line: read what your home base sees, "
            "publish controllers, deploy them and control the clock. "
            "Put --url, --token-file, --allow-insecure-http and --timeout before the command name."
        ),
    )
    parser.add_argument(
        "--url",
        help=(
            "server URL (HTTPS required outside loopback unless --allow-insecure-http); "
            "overrides AXIUM_URL (default http://127.0.0.1:8000)"
        ),
    )
    parser.add_argument(
        "--token-file",
        type=Path,
        help=(
            "file holding the server's management token; overrides AXIUM_TOKEN_FILE, "
            "and either file is used in preference to the AXIUM_TOKEN variable"
        ),
    )
    parser.add_argument(
        "--allow-insecure-http",
        action="store_true",
        default=None,
        help=(
            "allow plain HTTP to a server on another machine; the management token "
            "then crosses the network unencrypted. Same as AXIUM_ALLOW_INSECURE_HTTP=1"
        ),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="timeout in seconds for each socket operation (default 30); no overall deadline",
    )
    groups = parser.add_subparsers(dest="group", required=True)
    _command(groups, "observe", "print what your home base can see and knows right now")
    _command(
        groups,
        "targets",
        "list the entities you can deploy to now: your base and your units on or next to it",
    )
    software = _command(
        groups, "software", "list published controller versions or publish a new one"
    ).add_subparsers(dest="action", required=True)
    _command(software, "list", "list every published controller version")
    publish = _command(
        software, "publish", "upload one Python controller file under a name and version"
    )
    publish.add_argument(
        "source", type=Path, help="path to the controller's .py file on this machine"
    )
    publish.add_argument(
        "--identity",
        required=True,
        help="name for this controller, such as my-gatherer (1 to 64 letters, digits, . _ -)",
    )
    publish.add_argument(
        "--version",
        required=True,
        help="version label, such as 1 or 2; a published version can never be changed",
    )
    publish.add_argument(
        "--memory-schema",
        required=True,
        help=(
            "label for the memory format this version reads and writes, such as "
            "my-gatherer-v1; versions that share it can take over each other's memory"
        ),
    )
    deployments = _command(
        groups,
        "deployments",
        "attach a published controller to an entity, detach one, or list past changes",
    ).add_subparsers(dest="action", required=True)
    _command(deployments, "list", "list the starting controllers and every deployment you made")
    summaries = {
        "install": "attach a published controller to an entity that has none",
        "replace": "swap the controller on an entity for another published version",
        "remove": "detach the controller from an entity and discard its memory",
    }
    for action in ("install", "replace", "remove"):
        operation = _command(deployments, action, summaries[action])
        operation.add_argument(
            "entity_id", type=int, help="numeric ID of the entity, as shown by 'axium targets'"
        )
        operation.add_argument(
            "--operation-id",
            help=(
                "your own name for this request (1 to 64 letters, digits, . _ -); sending "
                "the same request again with the same ID returns the first result instead "
                "of deploying twice (default: a random ID, printed in the output)"
            ),
        )
        if action != "remove":
            operation.add_argument(
                "--identity", required=True, help="name of the published controller"
            )
            operation.add_argument(
                "--version", required=True, help="published version of that controller"
            )
            operation.add_argument(
                "--memory-mode",
                choices=("reset",) if action == "install" else ("reset", "retain"),
                required=True,
                help=(
                    "reset starts the controller with null memory or --memory-file"
                    if action == "install"
                    else "reset starts fresh, retain keeps the entity's current memory"
                ),
            )
            operation.add_argument(
                "--memory-file",
                type=Path,
                help=(
                    "JSON file holding the controller's starting memory; only with "
                    "--memory-mode reset (default: null)"
                ),
            )
    backlog = _command(
        groups, "backlog", "keep short notes about your civilization on the server"
    ).add_subparsers(dest="action", required=True)
    _command(backlog, "list", "list every note, open and closed")
    show = _command(backlog, "show", "print one note")
    show.add_argument("entry_id", help="ID of the note")
    close = _command(backlog, "close", "mark a note closed using its last fetched fields")
    close.add_argument("entry_id", help="ID of the note")
    summaries = {
        "create": "create a note or repeat a create with the same ID and content",
        "update": "change one or more fields on an existing note, keeping the rest",
    }
    for action in ("create", "update"):
        note = _command(backlog, action, summaries[action])
        creating = action == "create"
        if creating:
            note.add_argument(
                "--entry-id",
                help=(
                    "ID for the note (1 to 64 letters, digits, . _ -). "
                    "The default is a random ID printed on stderr before sending. "
                    "Reuse the ID and content to retry."
                ),
            )
        else:
            note.add_argument("entry_id", help="ID of the note to update")
        note.add_argument("--title", required=creating, help="one-line title, 1 to 200 characters")
        note.add_argument(
            "--description",
            default="" if creating else None,
            help="longer text, up to 4000 characters",
        )
        note.add_argument(
            "--status",
            choices=("open", "closed"),
            default="open" if creating else None,
            help="whether the note still needs attention (new notes default to open)",
        )
        refs = note.add_mutually_exclusive_group()
        refs.add_argument(
            "--reference",
            action="append",
            help=(
                "replace the references with free text such as tick:42, up to 200 "
                "characters each. Repeat the option for up to 32 references"
            ),
        )
        if not creating:
            refs.add_argument(
                "--clear-references",
                dest="reference",
                action="store_const",
                const=(),
                help="remove all references",
            )
    operations = _command(
        groups, "ops", "show or control the world's clock: status, pause, resume, step, interval"
    ).add_subparsers(dest="action", required=True)
    summaries = {
        "status": "print whether the world is running or paused, and its current tick",
        "pause": "stop the clock after any tick in progress finishes",
        "resume": "start the clock; the next tick happens one interval from now",
        "step": "advance a paused world by exactly one tick",
    }
    for action in ("status", "pause", "resume", "step"):
        _command(operations, action, summaries[action])
    interval = _command(
        operations, "interval", "set how many seconds a running world waits between ticks"
    )
    interval.add_argument(
        "seconds", type=float, help="seconds between ticks, from 0.01 to 86400 (one day)"
    )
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
        if args.action == "create":
            entry_id = args.entry_id
            if entry_id is None:
                entry_id = uuid.uuid4().hex
                print(json.dumps({"entry_id": entry_id}), file=sys.stderr, flush=True)
            return client.create_backlog(
                entry_id,
                title=args.title,
                description=args.description,
                status=args.status,
                references=tuple(args.reference or ()),
            )
        return client.update_backlog(
            args.entry_id,
            title=args.title,
            description=args.description,
            status=args.status,
            references=tuple(args.reference) if args.reference is not None else None,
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
        config = load_config(
            url=args.url,
            token_file=args.token_file,
            timeout=args.timeout,
            allow_insecure_http=args.allow_insecure_http,
        )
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
    # JSON escapes preserve Unicode even when stdout can only encode ASCII.
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0
