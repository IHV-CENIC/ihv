"""Define environment-backed defaults for Dagster unsorted-media intake."""

from __future__ import annotations

import os as _os
from typing import Any as _Any

from common.config.environment import bool_env as _bool_env
from common.config.environment import int_env as _int_env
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
from ingestion.intake.unsorted_intake_options import (
    DEFAULT_SORTED_PREFIX as _DEFAULT_SORTED_PREFIX,
)
from ingestion.intake.unsorted_intake_options import (
    DEFAULT_UNSORTED_MEDIA_URI as _DEFAULT_UNSORTED_MEDIA_URI,
)


def unsorted_media_intake_defaults() -> dict[str, _Any]:
    """Return defaults used by the unsorted intake asset and schedule.

    Returns:
        Dagster op config for scanning unsorted media, including source URI,
        report path, sorted prefix, sampling limits, sidecar parsing, embedded
        GPS parsing, and extractor-output controls.

    Raises:
        ValueError: If an integer environment override cannot be parsed.
    """

    return {
        "s3_uri": _os.environ.get("MAP_UNSORTED_MEDIA_URI", _DEFAULT_UNSORTED_MEDIA_URI),
        "endpoint_url": _os.environ.get("S3_ENDPOINT_URL", ""),
        "output_path": _os.environ.get(
            "MAP_UNSORTED_MEDIA_INTAKE_OUTPUT_PATH",
            _dagster_report_path("unsorted-media-intake-report.json"),
        ),
        "sorted_prefix": _os.environ.get("MAP_SORTED_PREFIX", _DEFAULT_SORTED_PREFIX),
        "sample_limit": int(_os.environ.get("MAP_UNSORTED_SAMPLE_LIMIT", "25")),
        "max_sets": _int_env("MAP_UNSORTED_MAX_SETS", 0),
        "max_sidecar_bytes": int(
            _os.environ.get(
                "MAP_UNSORTED_MAX_SIDECAR_BYTES",
                str(_DEFAULT_MEDIA_REVIEW_MAX_SIDECAR_BYTES),
            )
        ),
        "parse_sidecar_content": _bool_env("MAP_UNSORTED_PARSE_SIDECAR_CONTENT", True),
        "boundary_source": _DEFAULT_CLUSTER_BOUNDARY_SOURCE,
        **_embedded_gps_defaults(
            "MAP_UNSORTED",
            default_max_media_bytes=0,
        ),
        "set_report_cache_root": _os.environ.get(
            "MAP_UNSORTED_SET_REPORT_CACHE_ROOT",
            _dagster_artifact_root_default("cache", "unsorted-set-reports"),
        ),
        "partial_output_root": _os.environ.get(
            "MAP_UNSORTED_INTAKE_PARTIAL_OUTPUT_ROOT",
            _dagster_artifact_root_default("reports", "unsorted-media-intake-set-parts"),
        ),
        "i360_reference_report_path": _os.environ.get(
            "MAP_UNSORTED_I360_REFERENCE_REPORT_PATH", ""
        ),
        "processed_copy_report_path": _os.environ.get(
            "MAP_UNSORTED_PROCESSED_COPY_REPORT_PATH",
            _dagster_report_path("sorting-copy-report.json"),
        ),
        "record_extractor_outputs": _bool_env(
            "MAP_UNSORTED_RECORD_EXTRACTOR_OUTPUTS",
            False,
        ),
        "extractor_local_root": _os.environ.get("MAP_UNSORTED_EXTRACTOR_LOCAL_ROOT", ""),
        "max_extractor_output_bytes": _int_env(
            "MAP_UNSORTED_MAX_EXTRACTOR_OUTPUT_BYTES",
            64_000,
        ),
    }


UNSORTED_MEDIA_INTAKE_DEFAULTS = unsorted_media_intake_defaults()

__all__ = ["UNSORTED_MEDIA_INTAKE_DEFAULTS", "unsorted_media_intake_defaults"]
