"""Dagster summary asset for the map production ingestion pipeline."""

from __future__ import annotations

from typing import Any

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]

from map.ingestion.dagster_guidance import production_ingestion_preview
from map.ingestion.dagster_pipeline_results import (
    ProductionStageOutputs,
    production_ingestion_result_from_stage_outputs,
)
from map.ingestion.dagster_production_context import stage_output_path
from map.ingestion.dagster_production_outputs import (
    production_pipeline_metadata,
    production_stage_report_path_metadata,
)


@asset(
    group_name="production_pipeline",
    description="STAGE 8/8: summarize the production pipeline outputs.",
)
def map_ingestion_08_pipeline_summary(
    map_ingestion_01_unsorted_intake: dict[str, Any],
    map_ingestion_02_spatial_classification: dict[str, Any],
    map_ingestion_03_asset_organization: dict[str, Any],
    map_ingestion_04_derivative_planning: dict[str, Any],
    map_ingestion_05_storage_locations: dict[str, Any],
    map_ingestion_06_stac_registration: dict[str, Any],
    map_ingestion_07_publish_decision: dict[str, Any],
) -> Any:
    """Summarize the explicit production ingestion pipeline stage outputs."""

    result = production_ingestion_result_from_stage_outputs(
        {
            "store_kind": map_ingestion_06_stac_registration.get(
                "store_kind",
                "local",
            ),
            "catalog_only": map_ingestion_07_publish_decision.get(
                "catalog_only",
                True,
            ),
        },
        ProductionStageOutputs(
            intake_report_path=stage_output_path(map_ingestion_01_unsorted_intake),
            spatial=map_ingestion_02_spatial_classification,
            organization=map_ingestion_03_asset_organization,
            derivative=map_ingestion_04_derivative_planning,
            storage=map_ingestion_05_storage_locations,
            registration=map_ingestion_06_stac_registration,
            publish=map_ingestion_07_publish_decision,
        ),
    )
    paths = result["paths"]
    yield Output(
        result["summary"],
        metadata={
            "summary": MetadataValue.json(result["summary"]),
            "preview": MetadataValue.md(production_ingestion_preview(result)),
            **production_pipeline_metadata("map_ingestion_08_pipeline_summary"),
            **production_stage_report_path_metadata(paths),
        },
    )


__all__ = ["map_ingestion_08_pipeline_summary"]
