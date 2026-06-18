"""Define environment-backed Dagster configuration defaults for map ingestion.

The functions in this module collect process environment overrides into plain
configuration dictionaries used by Dagster assets, schedules, and run-config
builders. Defaults are evaluated once at import time for the module-level
constants consumed by the Dagster definitions.
"""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX, DEFAULT_UNSORTED_MEDIA_URI

DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES = 4_000_000
DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES = 5_000_000_000
DEFAULT_CLUSTER_BOUNDARY_SOURCE = "/var/lib/map-ingestion/gis/IHV-current.kmz"


def store_root_default() -> str:
    """Return the default map-ingestion catalog root.

    Returns:
        ``MAP_INGESTION_STORE_ROOT`` when set, otherwise the repo-local
        ingestion catalog path.
    """

    return os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")


def bool_env(name: str, default: bool = False) -> bool:
    """Return an environment flag as a boolean.

    Args:
        name: Environment variable name to read.
        default: Fallback value when the variable is unset.

    Returns:
        ``True`` for ``1``, ``true``, ``yes``, or ``on`` after trimming and
        lowercasing; ``False`` for any other set value.
    """

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def int_env(name: str, default: int) -> int:
    """Return an integer environment setting.

    Args:
        name: Environment variable name to read.
        default: Fallback value when the variable is unset or blank.

    Returns:
        Parsed integer value or ``default``.

    Raises:
        ValueError: If the environment value is set but cannot be parsed as an
            integer.
    """

    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def unsorted_media_intake_defaults() -> dict[str, Any]:
    """Return defaults used by the unsorted intake asset and schedule.

    Returns:
        Dagster op config for scanning unsorted media, including source URI,
        report path, sorted prefix, sampling limits, sidecar parsing, embedded
        GPS parsing, and extractor-output controls.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "s3_uri": os.environ.get("MAP_UNSORTED_MEDIA_URI", DEFAULT_UNSORTED_MEDIA_URI),
        "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
        "output_path": os.environ.get(
            "MAP_UNSORTED_MEDIA_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/unsorted-media-intake-report.json",
        ),
        "sorted_prefix": os.environ.get("MAP_SORTED_PREFIX", DEFAULT_SORTED_PREFIX),
        "sample_limit": int(os.environ.get("MAP_UNSORTED_SAMPLE_LIMIT", "25")),
        "max_sets": int_env("MAP_UNSORTED_MAX_SETS", 0),
        "max_sidecar_bytes": int(os.environ.get("MAP_UNSORTED_MAX_SIDECAR_BYTES", "64000")),
        "parse_sidecar_content": bool_env("MAP_UNSORTED_PARSE_SIDECAR_CONTENT", False),
        "block_kml_dir": os.environ.get("MAP_BLOCK_KML_DIR", ""),
        "parse_embedded_gps_content": bool_env(
            "MAP_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            False,
        ),
        "max_embedded_gps_files_per_set": int_env(
            "MAP_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET",
            0,
        ),
        "max_embedded_gps_sets": int_env("MAP_UNSORTED_MAX_EMBEDDED_GPS_SETS", 0),
        "max_embedded_gps_media_bytes": int_env(
            "MAP_UNSORTED_MAX_EMBEDDED_GPS_MEDIA_BYTES",
            0,
        ),
        "embedded_gps_max_points": int_env("MAP_UNSORTED_EMBEDDED_GPS_MAX_POINTS", 500),
        "record_extractor_outputs": bool_env(
            "MAP_UNSORTED_RECORD_EXTRACTOR_OUTPUTS",
            False,
        ),
        "extractor_local_root": os.environ.get("MAP_UNSORTED_EXTRACTOR_LOCAL_ROOT", ""),
        "max_extractor_output_bytes": int_env(
            "MAP_UNSORTED_MAX_EXTRACTOR_OUTPUT_BYTES",
            64_000,
        ),
    }


def sorted_media_metadata_defaults() -> dict[str, Any]:
    """Return defaults used by the sorted metadata asset and schedule.

    Returns:
        Dagster op config for sorted-media metadata reports, including source
        URI, output path, sidecar parsing, and extractor-output controls.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "s3_uri": os.environ.get("MAP_SORTED_MEDIA_URI", DEFAULT_SORTED_MEDIA_URI),
        "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
        "output_path": os.environ.get(
            "MAP_SORTED_MEDIA_METADATA_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/sorted-media-metadata-report.json",
        ),
        "max_sidecar_bytes": int(
            os.environ.get("MAP_SORTED_MEDIA_MAX_SIDECAR_BYTES", "64000")
        ),
        "parse_sidecar_content": bool_env("MAP_SORTED_MEDIA_PARSE_SIDECAR_CONTENT", False),
        "record_extractor_outputs": bool_env(
            "MAP_SORTED_MEDIA_RECORD_EXTRACTOR_OUTPUTS",
            False,
        ),
        "extractor_local_root": os.environ.get(
            "MAP_SORTED_MEDIA_EXTRACTOR_LOCAL_ROOT",
            "",
        ),
        "max_extractor_output_bytes": int_env(
            "MAP_SORTED_MEDIA_MAX_EXTRACTOR_OUTPUT_BYTES",
            64_000,
        ),
    }


def sorted_media_registration_defaults() -> dict[str, Any]:
    """Return default config for sorted-media registration in Dagster.

    Returns:
        Dagster op config for registering sorted media into the configured
        catalog store.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "s3_uri": os.environ.get(
            "MAP_REGISTER_SORTED_MEDIA_URI",
            os.environ.get("MAP_SORTED_MEDIA_URI", DEFAULT_SORTED_MEDIA_URI),
        ),
        "endpoint_url": os.environ.get("S3_ENDPOINT_URL", ""),
        "max_sets": int_env("MAP_REGISTER_SORTED_MEDIA_MAX_SETS", 0),
        "sample_limit": int_env("MAP_REGISTER_SORTED_MEDIA_SAMPLE_LIMIT", 25),
        "store_root": store_root_default(),
        "store_kind": os.environ.get("MAP_REGISTER_SORTED_MEDIA_STORE_KIND", "local"),
    }


def map_validation_reports_defaults() -> dict[str, Any]:
    """Return defaults for the operator-facing validation reports job.

    Returns:
        Output paths and report-local catalog root used by the full validation
        reports job.
    """

    return {
        "sorted_metadata_output_path": os.environ.get(
            "MAP_VALIDATION_SORTED_METADATA_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/sorted-media-metadata-report-full.json",
        ),
        "unsorted_intake_output_path": os.environ.get(
            "MAP_VALIDATION_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/unsorted-media-intake-full.json",
        ),
        "sorted_validation_store_root": os.environ.get(
            "MAP_VALIDATION_SORTED_STORE_ROOT",
            "/var/lib/map-ingestion/reports/sorted-validation-catalog",
        ),
        "unsorted_review_table_output_base": os.environ.get(
            "MAP_VALIDATION_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/unsorted-media-review-table",
        ),
    }


def unsorted_media_review_table_defaults() -> dict[str, Any]:
    """Return defaults for the operator-facing unsorted review table.

    Returns:
        Review-table output base path for Markdown, CSV, and JSON artifacts.
    """

    return {
        "output_base_path": os.environ.get(
            "MAP_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/unsorted-media-review-table",
        ),
    }


def map_cluster_smoke_defaults() -> dict[str, Any]:
    """Return defaults for the bounded in-cluster ingestion smoke job.

    Returns:
        Report paths, smoke catalog root, approval/rollback paths, and bounded
        operation limits for the non-destructive cluster-smoke workflow.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "unsorted_intake_output_path": os.environ.get(
            "MAP_CLUSTER_SMOKE_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-unsorted-intake.json",
        ),
        "unsorted_review_table_output_base": os.environ.get(
            "MAP_CLUSTER_SMOKE_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/cluster-smoke-unsorted-review-table",
        ),
        "sorted_validation_store_root": os.environ.get(
            "MAP_CLUSTER_SMOKE_SORTED_STORE_ROOT",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorted-catalog",
        ),
        "approval_output_path": os.environ.get(
            "MAP_CLUSTER_SMOKE_APPROVAL_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-approval.json",
        ),
        "rollback_output_path": os.environ.get(
            "MAP_CLUSTER_SMOKE_ROLLBACK_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-rollback.json",
        ),
        "copy_report_output_path": os.environ.get(
            "MAP_CLUSTER_SMOKE_COPY_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-copy-report.json",
        ),
        "rollback_report_output_path": os.environ.get(
            "MAP_CLUSTER_SMOKE_ROLLBACK_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-rollback-report.json",
        ),
        "max_unsorted_sets": int_env("MAP_CLUSTER_SMOKE_UNSORTED_MAX_SETS", 25),
        "max_sorted_registration_sets": int_env(
            "MAP_CLUSTER_SMOKE_SORTED_REGISTRATION_MAX_SETS",
            1,
        ),
        "approval_ready_set_limit": int_env(
            "MAP_CLUSTER_SMOKE_APPROVAL_READY_SET_LIMIT",
            3,
        ),
        "max_copy_operations": int_env("MAP_CLUSTER_SMOKE_MAX_COPY_OPERATIONS", 10),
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


UNSORTED_MEDIA_INTAKE_DEFAULTS = unsorted_media_intake_defaults()
SORTED_MEDIA_METADATA_REPORT_DEFAULTS = sorted_media_metadata_defaults()
SORTED_MEDIA_REGISTRATION_DEFAULTS = sorted_media_registration_defaults()
MAP_VALIDATION_REPORTS_DEFAULTS = map_validation_reports_defaults()
UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS = unsorted_media_review_table_defaults()
MAP_CLUSTER_SMOKE_DEFAULTS = map_cluster_smoke_defaults()
MAP_PRODUCTION_INGESTION_DEFAULTS = map_production_ingestion_defaults()
