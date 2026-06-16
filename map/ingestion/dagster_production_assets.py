"""Dagster asset declarations for the ordered map production pipeline."""

from __future__ import annotations

from typing import Any

from dagster import (  # type: ignore[import-not-found]
    Bool,
    Int,
    MetadataValue,
    Output,
    String,
    asset,
)

from map.ingestion.dagster_asset_payloads import (
    asset_organization_report_output,
    derivative_generation_report_output,
    publish_report_output,
    report_stage_output,
    spatial_classification_report_output,
    stac_registration_report_output,
    storage_location_report_output,
    unsorted_intake_report_output,
)
from map.ingestion.dagster_config import MAP_PRODUCTION_INGESTION_DEFAULTS
from map.ingestion.dagster_guidance import (
    operator_guide_markdown,
    operator_guide_payload,
    production_ingestion_preview,
    production_pipeline_sequence_markdown,
    production_pipeline_stage,
    production_stage_preview,
)
from map.ingestion.dagster_pipeline_results import (
    production_ingestion_result_from_stage_outputs,
)
from map.ingestion.dagster_run_config import unsorted_review_intake_defaults
from map.ingestion.dagster_schema import config_schema_from_defaults

UNSORTED_REVIEW_INTAKE_DEFAULTS = unsorted_review_intake_defaults()


def _pipeline_metadata(asset_name: str) -> dict[str, Any]:
    """Return materialization metadata that identifies a production pipeline stage."""

    return {
        "pipeline_stage": MetadataValue.json(production_pipeline_stage(asset_name)),
        "pipeline_sequence": MetadataValue.md(production_pipeline_sequence_markdown()),
    }


def _stage_metadata(
    asset_name: str,
    output: dict[str, Any],
    report: dict[str, Any],
) -> dict[str, Any]:
    """Return common output metadata for production pipeline report stages."""

    return {
        "output_path": MetadataValue.path(str(output["output_path"])),
        "summary": MetadataValue.json(dict(report.get("summary") or {})),
        "preview": MetadataValue.md(production_stage_preview(asset_name, output)),
        **_pipeline_metadata(asset_name),
    }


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
            "pipeline_stage": MetadataValue.json(
                production_pipeline_stage("map_ingestion_00_start_here")
            ),
            "pipeline_sequence": MetadataValue.md(
                production_pipeline_sequence_markdown()
            ),
            "production_pipeline": MetadataValue.json(guide["production_pipeline"]),
            "standalone_jobs": MetadataValue.json(guide["standalone_jobs"]),
        },
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 1/8: use the unsorted intake report as production input.",
    deps=[map_ingestion_00_start_here],
    config_schema=config_schema_from_defaults(
        UNSORTED_REVIEW_INTAKE_DEFAULTS,
        {
            "s3_uri": String,
            "endpoint_url": String,
            "output_path": String,
            "sorted_prefix": String,
            "sample_limit": Int,
            "max_sets": Int,
            "max_sidecar_bytes": Int,
            "parse_sidecar_content": Bool,
            "block_kml_dir": String,
            "parse_embedded_gps_content": Bool,
            "max_embedded_gps_files_per_set": Int,
            "max_embedded_gps_sets": Int,
            "max_embedded_gps_media_bytes": Int,
            "embedded_gps_max_points": Int,
            "record_extractor_outputs": Bool,
            "extractor_local_root": String,
            "max_extractor_output_bytes": Int,
        },
    ),
)
def map_ingestion_01_unsorted_intake(context) -> Any:
    """Scan unsorted uploads as the first production pipeline stage."""

    config = {**UNSORTED_REVIEW_INTAKE_DEFAULTS, **dict(context.op_config)}
    path, report = unsorted_intake_report_output(config)
    output = report_stage_output(path, report)
    operator_guide = operator_guide_payload()
    yield Output(
        output,
        metadata={
            "output_path": MetadataValue.path(str(output["output_path"])),
            "summary": MetadataValue.json(dict(report.get("summary") or {})),
            "operator_guide": MetadataValue.json({
                "asset": "map_ingestion_00_start_here",
                "standalone_job_count": len(operator_guide["standalone_jobs"]),
            }),
            "preview": MetadataValue.md(
                production_stage_preview(
                    "map_ingestion_01_unsorted_intake",
                    output,
                )
            ),
            **_pipeline_metadata("map_ingestion_01_unsorted_intake"),
        },
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 2/8: classify intake sets spatially.",
    config_schema=config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {
            "spatial_report_output_path": String,
            "block_kml_dir": String,
            "sorted_prefix": String,
        },
    ),
)
def map_ingestion_02_spatial_classification(
    context,
    map_ingestion_01_unsorted_intake: dict[str, Any],
) -> Any:
    """Write the production spatial-classification report."""

    config = {**MAP_PRODUCTION_INGESTION_DEFAULTS, **dict(context.op_config)}
    path, report = spatial_classification_report_output(
        config,
        intake_report_path=map_ingestion_01_unsorted_intake["output_path"],
    )
    output = report_stage_output(path, report)
    yield Output(
        output,
        metadata=_stage_metadata(
            "map_ingestion_02_spatial_classification",
            output,
            report,
        ),
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 3/8: write canonical asset destinations.",
    config_schema=config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {
            "asset_organization_output_path": String,
            "asset_root": String,
        },
    ),
)
def map_ingestion_03_asset_organization(
    context,
    map_ingestion_02_spatial_classification: dict[str, Any],
) -> Any:
    """Write the production asset-organization report."""

    config = {**MAP_PRODUCTION_INGESTION_DEFAULTS, **dict(context.op_config)}
    path, report = asset_organization_report_output(
        config,
        spatial_report_path=map_ingestion_02_spatial_classification["output_path"],
    )
    output = report_stage_output(path, report)
    yield Output(
        output,
        metadata=_stage_metadata(
            "map_ingestion_03_asset_organization",
            output,
            report,
        ),
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 4/8: plan derivative products.",
    config_schema=config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {"derivative_report_output_path": String},
    ),
)
def map_ingestion_04_derivative_planning(
    context,
    map_ingestion_03_asset_organization: dict[str, Any],
) -> Any:
    """Write the production derivative-generation report."""

    config = {**MAP_PRODUCTION_INGESTION_DEFAULTS, **dict(context.op_config)}
    path, report = derivative_generation_report_output(
        config,
        organized_report_path=map_ingestion_03_asset_organization["output_path"],
    )
    output = report_stage_output(path, report)
    yield Output(
        output,
        metadata=_stage_metadata(
            "map_ingestion_04_derivative_planning",
            output,
            report,
        ),
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 5/8: locate raw and processed storage.",
    config_schema=config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {"storage_location_report_output_path": String},
    ),
)
def map_ingestion_05_storage_locations(
    context,
    map_ingestion_04_derivative_planning: dict[str, Any],
) -> Any:
    """Write the production storage-location report."""

    config = {**MAP_PRODUCTION_INGESTION_DEFAULTS, **dict(context.op_config)}
    path, report = storage_location_report_output(
        config,
        derivative_report_path=map_ingestion_04_derivative_planning["output_path"],
    )
    output = report_stage_output(path, report)
    yield Output(
        output,
        metadata=_stage_metadata(
            "map_ingestion_05_storage_locations",
            output,
            report,
        ),
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 6/8: register ready sets in STAC.",
    config_schema=config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {
            "stac_registration_report_output_path": String,
            "store_root": String,
            "store_kind": String,
            "max_register_sets": Int,
        },
    ),
)
def map_ingestion_06_stac_registration(
    context,
    map_ingestion_04_derivative_planning: dict[str, Any],
    map_ingestion_05_storage_locations: dict[str, Any],
) -> Any:
    """Write the production STAC registration report."""

    config = {**MAP_PRODUCTION_INGESTION_DEFAULTS, **dict(context.op_config)}
    path, report = stac_registration_report_output(
        config,
        derivative_report_path=map_ingestion_04_derivative_planning["output_path"],
    )
    output = {
        **report_stage_output(path, report),
        "registered_dataset_ids": list(report.get("registered_dataset_ids") or []),
        "store_kind": str(config.get("store_kind") or "local"),
        "store_root": str(config.get("store_root") or ""),
    }
    metadata = {
        **_stage_metadata(
            "map_ingestion_06_stac_registration",
            output,
            report,
        ),
        "storage_location_report_path": MetadataValue.path(
            str(map_ingestion_05_storage_locations["output_path"])
        ),
    }
    yield Output(output, metadata=metadata)


@asset(
    group_name="production_pipeline",
    description="STAGE 7/8: apply publish decisions.",
    config_schema=config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {
            "publish_report_output_path": String,
            "catalog_only": Bool,
        },
    ),
)
def map_ingestion_07_publish_decision(
    context,
    map_ingestion_06_stac_registration: dict[str, Any],
) -> Any:
    """Write the production publish report."""

    config = {
        **MAP_PRODUCTION_INGESTION_DEFAULTS,
        **dict(context.op_config),
        "store_root": map_ingestion_06_stac_registration["store_root"],
        "store_kind": map_ingestion_06_stac_registration["store_kind"],
    }
    path, report = publish_report_output(
        config,
        registration_report={
            "summary": map_ingestion_06_stac_registration["summary"],
            "registered_dataset_ids": map_ingestion_06_stac_registration.get(
                "registered_dataset_ids",
                [],
            ),
        },
    )
    output = {
        **report_stage_output(path, report),
        "catalog_only": bool(config.get("catalog_only")),
        "store_kind": str(config.get("store_kind") or "local"),
    }
    yield Output(
        output,
        metadata=_stage_metadata(
            "map_ingestion_07_publish_decision",
            output,
            report,
        ),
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
        intake_report_path=map_ingestion_01_unsorted_intake["output_path"],
        spatial_output=map_ingestion_02_spatial_classification,
        organization_output=map_ingestion_03_asset_organization,
        derivative_output=map_ingestion_04_derivative_planning,
        storage_output=map_ingestion_05_storage_locations,
        registration_output=map_ingestion_06_stac_registration,
        publish_output=map_ingestion_07_publish_decision,
    )
    paths = result["paths"]
    yield Output(
        result["summary"],
        metadata={
            "summary": MetadataValue.json(result["summary"]),
            "preview": MetadataValue.md(production_ingestion_preview(result)),
            "pipeline_sequence": MetadataValue.md(
                production_pipeline_sequence_markdown()
            ),
            "spatial_report_path": MetadataValue.path(paths["spatial_report_path"]),
            "asset_organization_report_path": MetadataValue.path(
                paths["asset_organization_report_path"]
            ),
            "derivative_report_path": MetadataValue.path(
                paths["derivative_report_path"]
            ),
            "storage_location_report_path": MetadataValue.path(
                paths["storage_location_report_path"]
            ),
            "stac_registration_report_path": MetadataValue.path(
                paths["stac_registration_report_path"]
            ),
            "publish_report_path": MetadataValue.path(paths["publish_report_path"]),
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
    map_ingestion_08_pipeline_summary,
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
    "map_ingestion_08_pipeline_summary",
]
