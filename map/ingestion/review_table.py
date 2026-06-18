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

from map.ingestion.review_table_gps import build_review_gps_cells
from scripts.json_helpers import write_json


REVIEW_TABLE_COLUMNS = [
    "priority",
    "set_id",
    "relative_set_path",
    "asset_class",
    "sorting_status",
    "review_categories",
    "reasons",
    "block_id",
    "suggested_block_id",
    "assignment_confidence",
    "block_counts",
    "gps_point_count",
    "gps_source",
    "first_gps_lon",
    "first_gps_lat",
    "last_gps_lon",
    "last_gps_lat",
    "gps_sample_points",
    "capture_geometry",
    "destination_uri",
]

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

    review_by_set = {
        str(item.get("set_id") or ""): item for item in report.get("review_queue", [])
    }
    rows = [_review_row(item, review_by_set) for item in report.get("sets", [])]
    rows.sort(key=_sort_key)
    return {
        "schema_version": 1,
        "source": dict(report.get("source") or {}),
        "summary": {
            "row_count": len(rows),
            "review_row_count": sum(1 for item in rows if item["sorting_status"] != "ready"),
            "ready_row_count": sum(1 for item in rows if item["sorting_status"] == "ready"),
        },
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
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(render_review_table_markdown(table), encoding="utf-8")
    _write_csv(csv_path, table["rows"], REVIEW_TABLE_COLUMNS)
    _write_csv(
        review_csv_path,
        _review_sheet_rows(table["rows"], _existing_decisions(review_csv_path)),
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
            "| Priority | Set | Asset class | Status | Categories | Block | Suggested | GPS | "
            "Geometry | Destination | Reasons |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | ---: | --- | --- | --- |",
    ]
    for item in visible_rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(item["priority"]),
                    _cell(item["relative_set_path"]),
                    _cell(item["asset_class"]),
                    _cell(item["sorting_status"]),
                    _cell(item["review_categories"]),
                    _cell(item["block_id"]),
                    _cell(item["suggested_block_id"]),
                    _cell(item["gps_point_count"]),
                    _cell(item["capture_geometry"]),
                    _cell(item["destination_uri"]),
                    _cell(item["reasons"]),
                ]
            )
            + " |"
        )
    if row_limit is not None and len(rows) > row_limit:
        lines.extend(["", f"_Showing {row_limit} of {len(rows):,} rows._"])
    return "\n".join(lines) + "\n"


def _review_row(
    item: Mapping[str, Any],
    review_by_set: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Return one flattened review-table row for an intake set.

    Args:
        item: Set entry from the unsorted intake report.
        review_by_set: Review-queue entries keyed by set id.

    Returns:
        A row containing the set identity, sorting status, spatial assignment,
        GPS evidence, proposed destination, and operator review reasons.
    """

    set_id = str(item.get("set_id") or "")
    review = dict(review_by_set.get(set_id) or {})
    classification = dict(item.get("classification") or {})
    candidate = dict(item.get("sorting_candidate") or {})
    metadata = dict(item.get("extracted_metadata") or {})
    spatial = dict(metadata.get("spatial_assignment") or {})
    sidecar = dict(metadata.get("sidecar_gps_summary") or {})
    embedded = dict(metadata.get("embedded_gps_summary") or {})
    capture_geometry = dict(metadata.get("capture_geometry") or {})
    reasons = review.get("reasons") or candidate.get("reasons") or []
    categories = review.get("categories") or []
    return {
        "priority": str(review.get("priority") or "ready"),
        "set_id": set_id,
        "relative_set_path": str(item.get("relative_set_path") or ""),
        "asset_class": str(classification.get("asset_class") or "unknown"),
        "sorting_status": str(candidate.get("status") or "unknown"),
        "review_categories": ", ".join(str(value) for value in categories),
        "reasons": "; ".join(str(value) for value in reasons),
        "block_id": str(candidate.get("block_id") or spatial.get("block_id") or ""),
        "suggested_block_id": str(spatial.get("suggested_block_id") or ""),
        "assignment_confidence": str(spatial.get("assignment_confidence") or ""),
        "block_counts": _json_cell(spatial.get("block_counts") or {}),
        **build_review_gps_cells(sidecar, embedded),
        "capture_geometry": str(capture_geometry.get("geometry_source") or ""),
        "destination_uri": str(candidate.get("destination_uri") or ""),
    }


def _sort_key(item: Mapping[str, Any]) -> tuple[int, str, str]:
    """Return the stable sort key for review-table rows.

    Args:
        item: Flattened review-table row.

    Returns:
        A tuple that orders high-priority rows first, normal review rows next,
        ready rows after review work, and relative paths alphabetically within
        each status bucket.
    """

    priority_rank = {"high": 0, "normal": 1, "ready": 2}
    return (
        priority_rank.get(str(item.get("priority") or ""), 3),
        str(item.get("sorting_status") or ""),
        str(item.get("relative_set_path") or ""),
    )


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
        A mapping keyed by set id containing only the editable decision
        columns.  Missing files return an empty mapping.

    Raises:
        OSError: If an existing decision CSV cannot be read.
    """

    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            str(row.get("set_id") or ""): {
                column: str(row.get(column) or "") for column in REVIEW_DECISION_COLUMNS
            }
            for row in csv.DictReader(handle)
            if str(row.get("set_id") or "")
        }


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
    for item in rows:
        set_id = str(item.get("set_id") or "")
        decisions = existing.get(set_id) or {}
        review_rows.append(
            {
                **{column: decisions.get(column, "") for column in REVIEW_DECISION_COLUMNS},
                **dict(item),
            }
        )
    return review_rows


def _cell(value: Any) -> str:
    """Return a Markdown table-safe string for a cell value.

    Args:
        value: Value to render in a Markdown table cell.

    Returns:
        A stripped string with line breaks flattened, pipe characters escaped,
        and an explicit blank placeholder when the value is empty.
    """

    text = str(value).replace("\n", " ").replace("|", "\\|").strip()
    return text or " "


def _json_cell(value: Any) -> str:
    """Return deterministic compact JSON for a CSV cell value.

    Args:
        value: Value to encode when truthy.

    Returns:
        A compact JSON string with sorted object keys, or an empty string for
        falsey values.
    """

    if not value:
        return ""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
