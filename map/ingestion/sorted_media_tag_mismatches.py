"""Derivative mismatch artifacts for sorted-media metadata reports.

CSV column definitions are owned by :mod:`map.ingestion.sorted_media_tag_mismatch_rows`.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Mapping

from map.ingestion.sorted_media_tag_mismatch_values import (
    format_percent as _format_percent,
)
from map.ingestion.sorted_media_tag_mismatch_rows import (
    TAG_MISMATCH_COLUMNS as _TAG_MISMATCH_COLUMNS,
    sorted_tag_mismatch_rows,
)
from map.ingestion.value_helpers import (
    mapping_or_empty as _mapping_value,
    report_text as _text_value,
)
from scripts.json_helpers import write_json


def build_sorted_media_tag_mismatch_report(
    metadata_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Return flattened mismatch rows from a sorted-media metadata report."""

    summary = dict(metadata_report.get("summary") or {})
    set_summary = dict(summary.get("set_validation") or {})
    rows = sorted_tag_mismatch_rows(metadata_report)
    return {
        "schema_version": 1,
        "source": dict(metadata_report.get("source") or {}),
        "flagged_count": len(rows),
        "ready_set_count": int(set_summary.get("ready_set_count") or 0),
        "review_needed_set_count": int(set_summary.get("review_needed_set_count") or 0),
        "rows": rows,
    }


def write_sorted_media_tag_mismatch_reports(
    metadata_report: Mapping[str, Any],
    output_stem: str | Path,
) -> dict[str, Path]:
    """Write JSON, CSV, and Markdown mismatch artifacts beside the metadata report."""

    stem = Path(output_stem)
    report = build_sorted_media_tag_mismatch_report(metadata_report)
    paths = {
        "json": stem.with_suffix(".json"),
        "csv": stem.with_suffix(".csv"),
        "md": stem.with_suffix(".md"),
    }
    write_json(paths["json"], report, create_parents=True, sort_keys=True)
    _write_tag_mismatch_csv(paths["csv"], report["rows"])
    _write_tag_mismatch_markdown(paths["md"], metadata_report, report)
    return paths


def _write_tag_mismatch_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write mismatch rows using the stable report column order.

    Args:
        path: Destination CSV path.
        rows: Flattened mismatch records to serialize.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_TAG_MISMATCH_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _write_tag_mismatch_markdown(
    path: Path,
    metadata_report: Mapping[str, Any],
    mismatch_report: Mapping[str, Any],
) -> None:
    """Write the operator-facing Markdown summary for mismatch rows.

    Args:
        path: Destination Markdown path.
        metadata_report: Source sorted metadata report used for provenance.
        mismatch_report: Flattened mismatch report containing summary counts and rows.
    """

    source = _mapping_value(metadata_report.get("source"))
    source_uri = _text_value(source.get("uri"))
    rows = mismatch_report.get("rows")
    if not isinstance(rows, list):
        rows = []
    lines = [
        "# Sorted Media Tag Mismatches",
        "",
        f"Source: `{source_uri}`",
        "",
        f"Flagged sets: {int(mismatch_report.get('flagged_count') or 0)}",
        "",
        f"Ready sets: {int(mismatch_report.get('ready_set_count') or 0)}",
        (f"Review-needed sets: {int(mismatch_report.get('review_needed_set_count') or 0)}"),
        "",
        (
            "| relative_set_path | path_block | path_block_pct | gps_block | "
            "gps_block_pct | gps_suggested_block | gps_suggested_pct | "
            "gps_block_percentages | split_blocks | split_sections | "
            "split_plan | review_action | asset_class | finding_category | "
            "priority | message |"
        ),
        (
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
            "--- | --- | --- | --- |"
        ),
    ]
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        columns = [
            "relative_set_path",
            "path_block",
            "path_block_percent",
            "gps_block",
            "gps_block_percent",
            "gps_suggested_block",
            "gps_suggested_block_percent",
            "gps_block_percentages",
            "split_candidate_blocks",
            "split_candidate_sections",
            "split_candidate_plan_status",
            "review_action",
            "asset_class",
            "finding_category",
            "priority",
            "message",
        ]
        lines.append(
            "| " + " | ".join(_markdown_row_cell(row, column) for column in columns) + " |"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _markdown_cell(value: Any) -> str:
    """Escape one value for a single-line Markdown table cell.

    Args:
        value: Report value to normalize and escape.

    Returns:
        A single-line cell with Markdown pipe and backslash escaping.
    """

    return _text_value(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _markdown_row_cell(row: Mapping[str, Any], column: str) -> str:
    """Render one mismatch row field using column-specific formatting.

    Args:
        row: Flattened mismatch record.
        column: Column name selected for the Markdown table.

    Returns:
        Escaped cell text, with percentages formatted to one decimal place.
    """

    value = row.get(column)
    if column.endswith("_percent"):
        value = _format_percent(value)
    return _markdown_cell(value)


__all__ = [
    "build_sorted_media_tag_mismatch_report",
    "write_sorted_media_tag_mismatch_reports",
]
