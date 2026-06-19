"""Build production Dagster run config for map ingestion."""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.dagster_env import bool_env, int_env
from map.ingestion.dagster_production_config import MAP_PRODUCTION_INGESTION_DEFAULTS
from map.ingestion.dagster_production_stage_fields import (
    ASSET_ORGANIZATION_CONFIG_FIELDS,
    DERIVATIVE_PLANNING_CONFIG_FIELDS,
    PUBLISH_DECISION_CONFIG_FIELDS,
    SPATIAL_CLASSIFICATION_CONFIG_FIELDS,
    STAC_REGISTRATION_CONFIG_FIELDS,
    STORAGE_LOCATIONS_CONFIG_FIELDS,
)
from map.ingestion.dagster_run_config_helpers import (
    op_config,
    review_unsorted_intake_config,
)


def _production_stage_config(*keys: str) -> dict[str, Any]:
    """Return selected production-ingestion defaults for one stage op."""

    return {key: MAP_PRODUCTION_INGESTION_DEFAULTS[key] for key in keys}


def map_production_ingestion_run_config() -> dict[str, Any]:
    """Build run config for the report-driven production ingestion job.

    The production config wires each report-chain stage to its configured
    output path and defaults to catalog-only publish decisions unless the
    production defaults or environment overrides say otherwise.

    Returns:
        Dagster run config for the production unsorted-intake through
        publish-decision assets.
    """

    intake_config = review_unsorted_intake_config(
        output_path=os.environ.get(
            "MAP_PRODUCTION_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-unsorted-intake.json",
        ),
        max_sets=int_env("MAP_PRODUCTION_UNSORTED_MAX_SETS", 0),
        parse_embedded_gps_content=bool_env(
            "MAP_PRODUCTION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )
    return {
        "ops": {
            "map_ingestion_01_unsorted_intake": op_config(intake_config),
            "map_ingestion_02_spatial_classification": op_config(
                _production_stage_config(*SPATIAL_CLASSIFICATION_CONFIG_FIELDS)
            ),
            "map_ingestion_03_asset_organization": op_config(
                _production_stage_config(*ASSET_ORGANIZATION_CONFIG_FIELDS)
            ),
            "map_ingestion_04_derivative_planning": op_config(
                _production_stage_config(*DERIVATIVE_PLANNING_CONFIG_FIELDS)
            ),
            "map_ingestion_05_storage_locations": op_config(
                _production_stage_config(*STORAGE_LOCATIONS_CONFIG_FIELDS)
            ),
            "map_ingestion_06_stac_registration": op_config(
                _production_stage_config(*STAC_REGISTRATION_CONFIG_FIELDS)
            ),
            "map_ingestion_07_publish_decision": op_config(
                _production_stage_config(*PUBLISH_DECISION_CONFIG_FIELDS)
            ),
        }
    }


__all__ = ["map_production_ingestion_run_config"]
