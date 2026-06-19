"""Shared Dagster run-config fragments for map ingestion jobs."""

from __future__ import annotations

import os
from typing import Any

from map.ingestion.dagster_config import (
    DEFAULT_CLUSTER_BOUNDARY_SOURCE,
    DEFAULT_UNSORTED_REVIEW_MAX_EMBEDDED_GPS_MEDIA_BYTES,
    DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES,
    SORTED_MEDIA_REGISTRATION_DEFAULTS,
    UNSORTED_MEDIA_INTAKE_DEFAULTS,
)
from map.ingestion.dagster_env import int_env


def op_config(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Wrap one op config for Dagster run-config mappings."""

    return {"config": config}


def review_unsorted_intake_config(
    *,
    output_path: str,
    max_sets: int,
    parse_embedded_gps_content: bool,
) -> dict[str, Any]:
    """Return the review-oriented unsorted intake config shared by cluster jobs."""

    embedded_gps_limits = (
        {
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
        if parse_embedded_gps_content
        else {
            "max_embedded_gps_files_per_set": 0,
            "max_embedded_gps_sets": 0,
            "max_embedded_gps_media_bytes": 0,
        }
    )
    return {
        **UNSORTED_MEDIA_INTAKE_DEFAULTS,
        "output_path": output_path,
        "max_sets": max_sets,
        "max_sidecar_bytes": int_env(
            "MAP_VALIDATION_UNSORTED_MAX_SIDECAR_BYTES",
            DEFAULT_UNSORTED_REVIEW_MAX_SIDECAR_BYTES,
        ),
        "parse_sidecar_content": True,
        "block_kml_dir": os.environ.get("MAP_BLOCK_KML_DIR", DEFAULT_CLUSTER_BOUNDARY_SOURCE),
        "parse_embedded_gps_content": parse_embedded_gps_content,
        **embedded_gps_limits,
    }


def local_sorted_registration_config(*, store_root: str, max_sets: int) -> dict[str, Any]:
    """Return a local-only sorted registration config for validation jobs."""

    return {
        **SORTED_MEDIA_REGISTRATION_DEFAULTS,
        "store_root": store_root,
        "max_sets": max_sets,
        "store_kind": "local",
    }


__all__ = [
    "local_sorted_registration_config",
    "op_config",
    "review_unsorted_intake_config",
]
