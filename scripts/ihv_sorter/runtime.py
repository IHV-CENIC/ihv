"""Runtime and bootstrap helpers for the unsorted-media sorter.

The helpers in this module resolve repository paths, parse command-line arguments, prepare the
local or S3 input context, and locate the exiftool runtime used during media analysis.
"""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

from map.ingestion.s3_scanner import parse_s3_uri
from .models import ExiftoolRuntime
from .reporting_paths import current_report_date
from .runtime_s3 import (
    aws_cli_base_cmd,
    aws_cli_json,
    list_s3_objects,
    resolve_sorter_input_context,
)


def repo_root_from_script() -> Path:
    """Return the repository root relative to this script.

    Returns:
        The workspace root directory that contains the sorter scripts.
    """
    return Path(__file__).resolve().parents[2]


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


def iso_utc_from_mtime(mtime_seconds: float) -> str:
    """Convert a POSIX mtime to an ISO-8601 UTC timestamp.

    Args:
        mtime_seconds: File modification time in seconds since the epoch.

    Returns:
        The timestamp formatted as an ISO-8601 UTC string.
    """
    return dt.datetime.fromtimestamp(mtime_seconds, tz=dt.timezone.utc).isoformat()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the sorter entrypoint.

    The parser wires repo-relative defaults for the unsorted-media root, block
    KML directory, and report date so the CLI can run without extra flags on a
    typical workstation setup.

    Returns:
        Parsed CLI arguments for one sorter invocation.
    """
    repo_root = repo_root_from_script()
    default_root = default_unsorted_root(repo_root)
    today = current_report_date()

    parser = argparse.ArgumentParser(description="Sort unsorted IHV media sets by GIS block")
    default_root_text = str(default_root)
    parser.add_argument(
        "--unsorted-root",
        type=str,
        default=default_root_text,
        help="Path to IHV_UPLOAD/_unsorted root, or s3://<bucket>/<prefix>",
    )
    parser.add_argument(
        "--kml-dir",
        type=Path,
        default=repo_root / "GIS" / "BLOCKS",
        help="Directory containing block KML files",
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
        help=(
            "Path to exiftool binary "
            "(default: resolve from PATH)"
        ),
    )
    parser.add_argument(
        "--s3-endpoint-url",
        default=None,
        help="Optional S3 endpoint URL override for s3:// mode (default: S3_ENDPOINT_URL env)",
    )
    return parser.parse_args()


def validate_sorter_paths(
    *,
    unsorted_root: Path,
    kml_dir: Path,
    s3_mode: bool,
) -> None:
    """Validate the sorter input and KML paths before processing.

    Args:
        unsorted_root: Resolved unsorted-media root.
        kml_dir: Directory containing block KML files.
        s3_mode: Whether the run is operating on S3-backed input and can skip
            the local unsorted-root directory check.

    Raises:
        SystemExit: If any required path is missing.
    """
    if not s3_mode and not unsorted_root.is_dir():
        raise SystemExit(f"Unsorted root not found: {unsorted_root}")
    if not kml_dir.is_dir():
        raise SystemExit(f"KML dir not found: {kml_dir}")


def resolve_exiftool_runtime(
    exiftool_arg: str | None,
    *,
    disable_exiftool: bool,
) -> ExiftoolRuntime:
    """Resolve the exiftool runtime configuration for the sorter.

    Args:
        exiftool_arg: Explicit exiftool path from the CLI.
        disable_exiftool: Whether embedded metadata extraction is disabled.

    Returns:
        Resolved exiftool runtime configuration, including whether metadata
        extraction stays enabled for the run.
    """
    exiftool_path = exiftool_arg or shutil.which("exiftool")

    use_exiftool = (not disable_exiftool) and (exiftool_path is not None)
    if disable_exiftool:
        print(
            (
                "INFO: embedded metadata disabled via --no-exiftool; "
                "using sidecar metadata only"
            ),
            file=sys.stderr,
        )
    elif exiftool_path is None:
        print(
            "WARN: exiftool not available in PATH; using sidecar metadata only",
            file=sys.stderr,
        )

    return ExiftoolRuntime(path=exiftool_path, enabled=use_exiftool)


def resolve_sorter_sources(source_args: list[str]) -> set[str]:
    """Normalize the requested source filters for sorter runs.

    Args:
        source_args: Raw ``--source`` values from the CLI.

    Returns:
        Lowercase source names to include, defaulting to the standard drone and
        camera sources when no filter was provided.
    """
    include_sources = {source.strip().lower() for source in source_args if source.strip()}
    return include_sources or {"i360", "m3m", "mini"}


__all__ = [
    "aws_cli_base_cmd",
    "aws_cli_json",
    "default_unsorted_root",
    "iso_utc_from_mtime",
    "list_s3_objects",
    "parse_args",
    "parse_s3_uri",
    "repo_root_from_script",
    "resolve_exiftool_runtime",
    "resolve_sorter_input_context",
    "resolve_sorter_sources",
    "validate_sorter_paths",
]
