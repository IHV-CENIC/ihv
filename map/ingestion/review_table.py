"""Build operator-facing review-table artifacts for unsorted intake reports.

The helpers in this module convert the full unsorted intake report into
compact Markdown, CSV, editable decision CSV, and JSON artifacts. Decision-column definitions
live in :mod:`map.ingestion.review_table_decision_sheet`. Dagster surfaces the Markdown preview
in materialization metadata by calling this writer directly, while operators use the CSV files
to review unresolved block assignments and preserve decisions across regenerated reports.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.report_sets import report_source
from map.ingestion.review_table_decision_sheet import (
    REVIEW_SHEET_COLUMNS as _REVIEW_SHEET_COLUMNS,
    load_existing_review_decisions,
    review_sheet_rows,
    without_ignored_review_rows,
)
from map.ingestion.review_table_rows import (
    REVIEW_TABLE_COLUMNS,
    build_review_rows,
)
from map.ingestion.review_table_rendering import (
    render_review_table_markdown as _render_review_table_markdown,
)
from map.ingestion.review_table_summary import summarize_review_rows
from scripts.json_helpers import load_json_object, write_json


def build_unsorted_review_table(report: Mapping[str, Any]) -> dict[str, Any]:
    """Build compact operator review rows from an unsorted intake report.

    Args:
        report: Parsed unsorted intake report containing ``sets`` and an
            optional ``review_queue``.

    Returns:
        A serializable table payload with the source metadata, summary counts,
        column names, and sorted review rows.

    Example:
        >>> table = build_unsorted_review_table({"sets": [], "review_queue": []})
        >>> table["summary"]["row_count"]
        0
    """

    rows = build_review_rows(report)
    return {
        "schema_version": 1,
        "source": report_source(report),
        "summary": summarize_review_rows(rows),
        "columns": REVIEW_TABLE_COLUMNS,
        "rows": rows,
    }


def write_unsorted_review_table_artifacts(
    report_path: str | Path,
    output_base_path: str | Path,
) -> dict[str, Any]:
    """Write Markdown, CSV, editable-decision CSV, and JSON review artifacts.

    Args:
        report_path: Path to a JSON unsorted intake report.
        output_base_path: Base output path used to derive ``.md``, ``.csv``,
            ``-decisions.csv``, and ``.json`` artifact paths.

    Returns:
        A mapping containing the written artifact paths, table summary, and a
        Markdown preview suitable for Dagster materialization metadata.

    Raises:
        FileNotFoundError: If ``report_path`` does not exist.
        json.JSONDecodeError: If the report file is not valid JSON.
        ValueError: If the report is not an object.
        OSError: If any artifact path cannot be created or written.

    Example:
        >>> result = write_unsorted_review_table_artifacts("report.json", "review-table")
        >>> result["summary"]["row_count"]
        0
    """

    report_file = Path(report_path)
    base_path = Path(output_base_path)
    report = load_json_object(report_file)
    table = build_unsorted_review_table(report)
    markdown_path = base_path.with_suffix(".md")
    csv_path = base_path.with_suffix(".csv")
    review_csv_path = base_path.with_name(f"{base_path.name}-decisions").with_suffix(".csv")
    json_path = base_path.with_suffix(".json")
    existing_decisions = load_existing_review_decisions(review_csv_path)
    table = without_ignored_review_rows(table, existing_decisions)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(_render_review_table_markdown(table), encoding="utf-8")
    _write_csv(csv_path, table["rows"], REVIEW_TABLE_COLUMNS)
    _write_csv(
        review_csv_path,
        review_sheet_rows(table["rows"], existing_decisions),
        _REVIEW_SHEET_COLUMNS,
    )
    write_json(json_path, table, create_parents=True, sort_keys=True)
    return {
        "markdown_path": str(markdown_path),
        "csv_path": str(csv_path),
        "review_csv_path": str(review_csv_path),
        "json_path": str(json_path),
        "summary": table["summary"],
        "preview": _render_review_table_markdown(table, row_limit=20),
    }


def _write_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    columns: Sequence[str],
) -> None:
    """Write selected row columns to a CSV file.

    Args:
        path: Destination CSV path.
        rows: Row mappings to serialize.
        columns: Ordered CSV field names to write.

    Raises:
        OSError: If ``path`` cannot be opened or written.
    """

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows({column: item.get(column, "") for column in columns} for item in rows)


__all__ = [
    "build_unsorted_review_table",
    "write_unsorted_review_table_artifacts",
]
