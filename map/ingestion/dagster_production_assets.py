"""Dagster asset declarations for the ordered map production pipeline."""

from __future__ import annotations

from typing import Any

from dagster import (  # type: ignore[import-not-found]
    MetadataValue,
    Output,
    asset,
)

from map.ingestion.dagster_asset_payloads import (
    unsorted_intake_report_output,
)
from map.ingestion.dagster_production_payloads import (
    asset_organization_report_output,
    derivative_generation_report_output,
    publish_report_output,
    spatial_classification_report_output,
    stac_registration_report_output,
    storage_location_report_output,
)
from map.ingestion.dagster_guidance import (
    operator_guide_markdown,
    operator_guide_payload,
)
from map.ingestion.dagster_production_context import (
    production_config_from_context,
    registration_publish_report,
    registration_store_overrides,
    stage_output_path,
)
from map.ingestion.dagster_production_outputs import (
    production_pipeline_metadata,
    production_stage_output,
)
from map.ingestion.dagster_production_summary_asset import (
    map_ingestion_08_pipeline_summary as _map_ingestion_08_pipeline_summary,
)
from map.ingestion.dagster_production_stage_schemas import (
    ASSET_ORGANIZATION_CONFIG_SCHEMA,
    DERIVATIVE_PLANNING_CONFIG_SCHEMA,
    PUBLISH_DECISION_CONFIG_SCHEMA,
    SPATIAL_CLASSIFICATION_CONFIG_SCHEMA,
    STAC_REGISTRATION_CONFIG_SCHEMA,
    STORAGE_LOCATIONS_CONFIG_SCHEMA,
)
from map.ingestion.dagster_operator_schemas import (
    UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
    UNSORTED_REVIEW_INTAKE_DEFAULTS,
)


@asset(
    group_name="operator_guide",
    description="START HERE: choose the production pipeline or a standalone operator job.",
)
def map_ingestion_00_start_here() -> Any:
    """Surface the map ingestion operator guide in the Dagster asset list."""

    guide = operator_guide_payload()
    yield Output(
        guide,
        metadata={
            "preview": MetadataValue.md(operator_guide_markdown()),
            **production_pipeline_metadata("map_ingestion_00_start_here"),
            "production_pipeline": MetadataValue.json(guide["production_pipeline"]),
            "standalone_jobs": MetadataValue.json(guide["standalone_jobs"]),
        },
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 1/8: use the unsorted intake report as production input.",
    deps=[map_ingestion_00_start_here],
    config_schema=UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
)
def map_ingestion_01_unsorted_intake(context) -> Any:
    """Scan unsorted uploads as the first production pipeline stage."""

    config = {**UNSORTED_REVIEW_INTAKE_DEFAULTS, **dict(context.op_config)}
    path, report = unsorted_intake_report_output(config)
    operator_guide = operator_guide_payload()
    yield production_stage_output(
        "map_ingestion_01_unsorted_intake",
        path,
        report,
        metadata_extra={
            "operator_guide": MetadataValue.json(
                {
                    "asset": "map_ingestion_00_start_here",
                    "standalone_job_count": len(operator_guide["standalone_jobs"]),
                }
            ),
        },
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 2/8: classify intake sets spatially.",
    config_schema=SPATIAL_CLASSIFICATION_CONFIG_SCHEMA,
)
def map_ingestion_02_spatial_classification(
    context,
    map_ingestion_01_unsorted_intake: dict[str, Any],
) -> Any:
    """Write the production spatial-classification report."""

    config = production_config_from_context(context)
    path, report = spatial_classification_report_output(
        config,
        intake_report_path=stage_output_path(map_ingestion_01_unsorted_intake),
    )
    yield production_stage_output("map_ingestion_02_spatial_classification", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 3/8: write canonical asset destinations.",
    config_schema=ASSET_ORGANIZATION_CONFIG_SCHEMA,
)
def map_ingestion_03_asset_organization(
    context,
    map_ingestion_02_spatial_classification: dict[str, Any],
) -> Any:
    """Write the production asset-organization report."""

    config = production_config_from_context(context)
    path, report = asset_organization_report_output(
        config,
        spatial_report_path=stage_output_path(map_ingestion_02_spatial_classification),
    )
    yield production_stage_output("map_ingestion_03_asset_organization", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 4/8: plan derivative products.",
    config_schema=DERIVATIVE_PLANNING_CONFIG_SCHEMA,
)
def map_ingestion_04_derivative_planning(
    context,
    map_ingestion_03_asset_organization: dict[str, Any],
) -> Any:
    """Write the production derivative-generation report."""

    config = production_config_from_context(context)
    path, report = derivative_generation_report_output(
        config,
        organized_report_path=stage_output_path(map_ingestion_03_asset_organization),
    )
    yield production_stage_output("map_ingestion_04_derivative_planning", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 5/8: locate raw and processed storage.",
    config_schema=STORAGE_LOCATIONS_CONFIG_SCHEMA,
)
def map_ingestion_05_storage_locations(
    context,
    map_ingestion_04_derivative_planning: dict[str, Any],
) -> Any:
    """Write the production storage-location report."""

    config = production_config_from_context(context)
    path, report = storage_location_report_output(
        config,
        derivative_report_path=stage_output_path(map_ingestion_04_derivative_planning),
    )
    yield production_stage_output("map_ingestion_05_storage_locations", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 6/8: register ready sets in STAC.",
    config_schema=STAC_REGISTRATION_CONFIG_SCHEMA,
)
def map_ingestion_06_stac_registration(
    context,
    map_ingestion_04_derivative_planning: dict[str, Any],
    map_ingestion_05_storage_locations: dict[str, Any],
) -> Any:
    """Write the production STAC registration report."""

    config = production_config_from_context(context)
    path, report = stac_registration_report_output(
        config,
        derivative_report_path=stage_output_path(map_ingestion_04_derivative_planning),
    )
    yield production_stage_output(
        "map_ingestion_06_stac_registration",
        path,
        report,
        output_extra={
            "registered_dataset_ids": list(report.get("registered_dataset_ids") or []),
            "store_kind": str(config.get("store_kind") or "local"),
            "store_root": str(config.get("store_root") or ""),
        },
        metadata_extra={
            "storage_location_report_path": MetadataValue.path(
                stage_output_path(map_ingestion_05_storage_locations)
            ),
        },
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 7/8: apply publish decisions.",
    config_schema=PUBLISH_DECISION_CONFIG_SCHEMA,
)
def map_ingestion_07_publish_decision(
    context,
    map_ingestion_06_stac_registration: dict[str, Any],
) -> Any:
    """Write the production publish report."""

    config = production_config_from_context(
        context,
        **registration_store_overrides(map_ingestion_06_stac_registration),
    )
    path, report = publish_report_output(
        config,
        registration_report=registration_publish_report(map_ingestion_06_stac_registration),
    )
    yield production_stage_output(
        "map_ingestion_07_publish_decision",
        path,
        report,
        output_extra={
            "catalog_only": bool(config.get("catalog_only")),
            "store_kind": str(config.get("store_kind") or "local"),
        },
    )


PRODUCTION_PIPELINE_ASSETS = (
    map_ingestion_00_start_here,
    map_ingestion_01_unsorted_intake,
    map_ingestion_02_spatial_classification,
    map_ingestion_03_asset_organization,
    map_ingestion_04_derivative_planning,
    map_ingestion_05_storage_locations,
    map_ingestion_06_stac_registration,
    map_ingestion_07_publish_decision,
    _map_ingestion_08_pipeline_summary,
)

__all__ = [
    "PRODUCTION_PIPELINE_ASSETS",
    "map_ingestion_00_start_here",
    "map_ingestion_01_unsorted_intake",
    "map_ingestion_02_spatial_classification",
    "map_ingestion_03_asset_organization",
    "map_ingestion_04_derivative_planning",
    "map_ingestion_05_storage_locations",
    "map_ingestion_06_stac_registration",
    "map_ingestion_07_publish_decision",
]
