"""Compose shared CLI plumbing for UgCS route export commands.

Boundary and summary entrypoints retain their command-specific options and rendering while
this module owns their common parser setup, source resolution, and empty-source error.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from GIS.scripts.ugcs_route_outputs import DEFAULT_ROUTE_OUTPUT_DIR
from GIS.scripts.ugcs_route_points import add_coordinate_unit_argument
from GIS.scripts.ugcs_route_source_arguments import add_source_arguments
from GIS.scripts.ugcs_route_sources import SourcePayload, load_sources


def build_route_export_parser(
    *,
    description: str,
    output_help: str,
) -> argparse.ArgumentParser:
    """Build a parser with shared UgCS source, output, and coordinate options.

    Args:
        description: Command summary shown in CLI help.
        output_help: Command-specific description of the shared output directory.

    Returns:
        Parser ready for the caller to add command-specific options.
    """

    parser = argparse.ArgumentParser(description=description)
    add_source_arguments(parser)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_ROUTE_OUTPUT_DIR,
        help=f"{output_help} (default: {DEFAULT_ROUTE_OUTPUT_DIR}).",
    )
    add_coordinate_unit_argument(parser)
    return parser


def parse_route_export_sources(
    parser: argparse.ArgumentParser,
    argv: Sequence[str] | None = None,
) -> tuple[argparse.Namespace, list[SourcePayload]]:
    """Parse one UgCS export command and load its selected JSON sources.

    Args:
        parser: Parser containing shared and command-specific options.
        argv: Optional arguments excluding the executable name.

    Returns:
        The parsed arguments and deterministic local or S3 source payloads.

    Raises:
        SystemExit: If argument parsing fails or the selected source contains no UgCS JSON.
        RuntimeError: If an AWS CLI listing or object read fails.
    """

    args = parser.parse_args(argv)
    sources = load_sources(
        input_path=args.input,
        s3_uri=args.s3_uri,
        endpoint_url=args.endpoint_url,
        aws_cli=args.aws_cli,
    )
    if not sources:
        parser.error("No UgCS JSON source files found")
    return args, sources


__all__ = ["build_route_export_parser", "parse_route_export_sources"]
