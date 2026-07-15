"""Build the run-config contract for the selected sorted-set ODM pipeline."""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_sorted_odm_config import (
    SORTED_ODM_PIPELINE_DEFAULTS as _SORTED_ODM_PIPELINE_DEFAULTS,
)


def map_sorted_odm_pipeline_run_config() -> dict[str, Any]:
    """Return Dagster run config with the safe no-submission default."""

    defaults = _SORTED_ODM_PIPELINE_DEFAULTS
    return {
        "ops": {
            "map_sorted_odm_01_plan": {
                "config": {
                    key: defaults[key]
                    for key in (
                        "metadata_report_path",
                        "plan_output_path",
                        "public_s3_base_url",
                        "selected_set_id",
                    )
                }
            },
            "map_sorted_odm_02_scaleodm_submission": {
                "config": {
                    key: defaults[key]
                    for key in (
                        "apply_scaleodm",
                        "scaleodm_submission_output_path",
                        "scaleodm_url",
                    )
                }
            },
            "map_sorted_odm_03_stac_registration": {
                "config": {
                    key: defaults[key]
                    for key in (
                        "stac_registration_output_path",
                        "store_kind",
                        "store_root",
                    )
                }
            },
        }
    }


__all__ = ["map_sorted_odm_pipeline_run_config"]
