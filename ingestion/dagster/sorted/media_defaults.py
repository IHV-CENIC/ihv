"""Define environment-backed defaults for Dagster sorted-media workflows."""

from __future__ import annotations

import os as _os
from typing import Any as _Any

from common.config.environment import bool_env as _bool_env
from common.config.environment import int_env as _int_env
from ingestion.contracts.sorted_media_scan_contracts import (
    DEFAULT_SORTED_MEDIA_URI as _DEFAULT_SORTED_MEDIA_URI,
)
from ingestion.dagster.config.artifact_config import (
    dagster_artifact_root_default as _dagster_artifact_root_default,
)
from ingestion.dagster.config.artifact_config import (
    dagster_report_path as _dagster_report_path,
)
from ingestion.dagster.config.media_environment import (
    DEFAULT_CLUSTER_BOUNDARY_SOURCE as _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
)
from ingestion.dagster.config.media_environment import (
    DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES as _DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES,
)
from ingestion.dagster.config.media_environment import (
    embedded_gps_defaults as _embedded_gps_defaults,
)


def sorted_media_store_root_default() -> str:
    """Return the configured local catalog root for sorted-media registration.

    Returns:
        The exact ``MAP_INGESTION_STORE_ROOT`` value when present, otherwise the maintained
        local catalog path.
    """

    return _os.environ.get("MAP_INGESTION_STORE_ROOT", "map/.local-ingestion")


def sorted_media_metadata_defaults() -> dict[str, _Any]:
    """Return defaults used by the sorted metadata asset and schedule.

    Returns:
        Dagster op config for sorted-media metadata reports, including source
        URI, output path, sidecar parsing, and extractor-output controls.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "s3_uri": _os.environ.get("MAP_SORTED_MEDIA_URI", _DEFAULT_SORTED_MEDIA_URI),
        "endpoint_url": _os.environ.get("S3_ENDPOINT_URL", ""),
        "sample_limit": int(_os.environ.get("MAP_SORTED_MEDIA_SAMPLE_LIMIT", "25")),
        "output_path": _os.environ.get(
            "MAP_SORTED_MEDIA_METADATA_REPORT_OUTPUT_PATH",
            _dagster_report_path("sorted-media-metadata-report.json"),
        ),
        "max_sidecar_bytes": int(
            _os.environ.get(
                "MAP_SORTED_MEDIA_MAX_SIDECAR_BYTES",
                str(_DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES),
            )
        ),
        "parse_sidecar_content": _bool_env("MAP_SORTED_MEDIA_PARSE_SIDECAR_CONTENT", True),
        "exclude_derivative_outputs": not _bool_env(
            "MAP_SORTED_MEDIA_INCLUDE_DERIVATIVE_OUTPUTS",
            False,
        ),
        "boundary_source": _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
        **_embedded_gps_defaults(
            "MAP_SORTED_MEDIA",
            default_max_media_bytes=0,
        ),
        "set_report_cache_root": _os.environ.get(
            "MAP_SORTED_MEDIA_SET_REPORT_CACHE_ROOT",
            _dagster_artifact_root_default("cache", "sorted-set-reports"),
        ),
        "partial_output_root": _os.environ.get(
            "MAP_SORTED_MEDIA_METADATA_PARTIAL_OUTPUT_ROOT",
            _dagster_artifact_root_default("reports", "sorted-media-metadata-set-parts"),
        ),
        "final_report_root": _os.environ.get(
            "MAP_SORTED_MEDIA_FINAL_REPORT_ROOT",
            _dagster_artifact_root_default("reports"),
        ),
        "record_extractor_outputs": _bool_env(
            "MAP_SORTED_MEDIA_RECORD_EXTRACTOR_OUTPUTS",
            False,
        ),
        "extractor_local_root": _os.environ.get(
            "MAP_SORTED_MEDIA_EXTRACTOR_LOCAL_ROOT",
            "",
        ),
        "extractor_s3_temp_root": _os.environ.get(
            "MAP_SORTED_MEDIA_EXTRACTOR_S3_TEMP_ROOT",
            "",
        ),
        "max_extractor_input_bytes": _int_env(
            "MAP_SORTED_MEDIA_MAX_EXTRACTOR_INPUT_BYTES",
            1_000_000_000,
        ),
        "max_extractor_output_bytes": _int_env(
            "MAP_SORTED_MEDIA_MAX_EXTRACTOR_OUTPUT_BYTES",
            64_000,
        ),
    }


def sorted_media_registration_defaults() -> dict[str, _Any]:
    """Return default config for sorted-media registration in Dagster.

    Registration and sorted-metadata reporting share ``MAP_SORTED_MEDIA_URI``. A Dagster
    ``s3_uri`` op-config value is the explicit way to target a different source for one run.

    Returns:
        Dagster op config for registering sorted media into the configured
        catalog store.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "s3_uri": _os.environ.get("MAP_SORTED_MEDIA_URI", _DEFAULT_SORTED_MEDIA_URI),
        "endpoint_url": _os.environ.get("S3_ENDPOINT_URL", ""),
        "max_sets": _int_env("MAP_REGISTER_SORTED_MEDIA_MAX_SETS", 0),
        "sample_limit": _int_env("MAP_REGISTER_SORTED_MEDIA_SAMPLE_LIMIT", 25),
        "store_root": sorted_media_store_root_default(),
        "store_kind": _os.environ.get("MAP_REGISTER_SORTED_MEDIA_STORE_KIND", "local"),
    }


SORTED_MEDIA_METADATA_REPORT_DEFAULTS = sorted_media_metadata_defaults()
SORTED_MEDIA_REGISTRATION_DEFAULTS = sorted_media_registration_defaults()

__all__ = [
    "SORTED_MEDIA_METADATA_REPORT_DEFAULTS",
    "SORTED_MEDIA_REGISTRATION_DEFAULTS",
    "sorted_media_metadata_defaults",
    "sorted_media_registration_defaults",
    "sorted_media_store_root_default",
]
