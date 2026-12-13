"""Dagster asset declarations for the ordered map production pipeline.

This module exposes only the production asset declarations and aggregate tuple.
Payload builders and operator guidance, context extraction, output shaping, and config schemas
remain private implementation dependencies.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.production.config import (
    MAP_PRODUCTION_INGESTION_DEFAULTS as _MAP_PRODUCTION_INGESTION_DEFAULTS,
)
from ingestion.dagster.production.context import (
    registration_publish_report as _registration_publish_report,
)
from ingestion.dagster.production.context import (
    registration_store_overrides as _registration_store_overrides,
)
from ingestion.dagster.production.context import (
    stage_output_path as _stage_output_path,
)
from ingestion.dagster.production.outputs import (
    production_stage_output as _production_stage_output,
)
from ingestion.dagster.production.payloads import (
    asset_organization_report_output as _asset_organization_report_output,
)
from ingestion.dagster.production.payloads import (
    derivative_generation_report_output as _derivative_generation_report_output,
)
from ingestion.dagster.production.payloads import (
    publish_report_output as _publish_report_output,
)
from ingestion.dagster.production.payloads import (
    spatial_classification_report_output as _spatial_classification_report_output,
)
from ingestion.dagster.production.payloads import (
    stac_registration_report_output as _stac_registration_report_output,
)
from ingestion.dagster.production.payloads import (
    storage_location_report_output as _storage_location_report_output,
)
from ingestion.dagster.production.stage_schemas import (
    ASSET_ORGANIZATION_CONFIG_SCHEMA as _ASSET_ORGANIZATION_CONFIG_SCHEMA,
)
from ingestion.dagster.production.stage_schemas import (
    DERIVATIVE_PLANNING_CONFIG_SCHEMA as _DERIVATIVE_PLANNING_CONFIG_SCHEMA,
)
from ingestion.dagster.production.stage_schemas import (
    PUBLISH_DECISION_CONFIG_SCHEMA as _PUBLISH_DECISION_CONFIG_SCHEMA,
)
from ingestion.dagster.production.stage_schemas import (
    SPATIAL_CLASSIFICATION_CONFIG_SCHEMA as _SPATIAL_CLASSIFICATION_CONFIG_SCHEMA,
)
from ingestion.dagster.production.stage_schemas import (
    STAC_REGISTRATION_CONFIG_SCHEMA as _STAC_REGISTRATION_CONFIG_SCHEMA,
)
from ingestion.dagster.production.stage_schemas import (
    STORAGE_LOCATIONS_CONFIG_SCHEMA as _STORAGE_LOCATIONS_CONFIG_SCHEMA,
)
from ingestion.dagster.production.summary_asset import (
    map_ingestion_08_pipeline_summary as _map_ingestion_08_pipeline_summary,
)
from ingestion.dagster.reports.asset_payloads import (
    unsorted_intake_report_output as _unsorted_intake_report_output,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA as _UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
)
from ingestion.dagster.review.operator_schemas import (
    UNSORTED_REVIEW_INTAKE_DEFAULTS as _UNSORTED_REVIEW_INTAKE_DEFAULTS,
)

from dagster import (  # type: ignore[import-not-found]
    MetadataValue,
    asset,
)


@asset(
    group_name="production_pipeline",
    description="STAGE 1/8: use the unsorted intake report as production input.",
    config_schema=_UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
)
def map_ingestion_01_unsorted_intake(context) -> Any:
    """Scan unsorted uploads as the first production pipeline stage.

    Args:
        context: Dagster execution context providing intake configuration overrides.

    Yields:
        One stage output containing the intake report path and summary.
    """

    config = _runtime_config_from_defaults(
        _UNSORTED_REVIEW_INTAKE_DEFAULTS,
        context.op_config,
    )
    path, report = _unsorted_intake_report_output(config)
    yield _production_stage_output("map_ingestion_01_unsorted_intake", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 2/8: classify intake sets spatially.",
    config_schema=_SPATIAL_CLASSIFICATION_CONFIG_SCHEMA,
)
def map_ingestion_02_spatial_classification(
    context,
    map_ingestion_01_unsorted_intake: dict[str, Any],
) -> Any:
    """Write the production spatial-classification report.

    Args:
        context: Dagster execution context providing stage configuration overrides.
        map_ingestion_01_unsorted_intake: Prior intake-stage output with its report path.

    Yields:
        One stage output containing the spatial report path and summary.
    """

    config = _runtime_config_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        context.op_config,
    )
    path, report = _spatial_classification_report_output(
        config,
        intake_report_path=_stage_output_path(map_ingestion_01_unsorted_intake),
    )
    yield _production_stage_output("map_ingestion_02_spatial_classification", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 3/8: write canonical asset destinations.",
    config_schema=_ASSET_ORGANIZATION_CONFIG_SCHEMA,
)
def map_ingestion_03_asset_organization(
    context,
    map_ingestion_02_spatial_classification: dict[str, Any],
) -> Any:
    """Write the production asset-organization report.

    Args:
        context: Dagster execution context providing stage configuration overrides.
        map_ingestion_02_spatial_classification: Prior spatial-stage output and report path.

    Yields:
        One stage output containing the organization report path and summary.
    """

    config = _runtime_config_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        context.op_config,
    )
    path, report = _asset_organization_report_output(
        config,
        spatial_report_path=_stage_output_path(map_ingestion_02_spatial_classification),
    )
    yield _production_stage_output("map_ingestion_03_asset_organization", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 4/8: plan derivative products.",
    config_schema=_DERIVATIVE_PLANNING_CONFIG_SCHEMA,
)
def map_ingestion_04_derivative_planning(
    context,
    map_ingestion_03_asset_organization: dict[str, Any],
) -> Any:
    """Write the production derivative-generation report.

    Args:
        context: Dagster execution context providing stage configuration overrides.
        map_ingestion_03_asset_organization: Prior organization-stage output and report path.

    Yields:
        One stage output containing the derivative report path and summary.
    """

    config = _runtime_config_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        context.op_config,
    )
    path, report = _derivative_generation_report_output(
        config,
        organized_report_path=_stage_output_path(map_ingestion_03_asset_organization),
    )
    yield _production_stage_output("map_ingestion_04_derivative_planning", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 5/8: locate raw and processed storage.",
    config_schema=_STORAGE_LOCATIONS_CONFIG_SCHEMA,
)
def map_ingestion_05_storage_locations(
    context,
    map_ingestion_04_derivative_planning: dict[str, Any],
) -> Any:
    """Write the production storage-location report.

    Args:
        context: Dagster execution context providing stage configuration overrides.
        map_ingestion_04_derivative_planning: Prior derivative-stage output and report path.

    Yields:
        One stage output containing the storage-location report path and summary.
    """

    config = _runtime_config_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        context.op_config,
    )
    path, report = _storage_location_report_output(
        config,
        derivative_report_path=_stage_output_path(map_ingestion_04_derivative_planning),
    )
    yield _production_stage_output("map_ingestion_05_storage_locations", path, report)


@asset(
    group_name="production_pipeline",
    description="STAGE 6/8: register ready sets in STAC.",
    config_schema=_STAC_REGISTRATION_CONFIG_SCHEMA,
)
def map_ingestion_06_stac_registration(
    context,
    map_ingestion_04_derivative_planning: dict[str, Any],
    map_ingestion_05_storage_locations: dict[str, Any],
) -> Any:
    """Write the production STAC registration report.

    Args:
        context: Dagster execution context providing stage configuration overrides.
        map_ingestion_04_derivative_planning: Derivative-stage output and report path.
        map_ingestion_05_storage_locations: Storage-stage output used as materialization
            evidence.

    Yields:
        One stage output containing registration results and durable store identity.
    """

    config = _runtime_config_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        context.op_config,
    )
    path, report = _stac_registration_report_output(
        config,
        derivative_report_path=_stage_output_path(map_ingestion_04_derivative_planning),
    )
    yield _production_stage_output(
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
                _stage_output_path(map_ingestion_05_storage_locations)
            ),
        },
    )


@asset(
    group_name="production_pipeline",
    description="STAGE 7/8: apply publish decisions.",
    config_schema=_PUBLISH_DECISION_CONFIG_SCHEMA,
)
def map_ingestion_07_publish_decision(
    context,
    map_ingestion_06_stac_registration: dict[str, Any],
) -> Any:
    """Write the production publish report.

    Args:
        context: Dagster execution context providing stage configuration overrides.
        map_ingestion_06_stac_registration: Registration-stage output whose durable store
            identity must override local run config.

    Yields:
        One stage output containing publication decisions and selected store metadata.
    """

    config = _runtime_config_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        context.op_config,
        **_registration_store_overrides(map_ingestion_06_stac_registration),
    )
    path, report = _publish_report_output(
        config,
        registration_report=_registration_publish_report(map_ingestion_06_stac_registration),
    )
    yield _production_stage_output(
        "map_ingestion_07_publish_decision",
        path,
        report,
        output_extra={
            "catalog_only": bool(config.get("catalog_only")),
            "store_kind": str(config.get("store_kind") or "local"),
        },
    )


PRODUCTION_PIPELINE_ASSETS = (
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
    "map_ingestion_01_unsorted_intake",
    "map_ingestion_02_spatial_classification",
    "map_ingestion_03_asset_organization",
    "map_ingestion_04_derivative_planning",
    "map_ingestion_05_storage_locations",
    "map_ingestion_06_stac_registration",
    "map_ingestion_07_publish_decision",
]
