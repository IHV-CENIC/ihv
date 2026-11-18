"""Environment-backed defaults for one selected sorted-set extractor run."""

from __future__ import annotations

import os as _os
from typing import Any

from ingestion.dagster.dagster_sorted_media_defaults import (
    SORTED_MEDIA_METADATA_REPORT_DEFAULTS as _SORTED_METADATA_DEFAULTS,
)
from ingestion.dagster.dagster_sorted_extractor_resources import (
    sorted_extractor_resource_profile as _sorted_extractor_resource_profile,
)
from common.config.environment import bool_env as _bool_env
from common.config.environment import int_env as _int_env

SORTED_EXTRACTOR_REPORT_DIR = "/var/lib/map-ingestion/reports"


def sorted_extractor_defaults() -> dict[str, Any]:
    """Return safe defaults for the selected source-only extractor job."""

    profile = _sorted_extractor_resource_profile()
    return {
        "apply_extraction": _bool_env("MAP_SORTED_EXTRACTOR_APPLY", False),
        "endpoint_url": _SORTED_METADATA_DEFAULTS["endpoint_url"],
        "extractor_local_root": _SORTED_METADATA_DEFAULTS["extractor_local_root"],
        "extractor_s3_temp_root": _os.environ.get(
            "MAP_SORTED_EXTRACTOR_S3_TEMP_ROOT",
            f"{SORTED_EXTRACTOR_REPORT_DIR}/extractor-temp",
        ),
        "max_extractor_input_bytes": _int_env(
            "MAP_SORTED_EXTRACTOR_MAX_INPUT_BYTES",
            int(_SORTED_METADATA_DEFAULTS["max_extractor_input_bytes"]),
        ),
        "max_extractor_media_files": _int_env("MAP_SORTED_EXTRACTOR_MAX_MEDIA_FILES", 0),
        "extractor_workers": _int_env(
            "MAP_SORTED_EXTRACTOR_WORKERS",
            int(profile["extractor_workers"]),
        ),
        "max_extractor_output_bytes": _SORTED_METADATA_DEFAULTS["max_extractor_output_bytes"],
        "output_path": _os.environ.get(
            "MAP_SORTED_EXTRACTOR_OUTPUT_PATH",
            f"{SORTED_EXTRACTOR_REPORT_DIR}/sorted-extractor-report.json",
        ),
        "selected_set_path": _os.environ.get("MAP_SORTED_EXTRACTOR_SET_PATH", ""),
        "s3_uri": _SORTED_METADATA_DEFAULTS["s3_uri"],
    }


SORTED_EXTRACTOR_DEFAULTS = sorted_extractor_defaults()

__all__ = [
    "SORTED_EXTRACTOR_DEFAULTS",
    "SORTED_EXTRACTOR_REPORT_DIR",
    "sorted_extractor_defaults",
]
