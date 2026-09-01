"""Render the consolidated Dagster validation-report materialization preview."""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from typing import Any as _Any

from map.ingestion.value_helpers import mapping_or_empty as _mapping


def map_validation_reports_preview(summary: _Mapping[str, _Any]) -> str:
    """Render a Dagster run-page preview for the full validation reports job.

    Args:
        summary: Combined validation summary containing unsorted intake, review
            table, sorted metadata, and sorted-registration payloads.

    Returns:
        Human-readable preview text linking the generated validation reports and
        report-local sorted catalog.
    """

    unsorted = _mapping(summary.get("unsorted_intake"))
    unsorted_summary = _mapping(unsorted.get("summary"))
    review_table = _mapping(summary.get("unsorted_review_table"))
    review_table_summary = _mapping(review_table.get("summary"))
    metadata = _mapping(summary.get("sorted_metadata"))
    metadata_summary = _mapping(metadata.get("summary"))
    registration = _mapping(summary.get("sorted_registration"))
    review_summary = _mapping(unsorted_summary.get("review_queue"))
    return "\n".join(
        [
            "Map validation reports",
            "No S3 copy/tagging is performed by this job.",
            "",
            f"Sorted metadata report: {metadata.get('output_path', 'unknown')}",
            f"Sorted files: {int(metadata_summary.get('file_count', 0)):,}",
            "",
            f"Unsorted dry-run report: {unsorted.get('output_path', 'unknown')}",
            f"Unsorted objects: {int(unsorted_summary.get('object_count', 0)):,}",
            f"Unsorted sets: {int(unsorted_summary.get('set_count', 0)):,}",
            f"Review items: {int(review_summary.get('review_item_count', 0)):,}",
            "",
            f"Review table: {review_table.get('markdown_path', 'unknown')}",
            f"Review rows: {int(review_table_summary.get('row_count', 0)):,}",
            "",
            f"Sorted validation catalog: {registration.get('store_root', 'unknown')}",
            f"Registered sorted sets: {int(registration.get('registered_count', 0)):,}",
            f"Sorted sets needing review: {int(registration.get('review_needed_count', 0)):,}",
        ]
    )


__all__ = ["map_validation_reports_preview"]
