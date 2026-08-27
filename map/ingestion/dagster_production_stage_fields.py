"""Shared config field groups for production Dagster stages."""

from __future__ import annotations

SPATIAL_CLASSIFICATION_CONFIG_FIELDS = (
    "spatial_report_output_path",
    "boundary_source",
    "sorted_prefix",
)

ASSET_ORGANIZATION_CONFIG_FIELDS = (
    "asset_organization_output_path",
    "asset_root",
)

DERIVATIVE_PLANNING_CONFIG_FIELDS = ("derivative_report_output_path",)

STORAGE_LOCATIONS_CONFIG_FIELDS = ("storage_location_report_output_path",)

STAC_REGISTRATION_CONFIG_FIELDS = (
    "stac_registration_report_output_path",
    "store_root",
    "store_kind",
    "max_register_sets",
)

PUBLISH_DECISION_CONFIG_FIELDS = (
    "publish_report_output_path",
    "catalog_only",
)

PRODUCTION_STAGE_CONFIG_FIELD_GROUPS = (
    ("map_ingestion_02_spatial_classification", SPATIAL_CLASSIFICATION_CONFIG_FIELDS),
    ("map_ingestion_03_asset_organization", ASSET_ORGANIZATION_CONFIG_FIELDS),
    ("map_ingestion_04_derivative_planning", DERIVATIVE_PLANNING_CONFIG_FIELDS),
    ("map_ingestion_05_storage_locations", STORAGE_LOCATIONS_CONFIG_FIELDS),
    ("map_ingestion_06_stac_registration", STAC_REGISTRATION_CONFIG_FIELDS),
    ("map_ingestion_07_publish_decision", PUBLISH_DECISION_CONFIG_FIELDS),
)

__all__ = [
    "ASSET_ORGANIZATION_CONFIG_FIELDS",
    "DERIVATIVE_PLANNING_CONFIG_FIELDS",
    "PUBLISH_DECISION_CONFIG_FIELDS",
    "PRODUCTION_STAGE_CONFIG_FIELD_GROUPS",
    "SPATIAL_CLASSIFICATION_CONFIG_FIELDS",
    "STAC_REGISTRATION_CONFIG_FIELDS",
    "STORAGE_LOCATIONS_CONFIG_FIELDS",
]
