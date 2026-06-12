"""Dagster configuration defaults and run-config builders for map ingestion."""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX, DEFAULT_UNSORTED_MEDIA_URI

DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES = 4_000_000
DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES = 5_000_000_000
DEFAULT_CLUSTER_BOUNDARY_SOURCE = "/var/lib/map-ingestion/gis/IHV-current.kmz"


def store_root_default() -> str:
    """Return the default map-ingestion catalog root."""

    return os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")


def bool_env(name: str, default: bool = False) -> bool:
    """Return an environment flag as a boolean."""

    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def int_env(name: str, default: int) -> int:
    """Return an integer environment setting."""

    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return int(value)


def unsorted_media_intake_defaults() -> dict[str, Any]:
    """Return the default config used by the unsorted intake asset and schedule."""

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
    }


def sorted_media_metadata_defaults() -> dict[str, Any]:
    """Return the default config used by the sorted metadata asset and schedule."""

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
    }


def sorted_media_registration_defaults() -> dict[str, Any]:
    """Return default config for sorted-media registration in Dagster."""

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
    """Return defaults for the operator-facing validation reports job."""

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
    """Return defaults for the operator-facing unsorted review table."""

    return {
        "output_base_path": os.environ.get(
            "MAP_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/unsorted-media-review-table",
        ),
    }


UNSORTED_MEDIA_INTAKE_DEFAULTS = unsorted_media_intake_defaults()
SORTED_MEDIA_METADATA_REPORT_DEFAULTS = sorted_media_metadata_defaults()
SORTED_MEDIA_REGISTRATION_DEFAULTS = sorted_media_registration_defaults()
MAP_VALIDATION_REPORTS_DEFAULTS = map_validation_reports_defaults()
UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS = unsorted_media_review_table_defaults()


def unsorted_media_review_table_run_config() -> dict[str, Any]:
    """Build run config for the unsorted intake plus review-table job."""

    unsorted_config = {
        **UNSORTED_MEDIA_INTAKE_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"],
        "max_sets": 0,
        "max_sidecar_bytes": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES,
        ),
        "parse_sidecar_content": True,
        "block_kml_dir": os.environ.get(
            "MAP_BLOCK_KML_DIR", DEFAULT_CLUSTER_BOUNDARY_SOURCE
        ),
        "parse_embedded_gps_content": bool_env(
            "MAP_VALIDATION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
        "max_embedded_gps_files_per_set": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET",
            1,
        ),
        "max_embedded_gps_sets": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS",
            12,
        ),
        "max_embedded_gps_media_bytes": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_MEDIA_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES,
        ),
    }
    return {
        "ops": {
            "map_unsorted_media_intake": {"config": unsorted_config},
            "map_unsorted_media_review_table": {
                "config": dict(UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS),
            },
        }
    }


def unsorted_review_intake_defaults() -> dict[str, Any]:
    """Return zero-config defaults for the operator-facing unsorted review asset."""

    return dict(
        unsorted_media_review_table_run_config()["ops"]["map_unsorted_media_intake"][
            "config"
        ]
    )


def sorted_media_metadata_run_config() -> dict[str, Any]:
    """Build the Dagster run config for the sorted metadata report asset."""

    return {
        "ops": {
            "map_sorted_media_metadata_report": {
                "config": dict(SORTED_MEDIA_METADATA_REPORT_DEFAULTS),
            }
        }
    }


def map_validation_reports_run_config() -> dict[str, Any]:
    """Build run config for the operator-facing full validation reports job."""

    sorted_metadata_config = {
        **SORTED_MEDIA_METADATA_REPORT_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["sorted_metadata_output_path"],
        "parse_sidecar_content": False,
    }
    unsorted_config = {
        **UNSORTED_MEDIA_INTAKE_DEFAULTS,
        "output_path": MAP_VALIDATION_REPORTS_DEFAULTS["unsorted_intake_output_path"],
        "max_sets": 0,
        "max_sidecar_bytes": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES,
        ),
        "parse_sidecar_content": True,
        "block_kml_dir": os.environ.get(
            "MAP_BLOCK_KML_DIR", DEFAULT_CLUSTER_BOUNDARY_SOURCE
        ),
        "parse_embedded_gps_content": bool_env(
            "MAP_VALIDATION_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
        "max_embedded_gps_files_per_set": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET",
            1,
        ),
        "max_embedded_gps_sets": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS",
            12,
        ),
        "max_embedded_gps_media_bytes": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_MEDIA_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES,
        ),
    }
    sorted_registration_config = {
        **SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_root": MAP_VALIDATION_REPORTS_DEFAULTS["sorted_validation_store_root"],
        "max_sets": 0,
    }
    return {
        "ops": {
            "map_sorted_media_metadata_report": {"config": sorted_metadata_config},
            "map_unsorted_media_intake": {"config": unsorted_config},
            "map_unsorted_media_review_table": {
                "config": {
                    "output_base_path": MAP_VALIDATION_REPORTS_DEFAULTS[
                        "unsorted_review_table_output_base"
                    ],
                }
            },
            "map_register_sorted_media_scan": {"config": sorted_registration_config},
        }
    }
