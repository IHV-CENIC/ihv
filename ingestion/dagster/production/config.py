"""Defaults and run config for the production Dagster ingestion pipeline.

The module owns production report paths, defaults, and the job's run config. Environment
readers, source defaults, and run-config assembly helpers remain private dependencies.
"""

from __future__ import annotations

import os as _os
from typing import Any

from common.config.environment import bool_env as _bool_env
from common.config.environment import int_env as _int_env
from ingestion.dagster.config.artifact_config import (
    dagster_report_path as _dagster_report_path,
)
from ingestion.dagster.config.media_environment import (
    DEFAULT_CLUSTER_BOUNDARY_SOURCE as _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
)
from ingestion.dagster.config.run_config_helpers import (
    ops_run_config as _ops_run_config,
)
from ingestion.dagster.config.run_config_helpers import (
    review_unsorted_intake_config as _review_unsorted_intake_config,
)
from ingestion.dagster.production.stage_fields import (
    PRODUCTION_STAGE_CONFIG_FIELD_GROUPS as _PRODUCTION_STAGE_CONFIG_FIELD_GROUPS,
)
from ingestion.intake.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
)

_PRODUCTION_REPORT_OUTPUTS: tuple[tuple[str, str, str], ...] = (
    (
        "spatial_report_output_path",
        "MAP_PRODUCTION_SPATIAL_REPORT_OUTPUT_PATH",
        "production-unsorted-spatial.json",
    ),
    (
        "asset_organization_output_path",
        "MAP_PRODUCTION_ASSET_ORGANIZATION_OUTPUT_PATH",
        "production-unsorted-organized.json",
    ),
    (
        "derivative_report_output_path",
        "MAP_PRODUCTION_DERIVATIVE_REPORT_OUTPUT_PATH",
        "production-unsorted-derivatives.json",
    ),
    (
        "storage_location_report_output_path",
        "MAP_PRODUCTION_STORAGE_LOCATION_REPORT_OUTPUT_PATH",
        "production-storage-locations.json",
    ),
    (
        "stac_registration_report_output_path",
        "MAP_PRODUCTION_STAC_REGISTRATION_REPORT_OUTPUT_PATH",
        "production-stac-registration.json",
    ),
    (
        "publish_report_output_path",
        "MAP_PRODUCTION_PUBLISH_REPORT_OUTPUT_PATH",
        "production-publish-report.json",
    ),
)


def _production_report_output_defaults() -> dict[str, str]:
    """Return environment-backed production report output paths."""

    return {
        key: _os.environ.get(env_name, _dagster_report_path(filename))
        for key, env_name, filename in _PRODUCTION_REPORT_OUTPUTS
    }


def map_production_ingestion_defaults() -> dict[str, Any]:
    """Return defaults for the report-driven production ingestion job.

    Returns:
        Production report-chain output paths, boundary source, sorted prefix,
        asset root, catalog-store settings, registration limit, and publish
        mode.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        **_production_report_output_defaults(),
        "boundary_source": _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
        "sorted_prefix": _os.environ.get("MAP_SORTED_PREFIX", _DEFAULT_SORTED_PREFIX),
        "asset_root": _os.environ.get("MAP_PRODUCTION_ASSET_ROOT", "IHV"),
        "store_root": _os.environ.get(
            "MAP_PRODUCTION_STORE_ROOT",
            _dagster_report_path("production-catalog"),
        ),
        "store_kind": _os.environ.get("MAP_PRODUCTION_STORE_KIND", "local"),
        "max_register_sets": _int_env("MAP_PRODUCTION_MAX_REGISTER_SETS", 0),
        "catalog_only": _bool_env("MAP_PRODUCTION_CATALOG_ONLY", True),
    }


MAP_PRODUCTION_INGESTION_DEFAULTS = map_production_ingestion_defaults()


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
            _dagster_report_path("production-unsorted-intake.json"),
        ),
        max_sets=_int_env("MAP_PRODUCTION_UNSORTED_MAX_SETS", 0),
        parse_embedded_gps_content=_bool_env(
            "MAP_PRODUCTION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
    )
    defaults = MAP_PRODUCTION_INGESTION_DEFAULTS
    return _ops_run_config(
        {
            "map_ingestion_01_unsorted_intake": intake_config,
            **{
                op_name: {key: defaults[key] for key in fields}
                for op_name, fields in _PRODUCTION_STAGE_CONFIG_FIELD_GROUPS
            },
        }
    )


__all__ = [
    "MAP_PRODUCTION_INGESTION_DEFAULTS",
    "map_production_ingestion_defaults",
    "map_production_ingestion_run_config",
]
