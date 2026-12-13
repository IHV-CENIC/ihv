"""Dagster config schemas for the production map-ingestion stages.

The module owns the six stage-specific schema constants consumed by the production asset
declarations. Field groups, production defaults, Dagster type mappings, and schema assembly
remain private implementation dependencies.
"""

from __future__ import annotations

from collections.abc import Iterable as _Iterable
from typing import Any as _Any

from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.production.config import (
    MAP_PRODUCTION_INGESTION_DEFAULTS as _MAP_PRODUCTION_INGESTION_DEFAULTS,
)
from ingestion.dagster.production.stage_fields import (
    ASSET_ORGANIZATION_CONFIG_FIELDS as _ASSET_ORGANIZATION_CONFIG_FIELDS,
)
from ingestion.dagster.production.stage_fields import (
    DERIVATIVE_PLANNING_CONFIG_FIELDS as _DERIVATIVE_PLANNING_CONFIG_FIELDS,
)
from ingestion.dagster.production.stage_fields import (
    PUBLISH_DECISION_CONFIG_FIELDS as _PUBLISH_DECISION_CONFIG_FIELDS,
)
from ingestion.dagster.production.stage_fields import (
    SPATIAL_CLASSIFICATION_CONFIG_FIELDS as _SPATIAL_CLASSIFICATION_CONFIG_FIELDS,
)
from ingestion.dagster.production.stage_fields import (
    STAC_REGISTRATION_CONFIG_FIELDS as _STAC_REGISTRATION_CONFIG_FIELDS,
)
from ingestion.dagster.production.stage_fields import (
    STORAGE_LOCATIONS_CONFIG_FIELDS as _STORAGE_LOCATIONS_CONFIG_FIELDS,
)

from dagster import Bool as _Bool  # type: ignore[import-not-found]
from dagster import Int as _Int
from dagster import String as _String

_PRODUCTION_FIELD_TYPES = {
    "asset_organization_output_path": _String,
    "asset_root": _String,
    "boundary_source": _String,
    "catalog_only": _Bool,
    "derivative_report_output_path": _String,
    "max_register_sets": _Int,
    "publish_report_output_path": _String,
    "sorted_prefix": _String,
    "spatial_report_output_path": _String,
    "stac_registration_report_output_path": _String,
    "storage_location_report_output_path": _String,
    "store_kind": _String,
    "store_root": _String,
}


def _production_config_schema(fields: _Iterable[str]) -> dict[str, _Any]:
    """Build a production stage schema for a shared field group.

    Args:
        fields: Names of the configuration fields owned by one production stage.

    Returns:
        A Dagster config schema containing the selected fields and their production defaults.

    Raises:
        KeyError: If a field is not defined in the production type or default mappings.
    """

    return _config_schema_from_defaults(
        _MAP_PRODUCTION_INGESTION_DEFAULTS,
        {field: _PRODUCTION_FIELD_TYPES[field] for field in fields},
    )


SPATIAL_CLASSIFICATION_CONFIG_SCHEMA = _production_config_schema(
    _SPATIAL_CLASSIFICATION_CONFIG_FIELDS
)

ASSET_ORGANIZATION_CONFIG_SCHEMA = _production_config_schema(_ASSET_ORGANIZATION_CONFIG_FIELDS)

DERIVATIVE_PLANNING_CONFIG_SCHEMA = _production_config_schema(
    _DERIVATIVE_PLANNING_CONFIG_FIELDS
)

STORAGE_LOCATIONS_CONFIG_SCHEMA = _production_config_schema(_STORAGE_LOCATIONS_CONFIG_FIELDS)

STAC_REGISTRATION_CONFIG_SCHEMA = _production_config_schema(_STAC_REGISTRATION_CONFIG_FIELDS)

PUBLISH_DECISION_CONFIG_SCHEMA = _production_config_schema(_PUBLISH_DECISION_CONFIG_FIELDS)

__all__ = [
    "ASSET_ORGANIZATION_CONFIG_SCHEMA",
    "DERIVATIVE_PLANNING_CONFIG_SCHEMA",
    "PUBLISH_DECISION_CONFIG_SCHEMA",
    "SPATIAL_CLASSIFICATION_CONFIG_SCHEMA",
    "STAC_REGISTRATION_CONFIG_SCHEMA",
    "STORAGE_LOCATIONS_CONFIG_SCHEMA",
]
