"""Build operator-facing review-table artifacts for unsorted intake reports.

The complete writer preserves exact saved decisions, stale ignore rows, and summaries across
Markdown, CSV, editable decision CSV, and JSON output. Dagster consumes its compact Markdown
preview. Row construction, summary policy, shared count formatting, and cell escaping retain
their direct owners.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Mapping, Sequence

from ingestion.contracts.report_sets import report_source
from ingestion.review.review_table_rows import (
    REVIEW_TABLE_COLUMNS,
    build_review_rows,
)
from ingestion.review.review_table_summary import (
    annotate_source_set_row_counts,
    summarize_review_rows,
)
from ingestion.review.review_table_cells import markdown_table_cell
from ingestion.spatial.spatial_boundary_labels import block_alias, route_boundary_alias
from common.values.summary_values import format_count as _format_count
from common.io.json_helpers import load_json_object, write_json


_REVIEW_DECISION_COLUMNS = [
    "review_action",
    "reviewed_block_id",
    "reviewed_by",
    "review_notes",
]

_REVIEW_SHEET_COLUMNS = [
    *_REVIEW_DECISION_COLUMNS,
    *REVIEW_TABLE_COLUMNS,
]


@dataclass(frozen=True)
class _SavedDecisions:
    """Bind saved operator decisions to exact-key filtering and sheet regeneration.

    Attributes:
        records: Saved decision fields keyed by explicit review-row identity.
    """

    records: dict[str, dict[str, str]]

    @classmethod
    def load(cls, path: Path) -> _SavedDecisions:
        """Load previous operator decisions from an editable decision CSV.

        Args:
            path: Decision CSV path derived from the review-table base path.

        Returns:
            Saved exact-key decisions. Rows without that key are ignored. A missing file yields
            an empty decision collection.

        Raises:
            OSError: If an existing decision CSV cannot be read.
            csv.Error: If an existing decision CSV is malformed.
        """

        if not path.exists():
            return cls({})
        with path.open(encoding="utf-8", newline="") as handle:
            decisions: dict[str, dict[str, str]] = {}
            for row in csv.DictReader(handle):
                set_id = str(row.get("set_id") or "")
                if not set_id:
                    continue
                item = {column: str(row.get(column) or "") for column in _REVIEW_SHEET_COLUMNS}
                decision_key = _decision_key(item)
                if decision_key is not None:
                    decisions[decision_key] = item
            return cls(decisions)

    def sheet_rows(
        self,
        rows: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        """Merge regenerated review rows with preserved operator decisions.

        Args:
            rows: Fresh review-table rows.

        Returns:
            Rows for the editable decision CSV with decision columns first and generated review
            evidence after them. Stale ignore rows retain their exact review-row identity.
            Operators can keep suppressing rows absent from the current generated table.
            Each result is a new row. Generated fields override preserved decision values.
        """

        review_rows = []
        seen_keys: set[str] = set()
        for item in rows:
            exact_key = _decision_key(item)
            decisions = self.records.get(exact_key, {}) if exact_key else {}
            if exact_key:
                seen_keys.add(exact_key)
            review_rows.append(
                {
                    **{
                        column: decisions.get(column, "")
                        for column in _REVIEW_DECISION_COLUMNS
                    },
                    **item,
                }
            )
        for key, item in self.records.items():
            if key in seen_keys or str(item.get("review_action") or "") != "ignore":
                continue
            review_rows.append(
                {column: item.get(column, "") for column in _REVIEW_SHEET_COLUMNS}
            )
        return review_rows

    def without_ignored_rows(
        self,
        table: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Return a review table with exact ignored paths removed.

        Args:
            table: Review-table payload containing generated rows and summary values.

        Returns:
            Copy of ``table`` with ignored rows removed and summary counts recomputed.
        """

        rows = annotate_source_set_row_counts(
            [item for item in table.get("rows", []) if not self._is_ignored(item)]
        )
        updated = dict(table)
        updated["rows"] = rows
        updated["summary"] = summarize_review_rows(rows)
        return updated

    def _is_ignored(
        self,
        item: Mapping[str, Any],
    ) -> bool:
        """Return whether a fresh review row matches an existing ignore decision.

        Args:
            item: Generated review-table row.

        Returns:
            ``True`` when the exact review-row decision is ``ignore``.
        """

        review_row_id = _decision_key(item)
        if not review_row_id:
            return False
        exact = self.records.get(review_row_id)
        return exact is not None and str(exact.get("review_action") or "") == "ignore"


def _decision_key(item: Mapping[str, Any]) -> str | None:
    """Return the stable decision key for a generated review row.

    Args:
        item: Generated review-table row or existing decision-sheet row.

    Returns:
        The explicit review-row id, or ``None`` when the row has no identifier.
    """

    review_row_id = str(item.get("review_row_id") or "")
    return review_row_id or None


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


def _render_review_table_markdown(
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


def build_unsorted_review_table(report: Mapping[str, Any]) -> dict[str, Any]:
    """Build compact operator review rows from an unsorted intake report.

    Args:
        report: Parsed unsorted intake report containing ``sets`` and an
            optional ``review_queue``.

    Returns:
        A serializable table payload with the source metadata, summary counts,
        column names, and sorted review rows.

    Examples:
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

    Examples:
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
    existing_decisions = _SavedDecisions.load(review_csv_path)
    table = existing_decisions.without_ignored_rows(table)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(_render_review_table_markdown(table), encoding="utf-8")
    _write_csv(csv_path, table["rows"], REVIEW_TABLE_COLUMNS)
    _write_csv(
        review_csv_path,
        existing_decisions.sheet_rows(table["rows"]),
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
