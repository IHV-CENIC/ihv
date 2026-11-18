"""Compose the map-ingestion parser from direct command-family owners."""

from __future__ import annotations

import argparse

import ingestion.commands.cli_command_registry as _command_registry


def build_parser() -> argparse.ArgumentParser:
    """Build the map-ingestion CLI parser in its stable command order.

    Returns:
        Parser containing every command contributed by the direct command-family owners.
    """

    parser = argparse.ArgumentParser(
        description="Register, process, and publish map datasets."
    )
    parser.add_argument(
        "--store-root",
        default="map/.local-ingestion",
        help="Local catalog root used until S3/PostGIS/pgSTAC clients are wired in.",
    )
    parser.add_argument(
        "--store-kind",
        choices=("local", "live"),
        default="local",
        help="Catalog backend: local JSON files or live PostGIS/pgSTAC from env.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name in _command_registry.COMMAND_ORDER:
        _command_registry.COMMANDS[name].add_parser(subcommands)
    return parser


__all__ = ["build_parser"]
