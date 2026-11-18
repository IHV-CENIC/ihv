"""Build the public production Dagster run-config contract for map ingestion.

The module exposes only :func:`map_production_ingestion_run_config`; defaults, stage
field groups, and run-config assembly helpers remain private implementation dependencies.
"""

from __future__ import annotations

import os as _os
from typing import Any

from ingestion.dagster.dagster_production_config import (
    MAP_PRODUCTION_INGESTION_DEFAULTS as _MAP_PRODUCTION_INGESTION_DEFAULTS,
    production_report_path as _production_report_path,
)
from common.config.environment import bool_env as _bool_env, int_env as _int_env
from ingestion.dagster.dagster_production_stage_fields import (
    PRODUCTION_STAGE_CONFIG_FIELD_GROUPS as _PRODUCTION_STAGE_CONFIG_FIELD_GROUPS,
)
from ingestion.dagster.dagster_run_config_helpers import (
    ops_run_config as _ops_run_config,
    review_unsorted_intake_config as _review_unsorted_intake_config,
)


def _production_stage_config(*keys: str) -> dict[str, Any]:
    """Return selected production-ingestion defaults for one stage operation.

    Args:
        *keys: Default keys required by the stage operation.

    Returns:
        A new mapping containing the requested production defaults.
    """

    return {_key: _MAP_PRODUCTION_INGESTION_DEFAULTS[_key] for _key in keys}


def map_production_ingestion_run_config() -> dict[str, Any]:
    """Build run config for the report-driven production ingestion job.

    The production config wires each report-chain stage to its configured
    output path and defaults to catalog-only publish decisions unless the
    production defaults or environment overrides say otherwise.

    Returns:
        Dagster run config for the production unsorted-intake through
        publish-decision assets.
    """

    intake_config = _review_unsorted_intake_config(
        output_path=_os.environ.get(
            "MAP_PRODUCTION_UNSORTED_INTAKE_OUTPUT_PATH",
            _production_report_path("production-unsorted-intake.json"),
        ),
        max_sets=_int_env("MAP_PRODUCTION_UNSORTED_MAX_SETS", 0),
        parse_embedded_gps_content=_bool_env(
            "MAP_PRODUCTION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )
    return _ops_run_config(
        {
            "map_ingestion_01_unsorted_intake": intake_config,
            **{
                op_name: _production_stage_config(*fields)
                for op_name, fields in _PRODUCTION_STAGE_CONFIG_FIELD_GROUPS
            },
        }
    )


__all__ = ["map_production_ingestion_run_config"]
