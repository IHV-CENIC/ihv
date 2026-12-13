"""Materialize the standalone map-ingestion validation summary in Dagster.

The public asset reads the report files and report-local sorted catalog produced by its
upstream validation assets. It exposes one Dagster materialization while keeping report
readers, summary assembly, previews, configuration, and dependency declarations private.
"""

from __future__ import annotations

from typing import Any, Mapping

import ingestion.dagster.reports.outputs as _dagster_outputs
from ingestion.dagster.config.operational_config import (
    MAP_VALIDATION_REPORTS_DEFAULTS as _MAP_VALIDATION_REPORTS_DEFAULTS,
)
from ingestion.dagster.review.operator_review_assets import (
    operator_review_table as _operator_review_table,
)
from ingestion.dagster.review.operator_review_assets import (
    operator_review_unsorted_intake as _operator_review_unsorted_intake,
)
from ingestion.dagster.standalone.sorted_assets import (
    standalone_sorted_media_metadata_report as _standalone_sorted_media_metadata_report,
)
from ingestion.dagster.standalone.sorted_assets import (
    standalone_sorted_media_registration as _standalone_sorted_media_registration,
)
from ingestion.dagster.standalone.validation_preview import (
    map_validation_reports_preview as _map_validation_reports_preview,
)

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]


def _validation_reports_summary(defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Read the full file-backed payload for each validation-report stage.

    Args:
        defaults: Validation-report paths and the report-local sorted catalog
            root supplied by the job's operational defaults.

    Returns:
        Payloads for unsorted intake, review-table, sorted-metadata, and
        sorted-registration stages. Missing artifacts remain represented by
        their file-backed output payloads instead of causing a write.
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


def _validation_reports_metadata_summary(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Reduce full validation payloads to JSON-safe materialization metadata.

    Args:
        summary: File-backed stage payloads returned by
            :func:`_validation_reports_summary`.

    Returns:
        Intake, review-table, metadata, and registration summary fields for
        Dagster's JSON materialization metadata.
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


@asset(
    group_name="standalone_validation",
    description="STANDALONE: summarize validation reports without writes or publish.",
    deps=[
        _operator_review_unsorted_intake,
        _operator_review_table,
        _standalone_sorted_media_metadata_report,
        _standalone_sorted_media_registration,
    ],
)
def standalone_validation_reports_summary() -> Any:
    """Materialize the full operator-facing validation summary from report files.

    The asset is read-only: upstream assets write the reports and report-local
    catalog, then this asset reconstructs their consolidated summary and
    previews for the Dagster UI.

    Yields:
        The full stage payload with compact JSON metadata and Markdown
        previews for the completed validation artifacts.
    """

    summary = _validation_reports_summary(_MAP_VALIDATION_REPORTS_DEFAULTS)
    review_table = summary["unsorted_review_table"]
    yield Output(
        summary,
        metadata={
            "summary": MetadataValue.json(_validation_reports_metadata_summary(summary)),
            "preview": MetadataValue.md(_map_validation_reports_preview(summary)),
            "review_table_preview": MetadataValue.md(str(review_table.get("preview") or "")),
            "review_table_markdown_path": MetadataValue.path(
                str(review_table.get("markdown_path") or "")
            ),
        },
    )


__all__ = ["standalone_validation_reports_summary"]
