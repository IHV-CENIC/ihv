"""Row-count and classification summaries for unsorted-media review tables.

This module owns the row-versus-source-set accounting used by Markdown, CSV, JSON, and
editable decision-sheet artifacts. Row construction remains in ``review_table_rows`` so
callers can reuse the flattened evidence without importing summary policy.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any, Mapping, Sequence

from map.ingestion.report_sets import report_relative_set_path, report_set_id
from map.ingestion.spatial_boundary_labels import is_big_route_boundary
from map.ingestion.spatial_kml import UGCS_ROUTE_BOUNDARY_TYPE


def annotate_source_set_row_counts(
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return rows tagged with their generated row count per source-set path.

    Args:
        rows: Flattened review rows, including any generated split rows.

    Returns:
        Copies of the rows with one-based ``source_set_row_count`` and
        ``source_set_row_index`` fields.
    """

    source_keys = [_source_set_key(item) for item in rows]
    source_counts = Counter(source_keys)
    source_indexes: Counter[str] = Counter()
    annotated: list[dict[str, Any]] = []
    for item, source_key in zip(rows, source_keys, strict=True):
        source_indexes[source_key] += 1
        row = dict(item)
        row["source_set_row_count"] = source_counts[source_key]
        row["source_set_row_index"] = source_indexes[source_key]
        annotated.append(row)
    return annotated


def summarize_review_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return row- and source-set-count summary values for review-table artifacts.

    Args:
        rows: Flattened, optionally split review rows.

    Returns:
        Summary counters for total, ready, review, split, and route-boundary rows and source
        sets.
    """

    row_list = list(rows)
    source_set_keys = [_source_set_key(item) for item in row_list]
    source_set_count = len({key for key in source_set_keys if key})
    big_route_rows_by_block: Counter[str] = Counter()
    big_route_sets_by_block: dict[str, set[str]] = defaultdict(set)
    for item, source_key in zip(row_list, source_set_keys, strict=True):
        if not _is_big_route_boundary_best_fit(item):
            continue
        route_boundary_id = str(item.get("best_fit_route_boundary_id") or "")
        big_route_rows_by_block[route_boundary_id] += 1
        if source_key:
            big_route_sets_by_block[route_boundary_id].add(source_key)
    return {
        "row_count": len(row_list),
        "source_set_count": source_set_count,
        "review_row_count": sum(1 for item in row_list if item["sorting_status"] != "ready"),
        "review_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            lambda item: item["sorting_status"] != "ready",
        ),
        "ready_row_count": sum(1 for item in row_list if item["sorting_status"] == "ready"),
        "ready_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            lambda item: item["sorting_status"] == "ready",
        ),
        "multi_row_source_set_count": sum(
            1
            for source_key, count in Counter(source_set_keys).items()
            if source_key and count > 1
        ),
        "split_row_count": sum(1 for item in row_list if _is_split_row(item)),
        "split_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            _is_split_row,
        ),
        "combination_candidate_row_count": sum(
            1 for item in row_list if str(item.get("combination_candidate_blocks") or "")
        ),
        "combination_candidate_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            lambda item: bool(str(item.get("combination_candidate_blocks") or "")),
        ),
        "mixed_combination_split_row_count": sum(
            1 for item in row_list if str(item.get("mixed_split_blocks") or "")
        ),
        "mixed_combination_split_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            lambda item: bool(str(item.get("mixed_split_blocks") or "")),
        ),
        "route_boundary_best_fit_row_count": sum(
            1 for item in row_list if _is_route_boundary_best_fit(item)
        ),
        "route_boundary_best_fit_source_set_count": _source_set_count(
            row_list,
            source_set_keys,
            _is_route_boundary_best_fit,
        ),
        "big_route_boundary_best_fit_row_count": sum(big_route_rows_by_block.values()),
        "big_route_boundary_best_fit_source_set_count": len(
            {
                source_key
                for item, source_key in zip(row_list, source_set_keys, strict=True)
                if source_key and _is_big_route_boundary_best_fit(item)
            }
        ),
        "big_route_boundary_best_fit_rows_by_block": dict(
            sorted(big_route_rows_by_block.items())
        ),
        "big_route_boundary_best_fit_source_sets_by_block": {
            block_id: len(source_keys)
            for block_id, source_keys in sorted(big_route_sets_by_block.items())
        },
    }


def _source_set_key(item: Mapping[str, Any]) -> str:
    """Return the original source-set key used for row-vs-set reporting."""

    return (
        report_relative_set_path(item)
        or str(item.get("source_set_id") or "")
        or report_set_id(item)
        or str(item.get("review_row_id") or "")
    )


def _source_set_count(
    rows: Sequence[Mapping[str, Any]],
    source_set_keys: Sequence[str],
    predicate: Callable[[Mapping[str, Any]], bool],
) -> int:
    """Return the unique source-set count for rows matching ``predicate``."""

    return len(
        {
            source_key
            for item, source_key in zip(rows, source_set_keys, strict=True)
            if source_key and predicate(item)
        }
    )


def _is_split_row(item: Mapping[str, Any]) -> bool:
    """Return whether a generated review row came from a split candidate."""

    return str(item.get("split_section_index") or "").strip() != ""


def _is_route_boundary_best_fit(item: Mapping[str, Any]) -> bool:
    """Return whether the row's best fit is a route boundary."""

    return str(item.get("best_fit_boundary_type") or "") == UGCS_ROUTE_BOUNDARY_TYPE


def _is_big_route_boundary_best_fit(item: Mapping[str, Any]) -> bool:
    """Return whether the row's best fit is a Big-number route boundary."""

    route_boundary_id = str(item.get("best_fit_route_boundary_id") or "")
    return _is_route_boundary_best_fit(item) and is_big_route_boundary(route_boundary_id)


__all__ = ["annotate_source_set_row_counts", "summarize_review_rows"]
