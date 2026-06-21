"""Standalone Dagster asset declarations for map ingestion operators."""

from __future__ import annotations

from map.ingestion.dagster_operator_review_assets import (
    operator_review_table,
    operator_review_unsorted_intake,
)
from map.ingestion.dagster_standalone_smoke_assets import standalone_cluster_smoke_summary
from map.ingestion.dagster_standalone_sorted_assets import (
    standalone_sorted_media_metadata_report,
    standalone_sorted_media_registration,
)
from map.ingestion.dagster_standalone_validation_assets import (
    standalone_validation_reports_summary,
)


STANDALONE_DAGSTER_ASSETS = (
    standalone_sorted_media_registration,
    standalone_sorted_media_metadata_report,
    operator_review_unsorted_intake,
    operator_review_table,
    standalone_validation_reports_summary,
    standalone_cluster_smoke_summary,
)

__all__ = [
    "STANDALONE_DAGSTER_ASSETS",
    "operator_review_table",
    "operator_review_unsorted_intake",
    "standalone_cluster_smoke_summary",
    "standalone_sorted_media_metadata_report",
    "standalone_sorted_media_registration",
    "standalone_validation_reports_summary",
]
