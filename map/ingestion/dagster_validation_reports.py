"""File-backed validation report summaries for standalone Dagster assets."""

from __future__ import annotations

from typing import Any, Mapping

from map.ingestion import dagster_outputs as _dagster_outputs


def validation_reports_summary(defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Summarize the file-backed full validation reports.

    Args:
        defaults: Validation report defaults with output paths and sorted
            catalog root.

    Returns:
        File-backed output payloads for unsorted intake, review table, sorted
        metadata, and sorted registration stages.
    """

    return {
        "unsorted_intake": _dagster_outputs.json_report_output(
            str(defaults["unsorted_intake_output_path"])
        ),
        "unsorted_review_table": _dagster_outputs.review_table_output(
            str(defaults["unsorted_review_table_output_base"])
        ),
        "sorted_metadata": _dagster_outputs.json_report_output(
            str(defaults["sorted_metadata_output_path"])
        ),
        "sorted_registration": _dagster_outputs.sorted_registration_output(
            str(defaults["sorted_validation_store_root"])
        ),
    }


def validation_reports_metadata_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Return the compact JSON metadata summary for the validation asset.

    Args:
        summary: Full validation summary payload from
            :func:`validation_reports_summary`.

    Returns:
        Compact metadata payload suitable for a Dagster materialization.
    """

    review_table = dict(summary.get("unsorted_review_table") or {})
    sorted_metadata = dict(summary.get("sorted_metadata") or {})
    sorted_registration = dict(summary.get("sorted_registration") or {})
    return {
        "unsorted": dict(summary.get("unsorted_intake") or {}).get("summary", {}),
        "sorted_metadata": sorted_metadata.get("summary", {}),
        "sorted_registration": {
            "store_root": sorted_registration.get("store_root"),
            "registered_count": sorted_registration.get("registered_count", 0),
            "review_needed_count": sorted_registration.get("review_needed_count", 0),
        },
        "review_table": review_table.get("summary", {}),
    }


__all__ = [
    "validation_reports_metadata_summary",
    "validation_reports_summary",
]
