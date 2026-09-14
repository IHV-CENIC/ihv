"""Render operator-facing Markdown previews for unsorted review tables."""

from __future__ import annotations

from ingestion.spatial_boundary_labels import block_alias, route_boundary_alias

from functools import partial
from typing import Any, Mapping

from ingestion.review_table_cells import markdown_table_cell
from common.summary_values import format_count as _format_count

_format_rows = partial(
    _format_count,
    singular_unit="row",
    plural_unit="rows",
    group_thousands=True,
)
_format_source_sets = partial(
    _format_count,
    singular_unit="source set",
    plural_unit="source sets",
    group_thousands=True,
)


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
        Every cell uses the same escaping rule in the declared column order.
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
            f"- Needs review: {_format_rows(summary.get('review_row_count', 0))} / "
            f"{_format_source_sets(summary.get('review_source_set_count', 0))}"
        ),
        (
            f"- Ready: {_format_rows(summary.get('ready_row_count', 0))} / "
            f"{_format_source_sets(summary.get('ready_source_set_count', 0))}"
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
        values = (
            item["priority"],
            item["relative_set_path"],
            _duplicate_markdown_cell(item),
            item["source"],
            item["type"],
            item["first_timestamp"],
            item["last_timestamp"],
            item["asset_class"],
            item["sorting_status"],
            item["review_categories"],
            block_alias(item["block_id"]),
            block_alias(item["suggested_block_id"]),
            item["gps_point_count"],
            route_boundary_alias(
                item["route_boundary_id"] or item["suggested_route_boundary_id"]
            ),
            item["average_altitude_m"],
            item["capture_geometry"],
            item["destination_uri"],
            item["reasons"],
        )
        lines.append("| " + " | ".join(markdown_table_cell(value) for value in values) + " |")
    if row_limit is not None and len(rows) > row_limit:
        lines.extend(["", f"_Showing {row_limit} of {len(rows):,} rows._"])
    return "\n".join(lines) + "\n"


def _extra_summary_lines(summary: Mapping[str, Any]) -> list[str]:
    """Return ordered, nonzero summary bullets before route-boundary evidence."""

    lines = []
    for field, label, suffix in (
        ("multi_row_source_set_count", "Multi-row source sets", ""),
        ("combination_candidate_row_count", "Combination candidates", " rows"),
        ("mixed_combination_split_row_count", "Mixed combination/split candidates", " rows"),
    ):
        count = int(summary.get(field, 0))
        if count:
            lines.append(f"- {label}: {count:,}{suffix}")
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
            f"- Route-boundary best fits: {_format_rows(route_row_count)} / "
            f"{_format_source_sets(route_set_count)}"
        )
    ]
    big_row_count = int(summary.get("big_route_boundary_best_fit_row_count", 0))
    if big_row_count:
        big_set_count = summary.get("big_route_boundary_best_fit_source_set_count", 0)
        lines.append(
            (
                f"- Big route-boundary best fits: {_format_rows(big_row_count)} / "
                f"{_format_source_sets(big_set_count)}"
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
            f"{route_boundary_alias(block_id)}: "
            f"{_format_rows(row_count)} / {_format_source_sets(source_set_count)}"
        )
    return "; ".join(parts)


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
