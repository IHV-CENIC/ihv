"""Shared Dagster run-config fragments for map ingestion jobs."""

from __future__ import annotations

import os as _os
from collections.abc import Mapping as _Mapping
from typing import Any as _Any

from map.ingestion.dagster_media_environment import (
    DEFAULT_CLUSTER_BOUNDARY_SOURCE as _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
    DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES as _DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES,
)
from map.ingestion.dagster_sorted_media_defaults import (
    SORTED_MEDIA_REGISTRATION_DEFAULTS as _SORTED_MEDIA_REGISTRATION_DEFAULTS,
)
from map.ingestion.dagster_unsorted_media_defaults import (
    UNSORTED_MEDIA_INTAKE_DEFAULTS as _UNSORTED_MEDIA_INTAKE_DEFAULTS,
)
from map.environment import int_env as _int_env


def ops_run_config(ops: _Mapping[str, _Mapping[str, _Any]]) -> dict[str, _Any]:
    """Wrap named op configs into a Dagster run-config mapping.

    Args:
        ops: Mapping from Dagster op name to that op's config payload.

    Returns:
        Dagster run config with each named op wrapped under its ``config`` key.
    """

    return {"ops": {op_name: {"config": dict(config)} for op_name, config in ops.items()}}


def review_unsorted_intake_config(
    *,
    output_path: str,
    max_sets: int,
    parse_embedded_gps_content: bool,
) -> dict[str, _Any]:
    """Return the review-oriented unsorted intake config shared by cluster jobs.

    ``MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR`` may override the built-in cluster boundary
    source for validation only.

    Args:
        output_path: Report path for the unsorted-intake output.
        max_sets: Maximum number of sets to inspect, where zero means unlimited.
        parse_embedded_gps_content: Whether bounded embedded GPS extraction is enabled.

    Returns:
        A copy of the standard unsorted-intake defaults with validation-specific paths,
        limits, and GPS settings applied.
    """

    embedded_gps_limits = (
        {
            "max_embedded_gps_files_per_set": _int_env(
                "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_FILES_PER_SET",
                0,
            ),
            "max_embedded_gps_sets": _int_env(
                "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_SETS",
                0,
            ),
            "max_embedded_gps_media_bytes": _int_env(
                "MAP_VALIDATION_UNSORTED_MAX_EMBEDDED_GPS_MEDIA_BYTES",
                0,
            ),
        }
        if parse_embedded_gps_content
        else {
            "max_embedded_gps_files_per_set": 0,
            "max_embedded_gps_sets": 0,
            "max_embedded_gps_media_bytes": 0,
        }
    )
    return {
        **_UNSORTED_MEDIA_INTAKE_DEFAULTS,
        "output_path": output_path,
        "max_sets": max_sets,
        "max_sidecar_bytes": _int_env(
            "MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES",
            _DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES,
        ),
        "parse_sidecar_content": True,
        "block_kml_dir": _os.environ.get(
            "MAP_VALIDATION_UNSORTED_BLOCK_KML_DIR",
            _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
        ),
        "parse_embedded_gps_content": parse_embedded_gps_content,
        "embedded_gps_sample_every": _int_env(
            "MAP_VALIDATION_UNSORTED_EMBEDDED_GPS_SAMPLE_EVERY",
            1,
        ),
        "skip_embedded_gps_when_sidecar_points": True,
        **embedded_gps_limits,
    }


def local_sorted_registration_config(*, store_root: str, max_sets: int) -> dict[str, _Any]:
    """Return a local-only sorted registration config for validation jobs.

    Args:
        store_root: Local catalog directory used for the validation registration.
        max_sets: Maximum number of sorted sets to register, where zero means unlimited.

    Returns:
        Sorted-registration defaults overridden for the requested local catalog and bound.
    """

    return {
        **_SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_root": store_root,
        "max_sets": max_sets,
        "store_kind": "local",
    }


__all__ = [
    "local_sorted_registration_config",
    "ops_run_config",
    "review_unsorted_intake_config",
]
