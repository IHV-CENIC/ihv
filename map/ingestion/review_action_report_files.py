"""File helpers for sorting review-action workflow reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from scripts.json_helpers import write_json


def load_review_action_source_report(report_path: str | Path) -> tuple[Path, dict[str, Any]]:
    """Load the source report used by a review-action workflow.

    The requested path is resolved through the dated full-report fallback before
    loading JSON, so Dagster jobs may point at the stable
    ``unsorted-media-intake-full.json`` name while the workflow consumes the
    newest dated full report.

    Args:
        report_path: Requested source report path.

    Returns:
        Resolved report path and parsed JSON payload.

    Raises:
        OSError: If the resolved report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
    """

    report_file = resolve_review_action_source_report(Path(report_path))
    return report_file, json.loads(report_file.read_text(encoding="utf-8"))


def write_amended_review_action_report(
    report_file: Path,
    report: Mapping[str, Any],
) -> Path:
    """Write the amended review-action report next to its source report.

    Args:
        report_file: Source report path used to derive the stable review-action filename.
        report: Amended report payload to write.

    Returns:
        Path to the generated review-action report.

    Raises:
        OSError: If the report cannot be written.
    """

    path = report_file.with_name(
        f"{review_action_report_stem(report_file)}.review-actions.json"
    )
    write_json(path, report, sort_keys=True)
    return path


def resolve_review_action_source_report(report_path: Path) -> Path:
    """Resolve the source report path used by the review-action workflow.

    Dagster often points at ``unsorted-media-intake-full.json`` while the actual full report is
    dated. This helper falls back to the newest dated full report and ignores previous
    review-action outputs so repeated runs do not recurse through generated artifacts.

    Args:
        report_path: Requested report path.

    Returns:
        Existing requested path, newest dated full-report path, or the original path when no
        fallback exists.
    """

    if report_path.exists():
        return report_path
    if report_path.name != "unsorted-media-intake-full.json":
        return report_path
    candidates = sorted(
        (
            path
            for path in report_path.parent.glob("unsorted-media-intake-full-*.json")
            if ".review-actions" not in path.name and ".tmp" not in path.name
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else report_path


def review_action_report_stem(report_file: Path) -> str:
    """Return a stable stem for generated review-action reports.

    Args:
        report_file: Source or generated report path.

    Returns:
        Filename stem with any previous ``.review-actions`` suffix removed.
    """

    stem = report_file.name.removesuffix(".json")
    while ".review-actions" in stem:
        stem = stem.split(".review-actions", 1)[0]
    return stem


__all__ = [
    "load_review_action_source_report",
    "resolve_review_action_source_report",
    "review_action_report_stem",
    "write_amended_review_action_report",
]
