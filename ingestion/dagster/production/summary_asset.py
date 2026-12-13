"""Dagster summary asset for the map production ingestion pipeline.

The module owns the stage-8 asset declaration; production result shaping, context, guidance,
and output metadata helpers remain private dependencies.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.production.context import (
    stage_output_path as _stage_output_path,
)
from ingestion.dagster.production.guidance import (
    production_ingestion_preview as _production_ingestion_preview,
)
from ingestion.dagster.production.outputs import (
    production_pipeline_metadata as _production_pipeline_metadata,
)
from ingestion.dagster.production.outputs import (
    production_stage_report_path_metadata as _production_stage_report_path_metadata,
)
from ingestion.dagster.production.results import (
    ProductionStageOutputs as _ProductionStageOutputs,
)
from ingestion.dagster.production.results import (
    production_ingestion_result_from_stage_outputs as _result_from_stage_outputs,
)

from dagster import MetadataValue, Output, asset  # type: ignore[import-not-found]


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

    result = _result_from_stage_outputs(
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
        _ProductionStageOutputs(
            intake_report_path=_stage_output_path(map_ingestion_01_unsorted_intake),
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
            "preview": MetadataValue.md(_production_ingestion_preview(result)),
            **_production_pipeline_metadata("map_ingestion_08_pipeline_summary"),
            **_production_stage_report_path_metadata(paths),
        },
    )


__all__ = ["map_ingestion_08_pipeline_summary"]
