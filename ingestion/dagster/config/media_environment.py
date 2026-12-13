"""Read environment-backed defaults shared by Dagster media workflows.

Sorted metadata and unsorted intake keep independent environment-variable prefixes while
sharing embedded-GPS field construction, the cluster boundary source, and the sidecar byte
limit. Workflow-specific source, report, and catalog defaults belong to their direct owners.
"""

from __future__ import annotations

import os as _os
from typing import Any as _Any

from common.config.environment import bool_env as _bool_env
from common.config.environment import int_env as _int_env
from ingestion.catalog.live.spatial_boundary_source import (
    POSTGIS_BOUNDARY_SOURCE as _POSTGIS_BOUNDARY_SOURCE,
)
from ingestion.dagster.config.artifact_config import (
    dagster_artifact_root_default as _dagster_artifact_root_default,
)

DEFAULT_CLUSTER_BOUNDARY_SOURCE = _POSTGIS_BOUNDARY_SOURCE
DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES = 8_000_000


def embedded_gps_defaults(
    env_prefix: str,
    *,
    default_max_media_bytes: int,
) -> dict[str, _Any]:
    """Return embedded-GPS defaults for one independently scoped media workflow.

    Args:
        env_prefix: Environment-variable prefix for one workflow, such as
            ``MAP_UNSORTED`` or ``MAP_SORTED_MEDIA``.
        default_max_media_bytes: Bounded media-byte default for the workflow.

    Returns:
        Shared embedded-GPS extraction, limits, sidecar preference, and cache-root defaults.

    Raises:
        ValueError: If a configured integer override cannot be parsed.
    """

    return {
        "parse_embedded_gps_content": _bool_env(
            f"{env_prefix}_PARSE_EMBEDDED_GPS_CONTENT",
            True,
        ),
        "max_embedded_gps_files_per_set": _int_env(
            f"{env_prefix}_MAX_EMBEDDED_GPS_FILES_PER_SET",
            0,
        ),
        "max_embedded_gps_sets": _int_env(f"{env_prefix}_MAX_EMBEDDED_GPS_SETS", 0),
        "max_embedded_gps_media_bytes": _int_env(
            f"{env_prefix}_MAX_EMBEDDED_GPS_MEDIA_BYTES",
            default_max_media_bytes,
        ),
        "embedded_gps_max_points": _int_env(
            f"{env_prefix}_EMBEDDED_GPS_MAX_POINTS",
            500,
        ),
        "embedded_gps_sample_every": _int_env(
            f"{env_prefix}_EMBEDDED_GPS_SAMPLE_EVERY",
            1,
        ),
        "skip_embedded_gps_when_sidecar_points": not _bool_env(
            f"{env_prefix}_EXTRACT_EMBEDDED_GPS_WITH_SIDECARS",
            False,
        ),
        "embedded_gps_cache_root": _os.environ.get(
            f"{env_prefix}_EMBEDDED_GPS_CACHE_ROOT",
            _dagster_artifact_root_default("cache", "embedded-gps"),
        ),
    }


__all__ = [
    "DEFAULT_CLUSTER_BOUNDARY_SOURCE",
    "DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES",
    "embedded_gps_defaults",
]
