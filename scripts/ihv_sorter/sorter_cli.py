"""Build the command-line contract for standalone unsorted-media sorter runs.

The entrypoint consumes the parser defined here, while run setup, discovery, inventory, and
GPS settings remain with their focused orchestration owners.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from scripts.ihv_sorter.reporting_paths import current_report_date


def default_unsorted_root(repo_root: Path) -> Path:
    """Choose the best local unsorted-media root available on this machine.

    Args:
        repo_root: Repository root used to probe in-repo S3 mounts.

    Returns:
        The first usable unsorted-media directory, or the preferred default path.
    """

    candidates = [
        Path.home() / "mnt" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted",
        repo_root / "splat" / "s3-mount" / "ihv-cenic" / "IHV_UPLOAD" / "_unsorted",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def build_argument_parser() -> argparse.ArgumentParser:
    """Build the sorter parser with repository-relative operational defaults.

    Returns:
        Parser for local or S3-backed sorter runs.
    """

    repo_root = Path(__file__).resolve().parents[2]
    default_root = default_unsorted_root(repo_root)
    today = current_report_date()

    parser = argparse.ArgumentParser(description="Sort unsorted IHV media sets by GIS block")
    parser.add_argument(
        "--unsorted-root",
        type=str,
        default=str(default_root),
        help="Path to IHV_UPLOAD/_unsorted root, or s3://<bucket>/<prefix>",
    )
    parser.add_argument(
        "--boundary-source",
        type=Path,
        default=repo_root / "GIS" / "IHV-2026-06-24.kmz",
        help="KMZ or KML source containing vineyard block boundaries",
    )
    parser.add_argument(
        "--date",
        default=today,
        help="Date string for report filename (default: today)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output report path (default: <IHV_UPLOAD>/SORTED <date>.txt)",
    )
    parser.add_argument(
        "--json-output",
        type=Path,
        default=None,
        help=(
            "Output JSON report path "
            "(default: unsorted_media_report.json beside the text report)"
        ),
    )
    parser.add_argument(
        "--progress-json-output",
        type=Path,
        default=None,
        help=(
            "Output progress JSON path "
            "(default: unsorted_media_progress.json beside the text report)"
        ),
    )
    parser.add_argument(
        "--previous-json",
        type=Path,
        default=None,
        help=(
            "Previous JSON report to diff against "
            "(default: reuse --json-output when it already exists)"
        ),
    )
    parser.add_argument(
        "--max-files-per-set",
        type=int,
        default=0,
        help="If >0, analyze at most this many files per set",
    )
    parser.add_argument(
        "--max-sets",
        type=int,
        default=0,
        help="If >0, analyze at most this many discovered sets",
    )
    parser.add_argument(
        "--sample-density",
        type=int,
        default=10,
        help="For ExifTool streams, keep every Nth GPS point (default: 10)",
    )
    parser.add_argument(
        "--max-points-per-file",
        type=int,
        default=500,
        help="Maximum sampled GPS points per file (default: 500)",
    )
    parser.add_argument(
        "--folder-density",
        type=int,
        default=10,
        help="Number of evenly spaced files to sample per folder-set (default: 10)",
    )
    parser.add_argument(
        "--force-sidecar-and-metadata",
        action="store_true",
        help=(
            "When folder sidecar GPS exists, also run per-file metadata extraction "
            "for sampled files"
        ),
    )
    parser.add_argument(
        "--source",
        action="append",
        default=[],
        help="Source(s) to include (repeatable): i360, m3m, mini",
    )
    parser.add_argument(
        "--no-exiftool",
        action="store_true",
        help="Disable embedded metadata extraction from media files",
    )
    parser.add_argument(
        "--exiftool",
        default=None,
        help="Path to exiftool binary (default: resolve from PATH)",
    )
    parser.add_argument(
        "--s3-endpoint-url",
        default=None,
        help="Optional S3 endpoint URL override for s3:// mode (default: S3_ENDPOINT_URL env)",
    )
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for one sorter invocation.

    Args:
        argv: Optional arguments excluding the executable name.

    Returns:
        Parsed sorter settings with repository-relative defaults.
    """

    return build_argument_parser().parse_args(argv)


__all__ = [
    "build_argument_parser",
    "default_unsorted_root",
    "parse_args",
]
