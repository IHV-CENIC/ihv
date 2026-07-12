"""Standalone validation-summary Dagster assets for map ingestion.

The module exposes only the validation-summary asset declaration; report readers, previews,
configuration, and upstream asset dependencies remain private implementation details.
"""

from __future__ import annotations

from typing import Any

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]

from map.ingestion.dagster_operational_config import (
    MAP_VALIDATION_REPORTS_DEFAULTS as _MAP_VALIDATION_REPORTS_DEFAULTS,
)
from map.ingestion.dagster_operator_review_assets import (
    operator_review_table as _operator_review_table,
    operator_review_unsorted_intake as _operator_review_unsorted_intake,
)
from map.ingestion.dagster_previews import (
    map_validation_reports_preview as _map_validation_reports_preview,
)
from map.ingestion.dagster_standalone_sorted_assets import (
    standalone_sorted_media_metadata_report as _standalone_sorted_media_metadata_report,
    standalone_sorted_media_registration as _standalone_sorted_media_registration,
)
from map.ingestion.dagster_validation_reports import (
    validation_reports_metadata_summary as _validation_reports_metadata_summary,
    validation_reports_summary as _validation_reports_summary,
)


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
    """Summarize the full operator-facing validation reports from report files."""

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
