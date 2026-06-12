"""Operator-facing review table artifacts for unsorted intake reports."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping, Sequence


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
    """Build compact operator review rows from an unsorted intake report."""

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
            "review_row_count": sum(
                1 for item in rows if item["sorting_status"] != "ready"
            ),
            "ready_row_count": sum(
                1 for item in rows if item["sorting_status"] == "ready"
            ),
        },
        "columns": REVIEW_TABLE_COLUMNS,
        "rows": rows,
    }


def write_unsorted_review_table_artifacts(
    report_path: str | Path,
    output_base_path: str | Path,
) -> dict[str, Any]:
    """Write Markdown, CSV, and JSON review-table artifacts for one report."""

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
    json_path.write_text(
        json.dumps(table, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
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
    """Render a Markdown review table."""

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
            + " | ".join([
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
            ])
            + " |"
        )
    if row_limit is not None and len(rows) > row_limit:
        lines.extend(["", f"_Showing {row_limit} of {len(rows):,} rows._"])
    return "\n".join(lines) + "\n"


def _review_row(
    item: Mapping[str, Any],
    review_by_set: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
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
    gps_count = int(sidecar.get("point_count", 0)) + int(embedded.get("point_count", 0))
    gps_points = _gps_sample_points(sidecar, embedded)
    first_point = gps_points[0] if gps_points else _first_summary_point(sidecar, embedded)
    last_point = gps_points[-1] if gps_points else _last_summary_point(sidecar, embedded)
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
        "gps_point_count": gps_count,
        "gps_source": _gps_source(sidecar, embedded),
        "first_gps_lon": _point_value(first_point, 0),
        "first_gps_lat": _point_value(first_point, 1),
        "last_gps_lon": _point_value(last_point, 0),
        "last_gps_lat": _point_value(last_point, 1),
        "gps_sample_points": _json_cell(gps_points),
        "capture_geometry": str(capture_geometry.get("geometry_source") or ""),
        "destination_uri": str(candidate.get("destination_uri") or ""),
    }


def _sort_key(item: Mapping[str, Any]) -> tuple[int, str, str]:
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
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(
            {column: item.get(column, "") for column in columns}
            for item in rows
        )


def _existing_decisions(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            str(row.get("set_id") or ""): {
                column: str(row.get(column) or "")
                for column in REVIEW_DECISION_COLUMNS
            }
            for row in csv.DictReader(handle)
            if str(row.get("set_id") or "")
        }


def _review_sheet_rows(
    rows: Sequence[Mapping[str, Any]],
    existing: Mapping[str, Mapping[str, str]],
) -> list[dict[str, Any]]:
    review_rows = []
    for item in rows:
        set_id = str(item.get("set_id") or "")
        decisions = existing.get(set_id) or {}
        review_rows.append({
            **{column: decisions.get(column, "") for column in REVIEW_DECISION_COLUMNS},
            **dict(item),
        })
    return review_rows


def _cell(value: Any) -> str:
    text = str(value).replace("\n", " ").replace("|", "\\|").strip()
    return text or " "


def _json_cell(value: Any) -> str:
    if not value:
        return ""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _gps_source(
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
) -> str:
    """Return the source classes that contributed GPS evidence."""

    sources = []
    if int(sidecar.get("point_count") or 0) > 0:
        sources.append("sidecar")
    if int(embedded.get("point_count") or 0) > 0:
        sources.append("embedded")
    return ",".join(sources)


def _gps_sample_points(
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
) -> list[list[float]]:
    """Return serialized GPS point samples from sidecar and embedded summaries."""

    points: list[list[float]] = []
    for metadata in (sidecar, embedded):
        for point in metadata.get("points") or []:
            normalized = _normalized_point(point)
            if normalized is not None:
                points.append(normalized)
    return points


def _first_summary_point(
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
) -> list[float] | None:
    """Return the first GPS summary point when full samples are absent."""

    for metadata in (sidecar, embedded):
        point = _normalized_point(metadata.get("first_point"))
        if point is not None:
            return point
    return None


def _last_summary_point(
    sidecar: Mapping[str, Any],
    embedded: Mapping[str, Any],
) -> list[float] | None:
    """Return the last GPS summary point when full samples are absent."""

    for metadata in (embedded, sidecar):
        point = _normalized_point(metadata.get("last_point"))
        if point is not None:
            return point
    return None


def _normalized_point(value: Any) -> list[float] | None:
    """Normalize a serialized GPS point to ``[lon, lat]``."""

    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) != 2:
        return None
    try:
        lon = float(value[0])
        lat = float(value[1])
    except (TypeError, ValueError):
        return None
    return [lon, lat]


def _point_value(point: Sequence[float] | None, index: int) -> str:
    """Return one coordinate value for CSV output."""

    if point is None:
        return ""
    return f"{float(point[index]):.8f}"
