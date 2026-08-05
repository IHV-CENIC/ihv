"""Render operator-facing Markdown previews for unsorted review tables."""

from __future__ import annotations

from typing import Any, Mapping

from map.ingestion.review_table_cells import markdown_table_cell


def render_review_table_markdown(
    table: Mapping[str, Any],
    *,
    row_limit: int | None = None,
) -> str:
    """Render a Markdown review table preview.

    Args:
        table: Table payload returned by ``build_unsorted_review_table``.
        row_limit: Optional maximum number of rows to include. When rows are omitted, a footer
            notes the preview count.

    Returns:
        Markdown containing summary counts and compact review rows.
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
            "Route boundary | Avg alt (m) | Geometry | Destination | Reasons |"
        ),
        (
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
            "---: | --- | ---: | --- | --- | --- |"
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
                    markdown_table_cell(
                        item["route_boundary_id"] or item["suggested_route_boundary_id"]
                    ),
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
    combination_count = int(summary.get("combination_candidate_row_count", 0))
    if combination_count:
        lines.append(f"- Combination candidates: {combination_count:,} rows")
    mixed_count = int(summary.get("mixed_combination_split_row_count", 0))
    if mixed_count:
        lines.append(f"- Mixed combination/split candidates: {mixed_count:,} rows")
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
    classification = str(item.get("duplicate_classification") or "")
    suffix = f" same block {block_id}" if same_block == "yes" and block_id else ""
    relation = f" {classification}" if classification else ""
    return f"{index}/{count}{suffix}{relation}"


__all__ = ["render_review_table_markdown"]
