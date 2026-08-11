"""Own shared local-or-S3 source arguments for UgCS route commands."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


DEFAULT_SOURCE_S3_URI = "s3://ihv-cenic/IHV_UPLOAD/GIS/ugcs-export-2026-06-24/"
DEFAULT_ENDPOINT_URL = "https://s3-west.nrp-nautilus.io"


def add_source_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the shared local-or-S3 UgCS source options to a CLI parser.

    Args:
        parser: Parser that owns the command-specific output and behavior options.
    """

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--input",
        type=Path,
        help="Local UgCS JSON file or directory of JSON files to read.",
    )
    source.add_argument(
        "--s3-uri",
        help=f"S3 prefix containing UgCS JSON exports, for example {DEFAULT_SOURCE_S3_URI}",
    )
    parser.add_argument(
        "--endpoint-url",
        default=os.environ.get("S3_ENDPOINT_URL"),
        help=(
            "Optional S3 endpoint URL. For this repo's Nautilus S3, use "
            f"{DEFAULT_ENDPOINT_URL}."
        ),
    )
    parser.add_argument(
        "--aws-cli",
        default=os.environ.get("MAP_AWS_CLI", "aws"),
        help="AWS CLI executable used for --s3-uri input.",
    )


__all__ = ["DEFAULT_ENDPOINT_URL", "DEFAULT_SOURCE_S3_URI", "add_source_arguments"]
