"""Dagster config schemas for production map-ingestion stages."""

from __future__ import annotations

from dagster import Bool, Int, String  # type: ignore[import-not-found]

from map.ingestion.dagster_config import MAP_PRODUCTION_INGESTION_DEFAULTS
from map.ingestion.dagster_run_config import unsorted_review_intake_defaults
from map.ingestion.dagster_schema import config_schema_from_defaults

UNSORTED_REVIEW_INTAKE_DEFAULTS = unsorted_review_intake_defaults()

UNSORTED_INTAKE_CONFIG_SCHEMA = config_schema_from_defaults(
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
)

SPATIAL_CLASSIFICATION_CONFIG_SCHEMA = config_schema_from_defaults(
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    {
        "spatial_report_output_path": String,
        "block_kml_dir": String,
        "sorted_prefix": String,
    },
)

ASSET_ORGANIZATION_CONFIG_SCHEMA = config_schema_from_defaults(
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    {
        "asset_organization_output_path": String,
        "asset_root": String,
    },
)

DERIVATIVE_PLANNING_CONFIG_SCHEMA = config_schema_from_defaults(
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    {"derivative_report_output_path": String},
)

STORAGE_LOCATIONS_CONFIG_SCHEMA = config_schema_from_defaults(
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    {"storage_location_report_output_path": String},
)

STAC_REGISTRATION_CONFIG_SCHEMA = config_schema_from_defaults(
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    {
        "stac_registration_report_output_path": String,
        "store_root": String,
        "store_kind": String,
        "max_register_sets": Int,
    },
)

PUBLISH_DECISION_CONFIG_SCHEMA = config_schema_from_defaults(
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    {
        "publish_report_output_path": String,
        "catalog_only": Bool,
    },
)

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
