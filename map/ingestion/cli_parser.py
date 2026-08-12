"""Compose the map-ingestion parser from direct command-family owners."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping

import map.ingestion.cli_catalog_report_commands as _catalog_report_commands
import map.ingestion.cli_dataset_commands as _dataset_commands
import map.ingestion.cli_derivative_commands as _derivative_commands
import map.ingestion.cli_intake_workflow_commands as _intake_workflow_commands
import map.ingestion.cli_reference_commands as _reference_commands
import map.ingestion.cli_sorted_media_commands as _sorted_media_commands
import map.ingestion.cli_unsorted_intake_commands as _unsorted_intake_commands

_Subcommands = argparse._SubParsersAction
_ParserBuilder = Callable[[_Subcommands], None]

_COMMAND_ORDER = (
    "register",
    "assets",
    "process",
    "publish",
    "search",
    "scan-s3",
    "ingest-sorted-s3",
    "metadata-report",
    "unsorted-intake",
    "spatial-classify",
    "asset-organize",
    "derivative-plan",
    "i360-stitch-jobs",
    "storage-locations",
    "stac-register",
    "publish-report",
    "sorting-approval-plan",
    "load-boundaries",
    "load-sensors",
    "migrate-gis-reference",
)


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
    builders = _collect_command_parsers(
        _dataset_commands.COMMAND_PARSERS,
        _catalog_report_commands.COMMAND_PARSERS,
        _sorted_media_commands.COMMAND_PARSERS,
        _unsorted_intake_commands.COMMAND_PARSERS,
        _intake_workflow_commands.COMMAND_PARSERS,
        _derivative_commands.COMMAND_PARSERS,
        _reference_commands.COMMAND_PARSERS,
    )
    for command in _COMMAND_ORDER:
        builders[command](subcommands)
    return parser


def _collect_command_parsers(
    *groups: Mapping[str, _ParserBuilder],
) -> dict[str, _ParserBuilder]:
    """Merge direct parser registries and reject missing or duplicate commands.

    Args:
        groups: Command-family parser registries to compose.

    Returns:
        One validated command-to-parser-builder mapping.

    Raises:
        RuntimeError: If owners register a duplicate or omit an ordered command.
    """

    builders: dict[str, _ParserBuilder] = {}
    for group in groups:
        duplicate_commands = builders.keys() & group.keys()
        if duplicate_commands:
            duplicate = ", ".join(sorted(duplicate_commands))
            raise RuntimeError(f"duplicate map-ingestion CLI parser owner: {duplicate}")
        builders.update(group)
    ordered_commands = set(_COMMAND_ORDER)
    if builders.keys() != ordered_commands:
        missing = ", ".join(sorted(ordered_commands - builders.keys())) or "none"
        unexpected = ", ".join(sorted(builders.keys() - ordered_commands)) or "none"
        raise RuntimeError(
            f"map-ingestion CLI parser registry mismatch: missing={missing}; "
            f"unexpected={unexpected}"
        )
    return builders


__all__ = ["build_parser"]
