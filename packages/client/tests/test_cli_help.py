"""Every command, argument and option explains itself in --help."""

from __future__ import annotations

import argparse
from collections.abc import Iterator

from axium_client.cli import _parser


def _undocumented(parser: argparse.ArgumentParser, path: str) -> Iterator[str]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            listed = {choice.dest: choice.help for choice in action._choices_actions}
            for name, child in action.choices.items():
                if not (listed.get(name) or "").strip():
                    yield f"{path} {name}"
                if not (child.description or "").strip():
                    yield f"{path} {name} (description)"
                yield from _undocumented(child, f"{path} {name}")
        elif not (action.help or "").strip() or action.help == argparse.SUPPRESS:
            yield f"{path} {'/'.join(action.option_strings) or action.dest}"


def test_every_command_and_argument_has_help() -> None:
    assert list(_undocumented(_parser(), "axium")) == []


def test_help_check_reports_missing_text() -> None:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--plain")
    commands = parser.add_subparsers(dest="command")
    silent = commands.add_parser("silent")
    silent.add_argument("item")
    silent.add_subparsers(dest="inner").add_parser("deep").add_argument("--flag")

    assert list(_undocumented(parser, "tool")) == [
        "tool --plain",
        "tool silent",
        "tool silent (description)",
        "tool silent item",
        "tool silent deep",
        "tool silent deep (description)",
        "tool silent deep --flag",
    ]
