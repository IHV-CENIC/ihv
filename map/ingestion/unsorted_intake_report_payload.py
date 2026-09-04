"""Report payload builders for unsorted media intake.

The unsorted intake orchestration module owns S3 discovery, per-set fanout, and
cache lifecycle. This module owns the stable JSON payload shape and summary
construction shared by full reports, per-set reports, and merged Dagster
fan-out reports.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.review_queue import build_unsorted_review_queue, review_queue_summary
from map.ingestion.s3_media_objects import S3MediaObject
from map.ingestion.set_quality_flags import (
    annotate_set_quality_flags as _annotate_set_quality_flags,
)
from scripts.summary_values import sorted_string_counts
from map.ingestion.single_block_source_grouping import (
    group_single_block_source_sets as _group_single_block_source_sets,
)
from map.ingestion.spatial_set_relations import (
    annotate_spatial_set_relations as _annotate_spatial_set_relations,
)


def build_unsorted_intake_report_payload(
    bucket: str,
    unsorted_prefix: str,
    uri: str,
    objects: list[S3MediaObject],
    sets: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the standard unsorted intake report payload.

    Args:
        bucket: S3 bucket that owns the unsorted media prefix.
        unsorted_prefix: Normalized unsorted media prefix without leading or
            trailing slashes.
        uri: Source URI supplied by the caller.
        objects: S3 objects included in the scan scope.
        sets: Serialized set records built from the scan scope.

    Returns:
        Serialized report payload with source metadata, summary counts, review
        queue records, and set records.
    """

    finalized_sets = _finalize_sets(sets)
    review_queue = build_unsorted_review_queue(finalized_sets)
    summary = summarize_intake_sets(objects, finalized_sets)
    summary["review_queue"] = review_queue_summary(review_queue)
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": uri,
        },
        "summary": summary,
        "review_queue": review_queue,
        "sets": finalized_sets,
    }


def merge_unsorted_intake_report_payload(
    bucket: str,
    unsorted_prefix: str,
    uri: str,
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return one standard report payload merged from per-set reports.

    Args:
        bucket: S3 bucket that owns the unsorted media prefix.
        unsorted_prefix: Normalized unsorted media prefix.
        uri: Source URI supplied by the caller.
        reports: Per-set unsorted intake report payloads.

    Returns:
        A standard report payload with duplicate set paths collapsed by the last
        report seen for that path.
    """

    sets_by_path = _sets_by_relative_path(reports)
    sets = _finalize_sets([sets_by_path[key] for key in sorted(sets_by_path)])
    review_queue = build_unsorted_review_queue(sets)
    summary = _summarize_merged_intake_sets(sets)
    summary["review_queue"] = review_queue_summary(review_queue)
    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": unsorted_prefix,
            "uri": uri,
        },
        "summary": summary,
        "review_queue": review_queue,
        "sets": sets,
    }


def _finalize_sets(sets: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Apply cross-partial source grouping and spatial relation analysis."""

    grouped = _group_single_block_source_sets(sets)
    related = _annotate_spatial_set_relations(grouped)
    return _annotate_set_quality_flags(related)


def _sets_by_relative_path(
    reports: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Return merged set records keyed by relative set path."""

    sets_by_path: dict[str, dict[str, Any]] = {}
    for report in reports:
        for item in report.get("sets", []):
            if isinstance(item, Mapping):
                relative_set_path = str(item.get("relative_set_path") or "")
                if relative_set_path:
                    sets_by_path[relative_set_path] = dict(item)
    return sets_by_path


def summarize_intake_sets(
    objects: list[S3MediaObject],
    sets: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build top-level counts for the unsorted intake report."""

    return {
        "object_count": len(objects),
        "total_size": sum(item.size for item in objects),
        "set_count": len(sets),
        "by_sorting_status": sorted_string_counts(
            str((item.get("sorting_candidate") or {}).get("status") or "unknown")
            for item in sets
        ),
        "by_asset_class": sorted_string_counts(
            str((item.get("classification") or {}).get("asset_class") or "unknown")
            for item in sets
        ),
        "by_set_flag": _set_flag_counts(sets),
    }


def _summarize_merged_intake_sets(sets: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build top-level counts from merged per-set report records."""

    return {
        "object_count": sum(int(item.get("object_count") or 0) for item in sets),
        "total_size": sum(int(item.get("total_size") or 0) for item in sets),
        "set_count": len(sets),
        "by_sorting_status": sorted_string_counts(
            str((item.get("sorting_candidate") or {}).get("status") or "unknown")
            for item in sets
        ),
        "by_asset_class": sorted_string_counts(
            str((item.get("classification") or {}).get("asset_class") or "unknown")
            for item in sets
        ),
        "by_set_flag": _set_flag_counts(sets),
    }


def _set_flag_counts(sets: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Return stable counts for all explicit set-quality flags."""

    return sorted_string_counts(
        str(flag) for item in sets for flag in item.get("set_flags") or []
    )


__all__ = [
    "build_unsorted_intake_report_payload",
    "merge_unsorted_intake_report_payload",
    "summarize_intake_sets",
]
