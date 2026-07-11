"""Define environment-backed Dagster configuration defaults for map ingestion.

The functions in this module collect process environment overrides into plain
configuration dictionaries used by Dagster assets, schedules, and run-config
builders. Defaults are evaluated once at import time for the module-level
constants consumed by the Dagster definitions.
"""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.dagster_env import bool_env, int_env, store_root_default
from map.ingestion.s3_scanner import DEFAULT_SORTED_MEDIA_URI
from map.ingestion.unsorted_intake import DEFAULT_SORTED_PREFIX, DEFAULT_UNSORTED_MEDIA_URI

DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES = 4_000_000
DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES = 5_000_000_000
DEFAULT_CLUSTER_BOUNDARY_SOURCE = "/var/lib/map-ingestion/gis/IHV-current.kmz"
DEFAULT_DAGSTER_S3_ARTIFACT_ROOT = "s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion"


def dagster_artifact_root_default(*parts: str) -> str:
    """Return the default S3-backed root for intermediate Dagster artifacts."""

    root = os.environ.get(
        "MAP_DAGSTER_ARTIFACT_ROOT",
        os.environ.get("MAP_DAGSTER_S3_ARTIFACT_ROOT", DEFAULT_DAGSTER_S3_ARTIFACT_ROOT),
    )
    clean_parts = [part.strip("/") for part in parts if part.strip("/")]
    return "/".join([root.rstrip("/"), *clean_parts])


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
        "max_sidecar_bytes": int(
            os.environ.get(
                "MAP_UNSORTED_MAX_SIDECAR_BYTES",
                str(DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES),
            )
        ),
        "parse_sidecar_content": bool_env("MAP_UNSORTED_PARSE_SIDECAR_CONTENT", True),
        "block_kml_dir": os.environ.get(
            "MAP_UNSORTED_BLOCK_KML_DIR",
            os.environ.get("MAP_BLOCK_KML_DIR", DEFAULT_CLUSTER_BOUNDARY_SOURCE),
        ),
        "parse_embedded_gps_content": bool_env(
            "MAP_UNSORTED_PARSE_EMBEDDED_GPS_CONTENT",
            True,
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
        "embedded_gps_sample_every": int_env(
            "MAP_UNSORTED_EMBEDDED_GPS_SAMPLE_EVERY",
            1,
        ),
        "skip_embedded_gps_when_sidecar_points": not bool_env(
            "MAP_UNSORTED_EXTRACT_EMBEDDED_GPS_WITH_SIDECARS",
            False,
        ),
        "embedded_gps_cache_root": os.environ.get(
            "MAP_UNSORTED_EMBEDDED_GPS_CACHE_ROOT",
            os.environ.get(
                "MAP_SORTED_MEDIA_EMBEDDED_GPS_CACHE_ROOT",
                dagster_artifact_root_default("cache", "embedded-gps"),
            ),
        ),
        "set_report_cache_root": os.environ.get(
            "MAP_UNSORTED_SET_REPORT_CACHE_ROOT",
            dagster_artifact_root_default("cache", "unsorted-set-reports"),
        ),
        "partial_output_root": os.environ.get(
            "MAP_UNSORTED_INTAKE_PARTIAL_OUTPUT_ROOT",
            dagster_artifact_root_default("reports", "unsorted-media-intake-set-parts"),
        ),
        "processed_copy_report_path": os.environ.get(
            "MAP_UNSORTED_PROCESSED_COPY_REPORT_PATH",
            "/var/lib/map-ingestion/reports/sorting-copy-report.json",
        ),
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
        "sample_limit": int(os.environ.get("MAP_SORTED_MEDIA_SAMPLE_LIMIT", "25")),
        "output_path": os.environ.get(
            "MAP_SORTED_MEDIA_METADATA_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/sorted-media-metadata-report.json",
        ),
        "max_sidecar_bytes": int(
            os.environ.get(
                "MAP_SORTED_MEDIA_MAX_SIDECAR_BYTES",
                str(DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES),
            )
        ),
        "parse_sidecar_content": bool_env("MAP_SORTED_MEDIA_PARSE_SIDECAR_CONTENT", True),
        "block_kml_dir": os.environ.get(
            "MAP_SORTED_MEDIA_BLOCK_KML_DIR",
            os.environ.get("MAP_BLOCK_KML_DIR", DEFAULT_CLUSTER_BOUNDARY_SOURCE),
        ),
        "parse_embedded_gps_content": bool_env(
            "MAP_SORTED_MEDIA_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
        "max_embedded_gps_files_per_set": int_env(
            "MAP_SORTED_MEDIA_MAX_EMBEDDED_GPS_FILES_PER_SET",
            0,
        ),
        "max_embedded_gps_sets": int_env("MAP_SORTED_MEDIA_MAX_EMBEDDED_GPS_SETS", 0),
        "max_embedded_gps_media_bytes": int_env(
            "MAP_SORTED_MEDIA_MAX_EMBEDDED_GPS_MEDIA_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES,
        ),
        "embedded_gps_max_points": int_env(
            "MAP_SORTED_MEDIA_EMBEDDED_GPS_MAX_POINTS",
            500,
        ),
        "embedded_gps_sample_every": int_env(
            "MAP_SORTED_MEDIA_EMBEDDED_GPS_SAMPLE_EVERY",
            1,
        ),
        "skip_embedded_gps_when_sidecar_points": not bool_env(
            "MAP_SORTED_MEDIA_EXTRACT_EMBEDDED_GPS_WITH_SIDECARS",
            False,
        ),
        "embedded_gps_cache_root": os.environ.get(
            "MAP_SORTED_MEDIA_EMBEDDED_GPS_CACHE_ROOT",
            dagster_artifact_root_default("cache", "embedded-gps"),
        ),
        "set_report_cache_root": os.environ.get(
            "MAP_SORTED_MEDIA_SET_REPORT_CACHE_ROOT",
            dagster_artifact_root_default("cache", "sorted-set-reports"),
        ),
        "partial_output_root": os.environ.get(
            "MAP_SORTED_MEDIA_METADATA_PARTIAL_OUTPUT_ROOT",
            dagster_artifact_root_default("reports", "sorted-media-metadata-set-parts"),
        ),
        "final_report_root": os.environ.get(
            "MAP_SORTED_MEDIA_FINAL_REPORT_ROOT",
            os.environ.get(
                "MAP_DAGSTER_FINAL_REPORT_ROOT",
                dagster_artifact_root_default("reports"),
            ),
        ),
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


UNSORTED_MEDIA_INTAKE_DEFAULTS = unsorted_media_intake_defaults()
SORTED_MEDIA_METADATA_REPORT_DEFAULTS = sorted_media_metadata_defaults()
SORTED_MEDIA_REGISTRATION_DEFAULTS = sorted_media_registration_defaults()
