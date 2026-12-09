"""Defaults and run config for the selected sorted-set ODM Dagster pipeline."""

from __future__ import annotations

import os as _os
from typing import Any as _Any

from ingestion.dagster.dagster_artifact_config import (
    dagster_report_path as _dagster_report_path,
)
from ingestion.dagster.dagster_run_config_helpers import (
    ops_run_config as _ops_run_config,
)
from ingestion.sorting.sorted_odm_contracts import PUBLIC_S3_BASE_URL as _PUBLIC_S3_BASE_URL


def sorted_odm_pipeline_defaults() -> dict[str, _Any]:
    """Return defaults for the one-set ODM-to-COG-to-STAC Dagster pipeline."""

    return {
        "metadata_report_path": _os.environ.get(
            "MAP_SORTED_ODM_METADATA_REPORT_PATH",
            _dagster_report_path("sorted-media-metadata-report.json"),
        ),
        "plan_output_path": _os.environ.get(
            "MAP_SORTED_ODM_PLAN_OUTPUT_PATH",
            _dagster_report_path("sorted-odm-plan.json"),
        ),
        "public_s3_base_url": _os.environ.get(
            "MAP_SORTED_ODM_PUBLIC_S3_BASE_URL", _PUBLIC_S3_BASE_URL
        ),
        "selected_set_id": _os.environ.get("MAP_SORTED_ODM_SET_ID", ""),
        "stac_registration_output_path": _os.environ.get(
            "MAP_SORTED_ODM_STAC_OUTPUT_PATH",
            _dagster_report_path("sorted-odm-stac-registration.json"),
        ),
        "position_review_path": _os.environ.get("MAP_SORTED_ODM_POSITION_REVIEW_PATH", ""),
        "store_kind": _os.environ.get("MAP_SORTED_ODM_STORE_KIND", "local"),
        "store_root": _os.environ.get(
            "MAP_SORTED_ODM_STORE_ROOT",
            _dagster_report_path("sorted-odm-catalog"),
        ),
    }


SORTED_ODM_PIPELINE_DEFAULTS = sorted_odm_pipeline_defaults()


def map_sorted_odm_pipeline_run_config() -> dict[str, _Any]:
    """Return the selected-set ODM plan and verified-registration run config.

    Returns:
        Dagster config for planning expected products and registering only publicly
        verified COGs.
    """

    defaults = SORTED_ODM_PIPELINE_DEFAULTS
    return _ops_run_config(
        {
            "map_sorted_odm_01_plan": {
                key: defaults[key]
                for key in (
                    "metadata_report_path",
                    "plan_output_path",
                    "public_s3_base_url",
                    "selected_set_id",
                )
            },
            "map_sorted_odm_02_stac_registration": {
                key: defaults[key]
                for key in (
                    "stac_registration_output_path",
                    "position_review_path",
                    "store_kind",
                    "store_root",
                )
            },
        }
    )


__all__ = [
    "SORTED_ODM_PIPELINE_DEFAULTS",
    "map_sorted_odm_pipeline_run_config",
    "sorted_odm_pipeline_defaults",
]
