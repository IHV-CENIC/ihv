"""Define Dagster defaults for validation, review, and smoke operations."""

from __future__ import annotations

import os as _os
from typing import Any as _Any

from ingestion.dagster.dagster_artifact_config import (
    dagster_artifact_root_default as _dagster_artifact_root_default,
)
from common.config.environment import int_env as _int_env


def map_validation_reports_defaults() -> dict[str, _Any]:
    """Return defaults for the operator-facing validation reports job.

    Returns:
        Output paths and report-local catalog root used by the full validation reports job.
    """

    return {
        "sorted_metadata_output_path": _os.environ.get(
            "MAP_VALIDATION_SORTED_METADATA_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/sorted-media-metadata-report-full.json",
        ),
        "unsorted_intake_output_path": _os.environ.get(
            "MAP_VALIDATION_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/unsorted-media-intake-full.json",
        ),
        "sorted_validation_store_root": _os.environ.get(
            "MAP_VALIDATION_SORTED_STORE_ROOT",
            "/var/lib/map-ingestion/reports/sorted-validation-catalog",
        ),
        "unsorted_review_table_output_base": _os.environ.get(
            "MAP_VALIDATION_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/unsorted-media-review-table",
        ),
    }


def unsorted_media_review_table_defaults() -> dict[str, _Any]:
    """Return defaults for the operator-facing unsorted review table.

    Returns:
        Review-table output base path for Markdown, CSV, and JSON artifacts.
    """

    return {
        "output_base_path": _os.environ.get(
            "MAP_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/unsorted-media-review-table",
        ),
        "final_report_root": _os.environ.get(
            "MAP_UNSORTED_FINAL_REPORT_ROOT",
            _dagster_artifact_root_default("reports"),
        ),
    }


def reviewed_coverage_defaults() -> dict[str, _Any]:
    """Return paths for the reviewed area report after scheduled intake."""

    return {
        "manifest_path": _os.environ.get(
            "MAP_REVIEWED_COVERAGE_MANIFEST_PATH",
            "/workspace/ingestion/config/reviewed_capture_scans.json",
        ),
        "output_path": _os.environ.get(
            "MAP_REVIEWED_COVERAGE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/reviewed-capture-coverage.json",
        ),
        "final_report_root": _os.environ.get(
            "MAP_UNSORTED_FINAL_REPORT_ROOT",
            _dagster_artifact_root_default("reports"),
        ),
    }


def map_cluster_smoke_defaults() -> dict[str, _Any]:
    """Return defaults for the bounded in-cluster ingestion smoke job.

    Returns:
        Report paths, smoke catalog root, approval/rollback paths, and bounded operation limits
        for the non-destructive cluster-smoke workflow.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "unsorted_intake_output_path": _os.environ.get(
            "MAP_CLUSTER_SMOKE_UNSORTED_INTAKE_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-unsorted-intake.json",
        ),
        "unsorted_review_table_output_base": _os.environ.get(
            "MAP_CLUSTER_SMOKE_UNSORTED_REVIEW_TABLE_OUTPUT_BASE",
            "/var/lib/map-ingestion/reports/cluster-smoke-unsorted-review-table",
        ),
        "sorted_validation_store_root": _os.environ.get(
            "MAP_CLUSTER_SMOKE_SORTED_STORE_ROOT",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorted-catalog",
        ),
        "approval_output_path": _os.environ.get(
            "MAP_CLUSTER_SMOKE_APPROVAL_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-approval.json",
        ),
        "rollback_output_path": _os.environ.get(
            "MAP_CLUSTER_SMOKE_ROLLBACK_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-rollback.json",
        ),
        "copy_report_output_path": _os.environ.get(
            "MAP_CLUSTER_SMOKE_COPY_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-copy-report.json",
        ),
        "rollback_report_output_path": _os.environ.get(
            "MAP_CLUSTER_SMOKE_ROLLBACK_REPORT_OUTPUT_PATH",
            "/var/lib/map-ingestion/reports/cluster-smoke-sorting-rollback-report.json",
        ),
        "max_unsorted_sets": _int_env("MAP_CLUSTER_SMOKE_UNSORTED_MAX_SETS", 125),
        "max_sorted_registration_sets": _int_env(
            "MAP_CLUSTER_SMOKE_SORTED_REGISTRATION_MAX_SETS",
            1,
        ),
        "approval_ready_set_limit": _int_env(
            "MAP_CLUSTER_SMOKE_APPROVAL_READY_SET_LIMIT",
            3,
        ),
        "max_copy_operations": _int_env("MAP_CLUSTER_SMOKE_MAX_COPY_OPERATIONS", 10),
    }


MAP_VALIDATION_REPORTS_DEFAULTS = map_validation_reports_defaults()
UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS = unsorted_media_review_table_defaults()
REVIEWED_COVERAGE_DEFAULTS = reviewed_coverage_defaults()
MAP_CLUSTER_SMOKE_DEFAULTS = map_cluster_smoke_defaults()


__all__ = [
    "MAP_CLUSTER_SMOKE_DEFAULTS",
    "MAP_VALIDATION_REPORTS_DEFAULTS",
    "REVIEWED_COVERAGE_DEFAULTS",
    "UNSORTED_MEDIA_REVIEW_TABLE_DEFAULTS",
    "map_cluster_smoke_defaults",
    "map_validation_reports_defaults",
    "reviewed_coverage_defaults",
    "unsorted_media_review_table_defaults",
]
