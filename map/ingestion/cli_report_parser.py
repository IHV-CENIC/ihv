"""Build map-ingestion command parsers that consume prepared reports."""

from __future__ import annotations

import argparse


def add_report_command_parser(
    subcommands: argparse._SubParsersAction,
    command: str,
    *,
    help: str,
) -> argparse.ArgumentParser:
    """Create one command parser with its required input-report path.

    Args:
        subcommands: Map-ingestion subcommand registry receiving the parser.
        command: Stable subcommand name.
        help: Command summary shown in parent-parser help.

    Returns:
        Command parser with ``--report`` registered as a required argument.
    """

    parser = subcommands.add_parser(command, help=help)
    parser.add_argument("--report", required=True)
    return parser


__all__ = ["add_report_command_parser"]
