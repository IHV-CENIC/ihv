"""Path and source helpers for the unsorted-media sorter."""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from scripts.ihv_sorter.models import S3Context, SorterOutputPaths


def current_report_date() -> str:
    """Return the current report date in the Pacific time zone.

    Returns:
        The current date formatted as ``YYYY-MM-DD``.
    """
    pacific = ZoneInfo("America/Los_Angeles")
    return dt.datetime.now(pacific).date().isoformat()


def disambiguate_output_path(output_path: Path) -> Path:
    """Pick a non-colliding output path by appending a numeric suffix.

    Args:
        output_path: Desired output path.

    Returns:
        The original path when unused, otherwise a numbered sibling path.
    """
    if not output_path.exists():
        return output_path

    suffix = output_path.suffix
    stem = output_path.stem
    parent = output_path.parent
    counter = 2
    while True:
        candidate = parent / f"{stem} {counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def resolve_output_paths(
    args: argparse.Namespace,
    *,
    unsorted_root: Path,
    s3_mode: bool,
) -> SorterOutputPaths:
    """Resolve the report, JSON, and progress output paths for a run.

    Args:
        args: Parsed CLI arguments.
        unsorted_root: Root directory for unsorted media.
        s3_mode: Whether the run is operating against S3-backed media.

    Returns:
        The resolved output path bundle.
    """
    if args.output is not None:
        output_path = args.output
    elif s3_mode:
        output_path = Path.cwd() / f"SORTED_{args.date}.txt"
    else:
        output_path = unsorted_root / f"SORTED_{args.date}.txt"

    if args.output is None:
        output_path = disambiguate_output_path(output_path)

    if args.json_output is not None:
        json_output_path = args.json_output
    elif s3_mode:
        json_output_path = Path.cwd() / "unsorted_media_report.json"
    else:
        json_output_path = unsorted_root / "unsorted_media_report.json"

    if args.progress_json_output is not None:
        progress_output_path = args.progress_json_output
    elif s3_mode:
        progress_output_path = Path.cwd() / "unsorted_media_progress.json"
    else:
        progress_output_path = output_path.parent / "unsorted_media_progress.json"

    previous_json_path = args.previous_json
    if previous_json_path is None and json_output_path.exists():
        previous_json_path = json_output_path

    return SorterOutputPaths(
        report_text_path=output_path,
        json_report_path=json_output_path,
        progress_report_path=progress_output_path,
        previous_json_path=previous_json_path,
    )


def build_source_payload(
    unsorted_root: Path,
    s3ctx: S3Context | None,
) -> dict[str, Any]:
    """Build the source block for progress and JSON reports.

    Args:
        unsorted_root: Root directory for unsorted media.
        s3ctx: Optional S3 context for remote runs.

    Returns:
        A serializable mapping describing the source of the current run.
    """
    if s3ctx is not None:
        return {
            "mode": "s3",
            "bucket": s3ctx.bucket,
            "prefix": s3ctx.prefix,
            "endpoint_url": s3ctx.endpoint_url,
        }
    return {
        "mode": "filesystem",
        "path": str(unsorted_root),
    }


__all__ = [
    "build_source_payload",
    "current_report_date",
    "disambiguate_output_path",
    "resolve_output_paths",
]

# End of module.
