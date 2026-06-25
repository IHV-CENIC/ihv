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
from map.ingestion.review_table_rows import (
    REVIEW_TABLE_COLUMNS,
    build_review_rows,
    summarize_review_rows,
)
from scripts.json_helpers import write_json


REVIEW_DECISION_COLUMNS = [
    "review_action",
    "reviewed_block_id",
    "reviewed_by",
    "review_notes",
]

REVIEW_SHEET_COLUMNS = [
    *REVIEW_DECISION_COLUMNS,
    *REVIEW_TABLE_COLUMNS,
]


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
        >>> sorted(result["summary"])
        ['ready_row_count', 'review_row_count', 'row_count']
    """

    report_file = Path(report_path)
    base_path = Path(output_base_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    table = build_unsorted_review_table(report)
    markdown_path = base_path.with_suffix(".md")
    csv_path = base_path.with_suffix(".csv")
    review_csv_path = base_path.with_name(f"{base_path.name}-decisions").with_suffix(".csv")
    json_path = base_path.with_suffix(".json")
    existing_decisions = _existing_decisions(review_csv_path)
    table = _without_ignored_rows(table, existing_decisions)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(render_review_table_markdown(table), encoding="utf-8")
    _write_csv(csv_path, table["rows"], REVIEW_TABLE_COLUMNS)
    _write_csv(
        review_csv_path,
        _review_sheet_rows(table["rows"], existing_decisions),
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
        f"- Needs review: {int(summary.get('review_row_count', 0)):,}",
        f"- Ready: {int(summary.get('ready_row_count', 0)):,}",
        "",
        (
            "| Priority | Set | Source | Type | 1st timestamp | Last timestamp | "
            "Asset class | Status | Categories | Block | Suggested | GPS | "
            "Avg alt (m) | Geometry | Destination | Reasons |"
        ),
        (
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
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


def _existing_decisions(path: Path) -> dict[str, dict[str, str]]:
    """Load previous operator decisions from an editable decision CSV.

    Args:
        path: Decision CSV path derived from the review-table base path.

    Returns:
        A mapping keyed by exact set id plus relative path when available, or
        by set id for older review sheets. Missing files return an empty
        mapping.

    Raises:
        OSError: If an existing decision CSV cannot be read.
    """

    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        decisions: dict[str, dict[str, str]] = {}
        for row in csv.DictReader(handle):
            set_id = str(row.get("set_id") or "")
            if not set_id:
                continue
            item = {column: str(row.get(column) or "") for column in REVIEW_SHEET_COLUMNS}
            decisions[_decision_key(item)] = item
        return decisions


def _review_sheet_rows(
    rows: Sequence[Mapping[str, Any]],
    existing: Mapping[str, Mapping[str, str]],
) -> list[dict[str, Any]]:
    """Merge regenerated review rows with preserved operator decisions.

    Args:
        rows: Fresh review-table rows.
        existing: Previously loaded decision values keyed by set id.

    Returns:
        Rows for the editable decision CSV with decision columns first and
        generated review evidence after them.
    """

    review_rows = []
    seen_keys: set[str] = set()
    for item in rows:
        set_id = str(item.get("set_id") or "")
        exact_key = _decision_key(item)
        decisions = (
            existing.get(exact_key)
            or existing.get(_legacy_decision_key(item))
            or existing.get(set_id)
            or {}
        )
        seen_keys.update({exact_key, set_id})
        review_rows.append(
            {
                **{column: decisions.get(column, "") for column in REVIEW_DECISION_COLUMNS},
                **dict(item),
            }
        )
    for key, item in existing.items():
        if key in seen_keys or _review_action(item) != "ignore":
            continue
        review_rows.append({column: item.get(column, "") for column in REVIEW_SHEET_COLUMNS})
    return review_rows


def _without_ignored_rows(
    table: Mapping[str, Any],
    existing: Mapping[str, Mapping[str, str]],
) -> dict[str, Any]:
    """Return a review table with exact ignored paths removed."""

    rows = [
        item
        for item in table.get("rows", [])
        if not _is_ignored_review_row(item, existing)
    ]
    updated = dict(table)
    updated["rows"] = rows
    updated["summary"] = summarize_review_rows(rows)
    return updated


def _is_ignored_review_row(
    item: Mapping[str, Any],
    existing: Mapping[str, Mapping[str, str]],
) -> bool:
    """Return whether a fresh review row matches an existing ignore decision."""

    exact = existing.get(_decision_key(item))
    if exact is not None:
        return _review_action(exact) == "ignore"
    legacy_exact = existing.get(_legacy_decision_key(item))
    if legacy_exact is not None:
        return _review_action(legacy_exact) == "ignore"
    fallback = existing.get(str(item.get("set_id") or ""))
    return bool(fallback and _review_action(fallback) == "ignore")


def _decision_key(item: Mapping[str, Any]) -> str:
    """Return the stable decision key for a set row."""

    review_row_id = str(item.get("review_row_id") or "")
    if review_row_id:
        return review_row_id
    return _legacy_decision_key(item)


def _legacy_decision_key(item: Mapping[str, Any]) -> str:
    """Return the pre-split decision key for backward-compatible sheets."""

    set_id = str(item.get("set_id") or "")
    relative_set_path = str(item.get("relative_set_path") or "")
    return f"{set_id}\0{relative_set_path}" if relative_set_path else set_id


def _review_action(item: Mapping[str, str]) -> str:
    """Return a normalized editable review action value."""

    return str(item.get("review_action") or "").strip().lower()
