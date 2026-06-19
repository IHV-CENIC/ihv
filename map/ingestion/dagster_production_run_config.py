"""Build production Dagster run config for map ingestion."""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.dagster_env import bool_env, int_env
from map.ingestion.dagster_production_config import (
    MAP_PRODUCTION_INGESTION_DEFAULTS,
    production_report_path,
)
from map.ingestion.dagster_production_stage_fields import (
    PRODUCTION_STAGE_CONFIG_FIELD_GROUPS,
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
            production_report_path("production-unsorted-intake.json"),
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
            **{
                op_name: op_config(_production_stage_config(*fields))
                for op_name, fields in PRODUCTION_STAGE_CONFIG_FIELD_GROUPS
            },
        }
    }


__all__ = ["map_production_ingestion_run_config"]
