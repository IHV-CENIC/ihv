"""Dagster job and schedule definitions for map ingestion assets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from dagster import (  # type: ignore[import-not-found]
    AssetSelection,
    DefaultScheduleStatus,
    RunRequest,
    define_asset_job,
    schedule,
)

from map.ingestion.dagster_production_run_config import map_production_ingestion_run_config
from map.ingestion.dagster_run_config import (
    map_cluster_smoke_run_config,
    map_validation_reports_run_config,
    sorted_media_metadata_run_config,
    unsorted_media_review_table_run_config,
)


@dataclass(frozen=True)
class DagsterJobDefinitions:
    """Map ingestion Dagster jobs and schedules."""

    jobs: list[Any]
    schedules: list[Any]


def build_dagster_job_definitions(
    *,
    operator_review_unsorted_intake: Any,
    operator_review_table: Any,
    operator_review_actions: Any,
    standalone_sorted_media_registration: Any,
    standalone_sorted_media_metadata_report: Any,
    standalone_validation_reports_summary: Any,
    standalone_cluster_smoke_summary: Any,
    production_pipeline_assets: Sequence[Any],
) -> DagsterJobDefinitions:
    """Build map-ingestion Dagster jobs and schedules for the definitions bundle."""

    operator_review_table_job = define_asset_job(
        name="operator_review_table_job",
        selection=AssetSelection.assets(
            operator_review_unsorted_intake,
            operator_review_table,
        ),
        config=unsorted_media_review_table_run_config(),
    )
    standalone_sorted_media_metadata_report_job = define_asset_job(
        name="standalone_sorted_media_metadata_report_job",
        selection=AssetSelection.assets(standalone_sorted_media_metadata_report),
    )
    standalone_validation_reports_job = define_asset_job(
        name="standalone_validation_reports_job",
        selection=AssetSelection.assets(
            operator_review_unsorted_intake,
            standalone_sorted_media_metadata_report,
            standalone_sorted_media_registration,
            operator_review_table,
            standalone_validation_reports_summary,
        ),
        config=map_validation_reports_run_config(),
    )
    operator_review_actions_job = define_asset_job(
        name="operator_review_actions_job",
        selection=AssetSelection.assets(operator_review_actions),
    )
    standalone_cluster_smoke_job = define_asset_job(
        name="standalone_cluster_smoke_job",
        selection=AssetSelection.assets(
            operator_review_unsorted_intake,
            standalone_sorted_media_registration,
            operator_review_table,
            standalone_cluster_smoke_summary,
        ),
        config=map_cluster_smoke_run_config(),
    )
    map_ingestion_production_pipeline_job = define_asset_job(
        name="map_ingestion_production_pipeline_job",
        selection=AssetSelection.assets(*production_pipeline_assets),
        config=map_production_ingestion_run_config(),
    )

    @schedule(
        cron_schedule="0 4 * * *",
        job=operator_review_table_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def operator_review_table_schedule(_context) -> RunRequest:
        """Refresh the full unsorted intake report and review table nightly."""

        return RunRequest(run_config=unsorted_media_review_table_run_config())

    @schedule(
        cron_schedule="0 3 * * *",
        job=standalone_sorted_media_metadata_report_job,
        execution_timezone="UTC",
        default_status=DefaultScheduleStatus.RUNNING,
    )
    def standalone_sorted_media_metadata_schedule(_context) -> RunRequest:
        """Refresh the full sorted-media metadata report nightly in the cluster."""

        return RunRequest(run_config=sorted_media_metadata_run_config())

    return DagsterJobDefinitions(
        jobs=[
            operator_review_table_job,
            operator_review_actions_job,
            standalone_sorted_media_metadata_report_job,
            standalone_validation_reports_job,
            standalone_cluster_smoke_job,
            map_ingestion_production_pipeline_job,
        ],
        schedules=[
            operator_review_table_schedule,
            standalone_sorted_media_metadata_schedule,
        ],
    )


__all__ = [
    "DagsterJobDefinitions",
    "build_dagster_job_definitions",
]
