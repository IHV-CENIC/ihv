"""Declare Dagster assets for one selected sorted M3M set's ODM-to-STAC flow.

Each stage owns its planning, submission, or registration side effect while the shared schema
owner maps the environment-backed defaults and Dagster field types for every asset decorator.
"""

from __future__ import annotations

from typing import Any

from dagster import Bool, MetadataValue, Output, String, asset  # type: ignore[import-not-found]

from map.ingestion.catalog_backends import catalog_store_from_settings as _catalog_store
from map.ingestion.dagster_report_writers import write_configured_report as _write_report
from map.ingestion.dagster_sorted_odm_config import (
    SORTED_ODM_PIPELINE_DEFAULTS as _SORTED_ODM_PIPELINE_DEFAULTS,
)
from map.ingestion.dagster_schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from map.ingestion.scaleodm_submission import (
    write_scaleodm_submission_report as _write_scaleodm_submission_report,
)
from map.ingestion.sorted_odm_planning import (
    build_sorted_odm_pipeline_report_from_path as _build_plan,
)
from map.ingestion.sorted_odm_registration import (
    register_published_sorted_odm_products_from_path as _register_products,
)


@asset(
    group_name="sorted_odm_pipeline",
    description=(
        "STAGE 1/3: select one ready sorted M3M set and plan ODM plus COG publication."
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

    config = {**_SORTED_ODM_PIPELINE_DEFAULTS, **dict(context.op_config)}
    report = _build_plan(
        config["metadata_report_path"],
        selected_set_id=config["selected_set_id"],
        public_s3_base_url=config["public_s3_base_url"],
    )
    path, _ = _write_report(config, "plan_output_path", report)
    yield Output(
        {"output_path": str(path), "summary": dict(report.get("summary") or {})},
        metadata={"report_path": MetadataValue.path(str(path))},
    )


@asset(
    group_name="sorted_odm_pipeline",
    description="STAGE 2/3: write or explicitly submit the selected ScaleODM task.",
    config_schema=_config_schema_from_defaults(
        _SORTED_ODM_PIPELINE_DEFAULTS,
        {
            "apply_scaleodm": Bool,
            "scaleodm_submission_output_path": String,
            "scaleodm_url": String,
        },
    ),
)
def map_sorted_odm_02_scaleodm_submission(
    context,
    map_sorted_odm_01_plan: dict[str, Any],
) -> Any:
    """Write the ScaleODM plan by default; submit only with explicit apply config.

    Args:
        context: Dagster execution context providing optional stage configuration overrides.
        map_sorted_odm_01_plan: Output from the planning stage containing the plan path.

    Yields:
        One Dagster output with the submission-report path and summary.
    """

    config = {**_SORTED_ODM_PIPELINE_DEFAULTS, **dict(context.op_config)}
    report = _write_scaleodm_submission_report(
        map_sorted_odm_01_plan["output_path"],
        config["scaleodm_submission_output_path"],
        scaleodm_url=config["scaleodm_url"] or None,
        apply=bool(config["apply_scaleodm"]),
    )
    path = str(config["scaleodm_submission_output_path"])
    yield Output(
        {"output_path": path, "summary": dict(report.get("summary") or {})},
        metadata={"report_path": MetadataValue.path(path)},
    )


@asset(
    group_name="sorted_odm_pipeline",
    description="STAGE 3/3: register the source and only publicly verified ODM COG products.",
    config_schema=_config_schema_from_defaults(
        _SORTED_ODM_PIPELINE_DEFAULTS,
        {
            "stac_registration_output_path": String,
            "store_kind": String,
            "store_root": String,
        },
    ),
)
def map_sorted_odm_03_stac_registration(
    context,
    map_sorted_odm_02_scaleodm_submission: dict[str, Any],
) -> Any:
    """Register source and public orthomosaic records without cataloging missing COGs.

    Args:
        context: Dagster execution context providing optional stage configuration overrides.
        map_sorted_odm_02_scaleodm_submission: Output containing the submission-report path.

    Yields:
        One Dagster output with the registration-report path and summary.
    """

    config = {**_SORTED_ODM_PIPELINE_DEFAULTS, **dict(context.op_config)}
    store = _catalog_store(
        store_kind=config["store_kind"],
        store_root=config["store_root"],
    )
    report = _register_products(map_sorted_odm_02_scaleodm_submission["output_path"], store)
    path, _ = _write_report(config, "stac_registration_output_path", report)
    yield Output(
        {"output_path": str(path), "summary": dict(report.get("summary") or {})},
        metadata={"report_path": MetadataValue.path(str(path))},
    )


SORTED_ODM_PIPELINE_ASSETS = (
    map_sorted_odm_01_plan,
    map_sorted_odm_02_scaleodm_submission,
    map_sorted_odm_03_stac_registration,
)

__all__ = ["SORTED_ODM_PIPELINE_ASSETS"]
