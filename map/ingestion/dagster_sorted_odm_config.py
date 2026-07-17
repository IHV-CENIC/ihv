"""Environment-backed defaults for the selected sorted-set ODM Dagster pipeline."""

from __future__ import annotations

import os as _os
from typing import Any

from map.ingestion.dagster_env import bool_env as _bool_env
from map.ingestion.sorted_odm_contracts import PUBLIC_S3_BASE_URL as _PUBLIC_S3_BASE_URL

SORTED_ODM_REPORT_DIR = "/var/lib/map-ingestion/reports"


def sorted_odm_pipeline_defaults() -> dict[str, Any]:
    """Return defaults for the one-set ODM-to-COG-to-STAC Dagster pipeline."""

    return {
        "apply_scaleodm": _bool_env("MAP_SORTED_ODM_APPLY_SCALEODM", False),
        "metadata_report_path": _os.environ.get(
            "MAP_SORTED_ODM_METADATA_REPORT_PATH",
            f"{SORTED_ODM_REPORT_DIR}/sorted-media-metadata-report.json",
        ),
        "plan_output_path": _os.environ.get(
            "MAP_SORTED_ODM_PLAN_OUTPUT_PATH",
            f"{SORTED_ODM_REPORT_DIR}/sorted-odm-plan.json",
        ),
        "public_s3_base_url": _os.environ.get(
            "MAP_SORTED_ODM_PUBLIC_S3_BASE_URL", _PUBLIC_S3_BASE_URL
        ),
        "scaleodm_submission_output_path": _os.environ.get(
            "MAP_SORTED_ODM_SUBMISSION_OUTPUT_PATH",
            f"{SORTED_ODM_REPORT_DIR}/sorted-odm-submission.json",
        ),
        "scaleodm_url": _os.environ.get("MAP_SCALEODM_URL", ""),
        "selected_set_id": _os.environ.get("MAP_SORTED_ODM_SET_ID", ""),
        "stac_registration_output_path": _os.environ.get(
            "MAP_SORTED_ODM_STAC_OUTPUT_PATH",
            f"{SORTED_ODM_REPORT_DIR}/sorted-odm-stac-registration.json",
        ),
        "store_kind": _os.environ.get("MAP_SORTED_ODM_STORE_KIND", "local"),
        "store_root": _os.environ.get(
            "MAP_SORTED_ODM_STORE_ROOT",
            f"{SORTED_ODM_REPORT_DIR}/sorted-odm-catalog",
        ),
    }


SORTED_ODM_PIPELINE_DEFAULTS = sorted_odm_pipeline_defaults()

__all__ = [
    "SORTED_ODM_PIPELINE_DEFAULTS",
    "SORTED_ODM_REPORT_DIR",
    "sorted_odm_pipeline_defaults",
]
