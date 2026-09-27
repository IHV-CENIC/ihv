"""Build the safe selected sorted-set ODM Dagster run-config contract.

The selected-set job consumes this owner while ``dagster_run_config_helpers``
owns the common Dagster ``ops`` envelope shared by all map job configs.
"""

from __future__ import annotations

from typing import Any as _Any

from ingestion.dagster.dagster_sorted_odm_config import (
    SORTED_ODM_PIPELINE_DEFAULTS as _SORTED_ODM_PIPELINE_DEFAULTS,
)
from ingestion.dagster.dagster_run_config_helpers import (
    ops_run_config as _ops_run_config,
)


def map_sorted_odm_pipeline_run_config() -> dict[str, _Any]:
    """Return the selected-set ODM plan and verified-registration run config.

    Returns:
        Dagster config for planning expected products and registering only publicly
        verified COGs.
    """

    defaults = _SORTED_ODM_PIPELINE_DEFAULTS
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


__all__ = ["map_sorted_odm_pipeline_run_config"]
