"""Dagster config schemas for production map-ingestion stages."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from dagster import Bool, Int, String  # type: ignore[import-not-found]

from map.ingestion.dagster_operator_schemas import (
    UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA,
    UNSORTED_REVIEW_INTAKE_DEFAULTS,
)
from map.ingestion.dagster_production_config import MAP_PRODUCTION_INGESTION_DEFAULTS
from map.ingestion.dagster_production_stage_fields import (
    ASSET_ORGANIZATION_CONFIG_FIELDS,
    DERIVATIVE_PLANNING_CONFIG_FIELDS,
    PUBLISH_DECISION_CONFIG_FIELDS,
    SPATIAL_CLASSIFICATION_CONFIG_FIELDS,
    STAC_REGISTRATION_CONFIG_FIELDS,
    STORAGE_LOCATIONS_CONFIG_FIELDS,
)
from map.ingestion.dagster_schema import config_schema_from_defaults

UNSORTED_INTAKE_CONFIG_SCHEMA = UNSORTED_REVIEW_INTAKE_CONFIG_SCHEMA

PRODUCTION_FIELD_TYPES = {
    "asset_organization_output_path": String,
    "asset_root": String,
    "block_kml_dir": String,
    "catalog_only": Bool,
    "derivative_report_output_path": String,
    "max_register_sets": Int,
    "publish_report_output_path": String,
    "sorted_prefix": String,
    "spatial_report_output_path": String,
    "stac_registration_report_output_path": String,
    "storage_location_report_output_path": String,
    "store_kind": String,
    "store_root": String,
}


def _production_config_schema(fields: Iterable[str]) -> dict[str, Any]:
    """Return a production stage schema for a shared field group."""

    return config_schema_from_defaults(
        MAP_PRODUCTION_INGESTION_DEFAULTS,
        {field: PRODUCTION_FIELD_TYPES[field] for field in fields},
    )


SPATIAL_CLASSIFICATION_CONFIG_SCHEMA = _production_config_schema(
    SPATIAL_CLASSIFICATION_CONFIG_FIELDS
)

ASSET_ORGANIZATION_CONFIG_SCHEMA = _production_config_schema(
    ASSET_ORGANIZATION_CONFIG_FIELDS
)

DERIVATIVE_PLANNING_CONFIG_SCHEMA = _production_config_schema(
    DERIVATIVE_PLANNING_CONFIG_FIELDS
)

STORAGE_LOCATIONS_CONFIG_SCHEMA = _production_config_schema(STORAGE_LOCATIONS_CONFIG_FIELDS)

STAC_REGISTRATION_CONFIG_SCHEMA = _production_config_schema(STAC_REGISTRATION_CONFIG_FIELDS)

PUBLISH_DECISION_CONFIG_SCHEMA = _production_config_schema(PUBLISH_DECISION_CONFIG_FIELDS)

__all__ = [
    "ASSET_ORGANIZATION_CONFIG_SCHEMA",
    "DERIVATIVE_PLANNING_CONFIG_SCHEMA",
    "PUBLISH_DECISION_CONFIG_SCHEMA",
    "SPATIAL_CLASSIFICATION_CONFIG_SCHEMA",
    "STAC_REGISTRATION_CONFIG_SCHEMA",
    "STORAGE_LOCATIONS_CONFIG_SCHEMA",
    "UNSORTED_INTAKE_CONFIG_SCHEMA",
    "UNSORTED_REVIEW_INTAKE_DEFAULTS",
]
