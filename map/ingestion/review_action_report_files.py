"""File helpers for sorting review-action workflow reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from scripts.json_helpers import load_json_object, write_json


def load_review_action_source_report(report_path: str | Path) -> tuple[Path, dict[str, Any]]:
    """Load the source report used by a review-action workflow.

    Dagster publishes the current intake report at the configured stable path.

    Args:
        report_path: Requested source report path.

    Returns:
        Resolved report path and parsed JSON payload.

    Raises:
        OSError: If the resolved report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
        ValueError: If the report is not an object.
    """

    report_file = Path(report_path)
    return report_file, load_json_object(report_file)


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
    "review_action_report_stem",
    "write_amended_review_action_report",
]
