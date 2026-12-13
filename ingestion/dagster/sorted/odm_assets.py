"""Declare Dagster assets for one selected sorted M3M set's ODM-to-STAC flow.

The plan records expected direct-ODM and publication products; the registration stage consumes
that plan directly and writes only publicly verified products to the selected catalog.
"""

from __future__ import annotations

from typing import Any

from ingestion.catalog.catalog_backends import catalog_store_from_settings as _catalog_store
from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.reports.stage_outputs import report_stage_output as _report_stage_output
from ingestion.dagster.reports.writers import write_configured_report as _write_report
from ingestion.dagster.sorted.odm_config import (
    SORTED_ODM_PIPELINE_DEFAULTS as _SORTED_ODM_PIPELINE_DEFAULTS,
)
from ingestion.odm.sorted.planning import (
    build_sorted_odm_pipeline_report_from_path as _build_plan,
)
from ingestion.odm.sorted.registration import (
    register_published_sorted_odm_products_from_path as _register_products,
)
from ingestion.odm.sorted.rtk_gate import (
    prepare_verified_sorted_odm_plan as _prepare_verified_plan,
)

from dagster import MetadataValue, Output, String, asset  # type: ignore[import-not-found]


@asset(
    group_name="sorted_odm_pipeline",
    description=(
        "STAGE 1/2: select one ready sorted M3M set and plan ODM plus COG publication."
    ),
    config_schema=_config_schema_from_defaults(
        _SORTED_ODM_PIPELINE_DEFAULTS,
        {
            "metadata_report_path": String,
            "plan_output_path": String,
            "public_s3_base_url": String,
            "selected_set_id": String,
        },
    ),
)
def map_sorted_odm_01_plan(context) -> Any:
    """Write the selected sorted-set ODM and COG-publication plan.

    Args:
        context: Dagster execution context providing optional stage configuration overrides.

    Yields:
        One Dagster output with the plan path and summary for later pipeline stages.
    """

    config = _runtime_config_from_defaults(
        _SORTED_ODM_PIPELINE_DEFAULTS,
        context.op_config,
    )
    report = _build_plan(
        config["metadata_report_path"],
        selected_set_id=config["selected_set_id"],
        public_s3_base_url=config["public_s3_base_url"],
    )
    path, _ = _write_report(config, "plan_output_path", report)
    yield Output(
        _report_stage_output(path, report),
        metadata={"report_path": MetadataValue.path(str(path))},
    )


@asset(
    group_name="sorted_odm_pipeline",
    description="STAGE 2/2: register the source and only publicly verified ODM COG products.",
    config_schema=_config_schema_from_defaults(
        _SORTED_ODM_PIPELINE_DEFAULTS,
        {
            "stac_registration_output_path": String,
            "position_review_path": String,
            "store_kind": String,
            "store_root": String,
        },
    ),
)
def map_sorted_odm_02_stac_registration(
    context,
    map_sorted_odm_01_plan: dict[str, Any],
) -> Any:
    """Register source and public orthomosaic records without cataloging missing COGs.

    Args:
        context: Dagster execution context providing optional stage configuration overrides.
        map_sorted_odm_01_plan: Output containing the canonical derivative-plan path.

    Yields:
        One Dagster output with the registration-report path and summary.
    """

    config = _runtime_config_from_defaults(
        _SORTED_ODM_PIPELINE_DEFAULTS,
        context.op_config,
    )
    _prepare_verified_plan(
        map_sorted_odm_01_plan["output_path"],
        position_review_path=config["position_review_path"],
    )
    store = _catalog_store(
        store_kind=config["store_kind"],
        store_root=config["store_root"],
    )
    report = _register_products(map_sorted_odm_01_plan["output_path"], store)
    path, _ = _write_report(config, "stac_registration_output_path", report)
    yield Output(
        _report_stage_output(path, report),
        metadata={"report_path": MetadataValue.path(str(path))},
    )


SORTED_ODM_PIPELINE_ASSETS = (
    map_sorted_odm_01_plan,
    map_sorted_odm_02_stac_registration,
)

__all__ = ["SORTED_ODM_PIPELINE_ASSETS"]
