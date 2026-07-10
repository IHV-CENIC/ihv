"""Build operator-facing review-table artifacts for unsorted intake reports.

The helpers in this module convert the full unsorted intake report into
compact Markdown, CSV, editable decision CSV, and JSON artifacts.  Dagster
surfaces the Markdown preview in materialization metadata while operators use
the CSV files to review unresolved block assignments and preserve decisions
across regenerated reports.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.report_sets import report_source
from map.ingestion.review_table_cells import markdown_table_cell
from map.ingestion.review_table_decision_sheet import (
    REVIEW_DECISION_COLUMNS,
    REVIEW_SHEET_COLUMNS,
    load_existing_review_decisions,
    review_sheet_rows,
    without_ignored_review_rows,
)
from map.ingestion.review_table_rows import (
    REVIEW_TABLE_COLUMNS,
    build_review_rows,
)
from map.ingestion.review_table_summary import summarize_review_rows
from scripts.json_helpers import write_json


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
        OSError: If any artifact path cannot be created or written.

    Example:
        >>> result = write_unsorted_review_table_artifacts("report.json", "review-table")
        >>> result["summary"]["row_count"]
        0
    """

    report_file = Path(report_path)
    base_path = Path(output_base_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    table = build_unsorted_review_table(report)
    markdown_path = base_path.with_suffix(".md")
    csv_path = base_path.with_suffix(".csv")
    review_csv_path = base_path.with_name(f"{base_path.name}-decisions").with_suffix(".csv")
    json_path = base_path.with_suffix(".json")
    existing_decisions = load_existing_review_decisions(review_csv_path)
    table = without_ignored_review_rows(table, existing_decisions)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(render_review_table_markdown(table), encoding="utf-8")
    _write_csv(csv_path, table["rows"], REVIEW_TABLE_COLUMNS)
    _write_csv(
        review_csv_path,
        review_sheet_rows(table["rows"], existing_decisions),
        REVIEW_SHEET_COLUMNS,
    )
    write_json(json_path, table, create_parents=True, sort_keys=True)
    return {
        "markdown_path": str(markdown_path),
        "csv_path": str(csv_path),
        "review_csv_path": str(review_csv_path),
        "json_path": str(json_path),
        "summary": table["summary"],
        "preview": render_review_table_markdown(table, row_limit=20),
    }


def render_review_table_markdown(
    table: Mapping[str, Any],
    *,
    row_limit: int | None = None,
) -> str:
    """Render a Markdown review table preview.

    Args:
        table: Table payload returned by :func:`build_unsorted_review_table`.
        row_limit: Optional maximum number of rows to include in the rendered
            table.  When provided and rows are omitted, a footer notes the
            preview count.

    Returns:
        A Markdown document with summary counts and compact review rows.
    """

    rows = list(table.get("rows") or [])
    visible_rows = rows[:row_limit] if row_limit is not None else rows
    summary = dict(table.get("summary") or {})
    lines = [
        "# Unsorted Media Review Table",
        "",
        f"- Rows: {int(summary.get('row_count', 0)):,}",
        f"- Source sets: {int(summary.get('source_set_count', 0)):,}",
        (
            f"- Needs review: {_row_count_text(summary.get('review_row_count', 0))} / "
            f"{_source_set_count_text(summary.get('review_source_set_count', 0))}"
        ),
        (
            f"- Ready: {_row_count_text(summary.get('ready_row_count', 0))} / "
            f"{_source_set_count_text(summary.get('ready_source_set_count', 0))}"
        ),
        *_extra_summary_lines(summary),
        "",
        (
            "| Priority | Set | Dupes | Source | Type | 1st timestamp | Last timestamp | "
            "Asset class | Status | Categories | Block | Suggested | GPS | "
            "Avg alt (m) | Geometry | Destination | Reasons |"
        ),
        (
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
            "---: | ---: | --- | --- | --- |"
        ),
    ]
    for item in visible_rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    markdown_table_cell(item["priority"]),
                    markdown_table_cell(item["relative_set_path"]),
                    markdown_table_cell(_duplicate_markdown_cell(item)),
                    markdown_table_cell(item["source"]),
                    markdown_table_cell(item["type"]),
                    markdown_table_cell(item["first_timestamp"]),
                    markdown_table_cell(item["last_timestamp"]),
                    markdown_table_cell(item["asset_class"]),
                    markdown_table_cell(item["sorting_status"]),
                    markdown_table_cell(item["review_categories"]),
                    markdown_table_cell(item["block_id"]),
                    markdown_table_cell(item["suggested_block_id"]),
                    markdown_table_cell(item["gps_point_count"]),
                    markdown_table_cell(item["average_altitude_m"]),
                    markdown_table_cell(item["capture_geometry"]),
                    markdown_table_cell(item["destination_uri"]),
                    markdown_table_cell(item["reasons"]),
                ]
            )
            + " |"
        )
    if row_limit is not None and len(rows) > row_limit:
        lines.extend(["", f"_Showing {row_limit} of {len(rows):,} rows._"])
    return "\n".join(lines) + "\n"


def _extra_summary_lines(summary: Mapping[str, Any]) -> list[str]:
    """Return optional summary bullets for multi-row and route-boundary evidence."""

    lines = []
    multi_row_source_set_count = int(summary.get("multi_row_source_set_count", 0))
    if multi_row_source_set_count:
        lines.append(f"- Multi-row source sets: {multi_row_source_set_count:,}")
    lines.extend(_route_boundary_summary_lines(summary))
    return lines


def _route_boundary_summary_lines(summary: Mapping[str, Any]) -> list[str]:
    """Return compact route-boundary summary bullets when present."""

    route_row_count = int(summary.get("route_boundary_best_fit_row_count", 0))
    if not route_row_count:
        return []
    route_set_count = summary.get("route_boundary_best_fit_source_set_count", 0)
    lines = [
        (
            f"- Route-boundary best fits: {_row_count_text(route_row_count)} / "
            f"{_source_set_count_text(route_set_count)}"
        )
    ]
    big_row_count = int(summary.get("big_route_boundary_best_fit_row_count", 0))
    if big_row_count:
        big_set_count = summary.get("big_route_boundary_best_fit_source_set_count", 0)
        lines.append(
            (
                f"- Big route-boundary best fits: {_row_count_text(big_row_count)} / "
                f"{_source_set_count_text(big_set_count)}"
            )
        )
    block_line = _big_route_boundary_block_summary(summary)
    if block_line:
        lines.append(f"- Big route-boundary best fits by block: {block_line}")
    return lines


def _big_route_boundary_block_summary(summary: Mapping[str, Any]) -> str:
    """Return a block-by-block row/source-set summary for Big route best fits."""

    row_counts = dict(summary.get("big_route_boundary_best_fit_rows_by_block") or {})
    set_counts = dict(summary.get("big_route_boundary_best_fit_source_sets_by_block") or {})
    parts = []
    for block_id, row_count in sorted(row_counts.items()):
        source_set_count = int(set_counts.get(block_id, 0))
        parts.append(
            f"{block_id}: {_row_count_text(row_count)} / "
            f"{_source_set_count_text(source_set_count)}"
        )
    return "; ".join(parts)


def _source_set_count_text(value: Any) -> str:
    """Return a pluralized source-set count."""

    count = int(value or 0)
    label = "source set" if count == 1 else "source sets"
    return f"{count:,} {label}"


def _row_count_text(value: Any) -> str:
    """Return a pluralized row count."""

    count = int(value or 0)
    label = "row" if count == 1 else "rows"
    return f"{count:,} {label}"


def _duplicate_markdown_cell(item: Mapping[str, Any]) -> str:
    """Return a compact duplicate-set label for Markdown previews."""

    count = str(item.get("duplicate_set_count") or "")
    index = str(item.get("duplicate_set_index") or "")
    if not count or not index:
        return ""
    block_id = str(item.get("duplicate_set_block_id") or "")
    same_block = str(item.get("duplicate_set_same_block") or "")
    suffix = f" same block {block_id}" if same_block == "yes" and block_id else ""
    return f"{index}/{count}{suffix}"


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
    "REVIEW_DECISION_COLUMNS",
    "REVIEW_SHEET_COLUMNS",
    "build_unsorted_review_table",
    "render_review_table_markdown",
    "write_unsorted_review_table_artifacts",
]
