"""Optional Dagster definitions for map ingestion."""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_review_actions import operator_review_actions

try:
    from dagster import Definitions, asset  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - exercised by callers when Dagster is absent.
    Definitions = None
    asset = None


if asset is not None:
    from map.ingestion.dagster_jobs import build_dagster_job_definitions
    from map.ingestion.dagster_production_assets import (
        PRODUCTION_PIPELINE_ASSETS,
    )
    from map.ingestion.dagster_standalone_assets import (
        STANDALONE_DAGSTER_ASSETS,
        operator_review_table,
        operator_review_unsorted_intake,
        standalone_cluster_smoke_summary,
        standalone_sorted_media_metadata_report,
        standalone_sorted_media_registration,
        standalone_validation_reports_summary,
    )

    dagster_jobs = build_dagster_job_definitions(
        operator_review_unsorted_intake=operator_review_unsorted_intake,
        operator_review_table=operator_review_table,
        operator_review_actions=operator_review_actions,
        standalone_sorted_media_registration=standalone_sorted_media_registration,
        standalone_sorted_media_metadata_report=standalone_sorted_media_metadata_report,
        standalone_validation_reports_summary=standalone_validation_reports_summary,
        standalone_cluster_smoke_summary=standalone_cluster_smoke_summary,
        production_pipeline_assets=PRODUCTION_PIPELINE_ASSETS,
    )

    defs = Definitions(
        assets=[
            *STANDALONE_DAGSTER_ASSETS,
            *PRODUCTION_PIPELINE_ASSETS,
            operator_review_actions,
        ],
        jobs=dagster_jobs.jobs,
        schedules=dagster_jobs.schedules,
    )
else:
    defs = None


def load_definitions() -> Any:
    """Return Dagster definitions or raise a clear install error.

    Returns:
        Dagster definitions bundle for the map ingestion assets.

    Raises:
        RuntimeError: If Dagster is not installed in the current environment.
    """

    if defs is None:
        raise RuntimeError(
            "Dagster is not installed. Install requirements.txt to load definitions."
        )
    return defs
