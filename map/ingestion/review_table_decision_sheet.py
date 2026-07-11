"""Preserve editable decision-sheet rows for unsorted review tables."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Mapping, Sequence

from map.ingestion.review_table_rows import REVIEW_TABLE_COLUMNS
from map.ingestion.review_table_summary import (
    annotate_source_set_row_counts,
    summarize_review_rows,
)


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


def load_existing_review_decisions(path: Path) -> dict[str, dict[str, str]]:
    """Load previous operator decisions from an editable decision CSV.

    Args:
        path: Decision CSV path derived from the review-table base path.

    Returns:
        A mapping keyed by exact review-row id when available or by legacy set id plus relative
        path for older sheets. Rows without either key are ignored. Missing files return an
        empty mapping.

    Raises:
        OSError: If an existing decision CSV cannot be read.
        csv.Error: If an existing decision CSV is malformed.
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
            decision_key = _decision_key(item)
            if decision_key is not None:
                decisions[decision_key] = item
        return decisions


def review_sheet_rows(
    rows: Sequence[Mapping[str, Any]],
    existing: Mapping[str, Mapping[str, str]],
) -> list[dict[str, Any]]:
    """Merge regenerated review rows with preserved operator decisions.

    Args:
        rows: Fresh review-table rows.
        existing: Previously loaded decision values keyed by review-row id or legacy set/path
            key.

    Returns:
        Rows for the editable decision CSV with decision columns first and generated review
        evidence after them. Stale ignore rows are preserved so operators can keep suppressing
        exact paths that are no longer in the current generated table.
    """

    review_rows = []
    seen_keys: set[str] = set()
    for item in rows:
        exact_key = _decision_key(item)
        legacy_key = _legacy_decision_key(item)
        decisions = (
            existing.get(exact_key)
            or (existing.get(legacy_key) if legacy_key else None)
            or {}
        )
        seen_keys.add(exact_key)
        if legacy_key:
            seen_keys.add(legacy_key)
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


def without_ignored_review_rows(
    table: Mapping[str, Any],
    existing: Mapping[str, Mapping[str, str]],
) -> dict[str, Any]:
    """Return a review table with exact ignored paths removed.

    Args:
        table: Review-table payload containing generated rows and summary values.
        existing: Previously loaded decision values keyed by review-row id or legacy set/path
            key.

    Returns:
        Copy of ``table`` with ignored rows removed and summary counts recomputed.
    """

    rows = annotate_source_set_row_counts(
        [
            item
            for item in table.get("rows", [])
            if not _is_ignored_review_row(item, existing)
        ]
    )
    updated = dict(table)
    updated["rows"] = rows
    updated["summary"] = summarize_review_rows(rows)
    return updated


def _is_ignored_review_row(
    item: Mapping[str, Any],
    existing: Mapping[str, Mapping[str, str]],
) -> bool:
    """Return whether a fresh review row matches an existing ignore decision.

    Args:
        item: Generated review-table row.
        existing: Previously loaded decision values keyed by supported decision keys.

    Returns:
        ``True`` when the exact or legacy path-key decision is ``ignore``.
    """

    exact = existing.get(_decision_key(item))
    if exact is not None:
        return _review_action(exact) == "ignore"
    legacy_key = _legacy_decision_key(item)
    legacy_exact = existing.get(legacy_key) if legacy_key else None
    if legacy_exact is not None:
        return _review_action(legacy_exact) == "ignore"
    return False


def _decision_key(item: Mapping[str, Any]) -> str | None:
    """Return the stable decision key for a generated review row.

    Args:
        item: Generated review-table row or existing decision-sheet row.

    Returns:
        The explicit review-row id when present, otherwise the legacy set/path key. ``None``
        when the row has neither identifier.
    """

    review_row_id = str(item.get("review_row_id") or "")
    if review_row_id:
        return review_row_id
    return _legacy_decision_key(item)


def _legacy_decision_key(item: Mapping[str, Any]) -> str | None:
    """Return the path-qualified decision key for older review sheets.

    Args:
        item: Generated review-table row or existing decision-sheet row.

    Returns:
        A set-id plus relative-path key, or ``None`` when the row has no relative path.
    """

    set_id = str(item.get("set_id") or "")
    relative_set_path = str(item.get("relative_set_path") or "")
    return f"{set_id}\0{relative_set_path}" if relative_set_path else None


def _review_action(item: Mapping[str, str]) -> str:
    """Return a normalized editable review action value.

    Args:
        item: Existing decision-sheet row.

    Returns:
        Lowercase, stripped review action text.
    """

    return str(item.get("review_action") or "").strip().lower()


__all__ = [
    "REVIEW_DECISION_COLUMNS",
    "REVIEW_SHEET_COLUMNS",
    "load_existing_review_decisions",
    "review_sheet_rows",
    "without_ignored_review_rows",
]
