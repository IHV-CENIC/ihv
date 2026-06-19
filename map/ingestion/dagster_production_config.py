"""Environment-backed defaults for the production Dagster ingestion pipeline."""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.dagster_config import DEFAULT_CLUSTER_BOUNDARY_SOURCE
from map.ingestion.dagster_env import bool_env, int_env
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX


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
        "spatial_report_output_path": os.environ.get(
            "MAP_PRODUCTION_SPATIAL_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-unsorted-spatial.json",
        ),
        "asset_organization_output_path": os.environ.get(
            "MAP_PRODUCTION_ASSET_ORGANIZATION_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-unsorted-organized.json",
        ),
        "derivative_report_output_path": os.environ.get(
            "MAP_PRODUCTION_DERIVATIVE_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-unsorted-derivatives.json",
        ),
        "storage_location_report_output_path": os.environ.get(
            "MAP_PRODUCTION_STORAGE_LOCATION_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-storage-locations.json",
        ),
        "stac_registration_report_output_path": os.environ.get(
            "MAP_PRODUCTION_STAC_REGISTRATION_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-stac-registration.json",
        ),
        "publish_report_output_path": os.environ.get(
            "MAP_PRODUCTION_PUBLISH_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/production-publish-report.json",
        ),
        "block_kml_dir": os.environ.get(
            "MAP_BLOCK_KML_DIR",
            DEFAULT_CLUSTER_BOUNDARY_SOURCE,
        ),
        "sorted_prefix": os.environ.get("MAP_SORTED_PREFIX", DEFAULT_SORTED_PREFIX),
        "asset_root": os.environ.get("MAP_PRODUCTION_ASSET_ROOT", "IHV"),
        "store_root": os.environ.get(
            "MAP_PRODUCTION_STORE_ROOT",
            "/var/lib/map-ingestion/reports/production-catalog",
        ),
        "store_kind": os.environ.get("MAP_PRODUCTION_STORE_KIND", "local"),
        "max_register_sets": int_env("MAP_PRODUCTION_MAX_REGISTER_SETS", 0),
        "catalog_only": bool_env("MAP_PRODUCTION_CATALOG_ONLY", True),
    }


MAP_PRODUCTION_INGESTION_DEFAULTS = map_production_ingestion_defaults()

__all__ = [
    "MAP_PRODUCTION_INGESTION_DEFAULTS",
    "map_production_ingestion_defaults",
]
