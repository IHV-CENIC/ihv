"""Standalone Dagster asset declarations for map ingestion operators."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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


@dataclass(frozen=True)
class StandaloneDagsterAssetSet:
    """Grouped standalone Dagster assets used by definitions and job wiring."""

    sorted_registration: Any
    sorted_metadata_report: Any
    operator_review_intake: Any
    operator_review_table: Any
    validation_reports_summary: Any
    cluster_smoke_summary: Any

    def as_tuple(self) -> tuple[Any, ...]:
        """Return standalone assets in the canonical Dagster definition order."""

        return (
            self.sorted_registration,
            self.sorted_metadata_report,
            self.operator_review_intake,
            self.operator_review_table,
            self.validation_reports_summary,
            self.cluster_smoke_summary,
        )

    def review_table_job_assets(self) -> tuple[Any, ...]:
        """Return assets materialized by the operator review-table job."""

        return (
            self.operator_review_intake,
            self.operator_review_table,
        )

    def sorted_metadata_job_assets(self) -> tuple[Any, ...]:
        """Return assets materialized by the sorted metadata refresh job."""

        return (self.sorted_metadata_report,)

    def validation_reports_job_assets(self) -> tuple[Any, ...]:
        """Return assets materialized by the standalone validation reports job."""

        return (
            self.operator_review_intake,
            self.sorted_metadata_report,
            self.sorted_registration,
            self.operator_review_table,
            self.validation_reports_summary,
        )

    def cluster_smoke_job_assets(self) -> tuple[Any, ...]:
        """Return assets materialized by the standalone cluster smoke job."""

        return (
            self.operator_review_intake,
            self.sorted_registration,
            self.operator_review_table,
            self.cluster_smoke_summary,
        )


STANDALONE_DAGSTER_ASSET_SET = StandaloneDagsterAssetSet(
    sorted_registration=standalone_sorted_media_registration,
    sorted_metadata_report=standalone_sorted_media_metadata_report,
    operator_review_intake=operator_review_unsorted_intake,
    operator_review_table=operator_review_table,
    validation_reports_summary=standalone_validation_reports_summary,
    cluster_smoke_summary=standalone_cluster_smoke_summary,
)
STANDALONE_DAGSTER_ASSETS = STANDALONE_DAGSTER_ASSET_SET.as_tuple()

__all__ = [
    "STANDALONE_DAGSTER_ASSET_SET",
    "STANDALONE_DAGSTER_ASSETS",
    "StandaloneDagsterAssetSet",
    "operator_review_table",
    "operator_review_unsorted_intake",
    "standalone_cluster_smoke_summary",
    "standalone_sorted_media_metadata_report",
    "standalone_sorted_media_registration",
    "standalone_validation_reports_summary",
]
