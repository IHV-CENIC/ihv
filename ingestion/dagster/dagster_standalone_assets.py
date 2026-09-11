"""Assemble standalone Dagster assets in their canonical job-wiring order.

Individual asset declarations remain owned by their focused modules. This module exposes only
the aggregate asset set consumed by Dagster definitions and job construction; implementation
modules stay private so callers use the typed aggregate instead of reaching through the wiring
layer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import ingestion.dagster.dagster_operator_review_assets as _operator_review_assets
import ingestion.dagster.dagster_standalone_smoke_assets as _smoke_assets
import ingestion.dagster.dagster_standalone_sorted_assets as _sorted_assets
import ingestion.dagster.dagster_standalone_validation_assets as _validation_assets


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
    sorted_registration=_sorted_assets.standalone_sorted_media_registration,
    sorted_metadata_report=_sorted_assets.standalone_sorted_media_metadata_report,
    operator_review_intake=_operator_review_assets.operator_review_unsorted_intake,
    operator_review_table=_operator_review_assets.operator_review_table,
    validation_reports_summary=(_validation_assets.standalone_validation_reports_summary),
    cluster_smoke_summary=_smoke_assets.standalone_cluster_smoke_summary,
)
STANDALONE_DAGSTER_ASSETS = STANDALONE_DAGSTER_ASSET_SET.as_tuple()

__all__ = [
    "STANDALONE_DAGSTER_ASSET_SET",
    "STANDALONE_DAGSTER_ASSETS",
    "StandaloneDagsterAssetSet",
]
