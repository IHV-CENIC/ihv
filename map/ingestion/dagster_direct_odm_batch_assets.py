"""Dagster asset for the durable capacity-driven direct ODM batch."""

from __future__ import annotations

from typing import Any

from dagster import Bool, Field, MetadataValue, Output, String, asset  # type: ignore[import-not-found]

from map.ingestion.dagster_direct_odm_batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DIRECT_ODM_BATCH_DEFAULTS,
)
from map.ingestion.direct_odm_batch_runner import (
    advance_direct_odm_batch as _advance_batch,
)


def _config_field(name: str, dagster_type: type) -> Field:
    """Return one direct-batch configuration field with a conservative default."""

    return Field(dagster_type, default_value=_DIRECT_ODM_BATCH_DEFAULTS[name])


@asset(
    group_name="direct_odm_batch",
    description=(
        "Persist or advance the approved M3M direct-ODM batch. Every queued still-image "
        "Job is submitted immediately; Kubernetes schedules only resources that fit."
    ),
    config_schema={
        "approval_manifest_path": _config_field("approval_manifest_path", String),
        "approved_by": _config_field("approved_by", String),
        "create_approval": _config_field("create_approval", Bool),
        "metadata_report_path": _config_field("metadata_report_path", String),
        "report_root": _config_field("report_root", String),
        "store_kind": _config_field("store_kind", String),
        "store_root": _config_field("store_root", String),
        "submit": _config_field("submit", Bool),
        "titiler_url": _config_field("titiler_url", String),
    },
)
def map_direct_odm_batch(context) -> Any:
    """Create or advance all approved direct ODM entries in one short scheduler tick."""

    config = {**_DIRECT_ODM_BATCH_DEFAULTS, **dict(context.op_config)}
    report = _advance_batch(**config)
    yield Output(
        report,
        metadata={
            "approval_manifest": MetadataValue.path(report["approval_manifest"]),
            "summary": MetadataValue.json(dict(report.get("summary") or {})),
        },
    )


DIRECT_ODM_BATCH_ASSETS = (map_direct_odm_batch,)

__all__ = ["DIRECT_ODM_BATCH_ASSETS"]
