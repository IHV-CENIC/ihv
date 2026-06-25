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
SORTED_MEDIA_STEP_AVOID_NODES_ENV = "MAP_SORTED_MEDIA_STEP_AVOID_NODES"
UNSORTED_MEDIA_STEP_AVOID_NODES_ENV = "MAP_UNSORTED_MEDIA_STEP_AVOID_NODES"


def _node_avoidance_env_list(
    env_name: str, *, fallback_env_name: str | None = None
) -> list[str]:
    """Return trimmed node hostnames from a comma-separated environment variable.

    Args:
        env_name: Primary environment variable to parse.
        fallback_env_name: Environment variable to use when ``env_name`` is unset. An
            explicitly empty primary variable clears the list instead of falling back.

    Returns:
        Hostnames from the selected environment variable with whitespace and empty entries
        removed while preserving the configured order.
    """

    value = os.environ.get(env_name)
    if value is None and fallback_env_name is not None:
        value = os.environ.get(fallback_env_name)
    return [node.strip() for node in (value or "").split(",") if node.strip()]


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


def sorted_media_metadata_set_pod_concurrency() -> int:
    """Return the per-run cap for sorted metadata extraction step pods."""

    return int_env("MAP_SORTED_MEDIA_SET_POD_CONCURRENCY", 12)


def sorted_media_metadata_step_backoff_limit() -> int:
    """Return Kubernetes Job retry attempts for each sorted metadata step pod."""

    return int_env("MAP_SORTED_MEDIA_STEP_BACKOFF_LIMIT", 2)


def sorted_media_metadata_step_active_deadline_seconds() -> int:
    """Return the pod lifetime cap for sorted metadata extraction step pods."""

    return int_env("MAP_SORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS", 0)


def sorted_media_metadata_step_avoid_nodes() -> list[str]:
    """Return Kubernetes node hostnames excluded from sorted metadata step pods."""

    return _node_avoidance_env_list(SORTED_MEDIA_STEP_AVOID_NODES_ENV)


def unsorted_media_intake_set_pod_concurrency() -> int:
    """Return the per-run cap for unsorted intake extraction step pods."""

    return int_env(
        "MAP_UNSORTED_MEDIA_SET_POD_CONCURRENCY",
        sorted_media_metadata_set_pod_concurrency(),
    )


def unsorted_media_intake_step_backoff_limit() -> int:
    """Return Kubernetes Job retry attempts for each unsorted intake step pod."""

    return int_env(
        "MAP_UNSORTED_MEDIA_STEP_BACKOFF_LIMIT",
        sorted_media_metadata_step_backoff_limit(),
    )


def unsorted_media_intake_step_active_deadline_seconds() -> int:
    """Return the pod lifetime cap for unsorted intake extraction step pods."""

    return int_env(
        "MAP_UNSORTED_MEDIA_STEP_POD_ACTIVE_DEADLINE_SECONDS",
        sorted_media_metadata_step_active_deadline_seconds(),
    )


def unsorted_media_intake_step_avoid_nodes() -> list[str]:
    """Return Kubernetes node hostnames excluded from unsorted intake step pods.

    Unsorted set-extraction pods inherit the sorted metadata exclusion list by default because
    both jobs run the same media-heavy step workload. Set
    ``MAP_UNSORTED_MEDIA_STEP_AVOID_NODES`` to override that list, or set it to an empty string
    to clear the inherited sorted exclusions for unsorted runs.
    """

    return _node_avoidance_env_list(
        UNSORTED_MEDIA_STEP_AVOID_NODES_ENV,
        fallback_env_name=SORTED_MEDIA_STEP_AVOID_NODES_ENV,
    )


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
        "final_report_root": os.environ.get(
            "MAP_UNSORTED_FINAL_REPORT_ROOT",
            os.environ.get(
                "MAP_DAGSTER_FINAL_REPORT_ROOT",
                dagster_artifact_root_default("reports"),
            ),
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
        "max_unsorted_sets": int_env("MAP_CLUSTER_SMOKE_UNSORTED_MAX_SETS", 125),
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


UNSORTED_MEDIA_INTAKE_DEFAULTS = unsorted_media_intake_defaults()
SORTED_MEDIA_METADATA_REPORT_DEFAULTS = sorted_media_metadata_defaults()
SORTED_MEDIA_REGISTRATION_DEFAULTS = sorted_media_registration_defaults()
MAP_VALIDATION_REPORTS_DEFAULTS = map_validation_reports_defaults()
UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS = unsorted_media_review_table_defaults()
MAP_CLUSTER_SMOKE_DEFAULTS = map_cluster_smoke_defaults()
