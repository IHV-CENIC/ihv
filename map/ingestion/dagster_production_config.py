"""Environment-backed defaults for the production Dagster ingestion pipeline.

The module owns production report paths and defaults; environment readers and source defaults
remain private implementation dependencies.
"""

from __future__ import annotations

import os as _os
from typing import Any

from map.ingestion.dagster_media_environment import (
    DEFAULT_CLUSTER_BOUNDARY_SOURCE as _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
)
from map.environment import bool_env as _bool_env, int_env as _int_env
from map.ingestion.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
)

PRODUCTION_REPORT_DIR = "/var/lib/map-ingestion/reports"

PRODUCTION_REPORT_OUTPUT_DEFAULTS: tuple[tuple[str, str, str], ...] = (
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


def production_report_path(filename: str) -> str:
    """Return a production report path under the shared report directory."""

    return f"{PRODUCTION_REPORT_DIR}/{filename}"


def _production_report_output_defaults() -> dict[str, str]:
    """Return environment-backed production report output paths."""

    return {
        key: _os.environ.get(env_name, production_report_path(filename))
        for key, env_name, filename in PRODUCTION_REPORT_OUTPUT_DEFAULTS
    }


def map_production_ingestion_defaults() -> dict[str, Any]:
    """Return defaults for the report-driven production ingestion job.

    ``MAP_PRODUCTION_BLOCK_KML_DIR`` may override the built-in cluster boundary source.

    Returns:
        Production report-chain output paths, boundary source, sorted prefix,
        asset root, catalog-store settings, registration limit, and publish
        mode.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        **_production_report_output_defaults(),
        "block_kml_dir": _os.environ.get(
            "MAP_PRODUCTION_BLOCK_KML_DIR",
            _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
        ),
        "sorted_prefix": _os.environ.get("MAP_SORTED_PREFIX", _DEFAULT_SORTED_PREFIX),
        "asset_root": _os.environ.get("MAP_PRODUCTION_ASSET_ROOT", "IHV"),
        "store_root": _os.environ.get(
            "MAP_PRODUCTION_STORE_ROOT",
            "/var/lib/map-ingestion/reports/production-catalog",
        ),
        "store_kind": _os.environ.get("MAP_PRODUCTION_STORE_KIND", "local"),
        "max_register_sets": _int_env("MAP_PRODUCTION_MAX_REGISTER_SETS", 0),
        "catalog_only": _bool_env("MAP_PRODUCTION_CATALOG_ONLY", True),
    }


MAP_PRODUCTION_INGESTION_DEFAULTS = map_production_ingestion_defaults()

__all__ = [
    "MAP_PRODUCTION_INGESTION_DEFAULTS",
    "PRODUCTION_REPORT_DIR",
    "PRODUCTION_REPORT_OUTPUT_DEFAULTS",
    "map_production_ingestion_defaults",
    "production_report_path",
]
