"""Declare the Dagster asset for the durable capacity-driven direct ODM batch.

The asset keeps batch advancement local while the shared Dagster schema owner maps its defaults
and field types into the decorator's configuration contract.
"""

from __future__ import annotations

from typing import Any

from ingestion.dagster.config.schema import (
    config_schema_from_defaults as _config_schema_from_defaults,
)
from ingestion.dagster.config.schema import (
    runtime_config_from_defaults as _runtime_config_from_defaults,
)
from ingestion.dagster.direct_odm.batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DIRECT_ODM_BATCH_DEFAULTS,
)
from ingestion.odm.runner import (
    advance_direct_odm_batch as _advance_batch,
)

from dagster import Bool, MetadataValue, Output, String, asset  # type: ignore[import-not-found]


@asset(
    group_name="direct_odm_batch",
    description=(
        "Persist or advance the approved M3M direct-ODM batch. Every queued still-image "
        "Job is submitted immediately; Kubernetes schedules only resources that fit."
    ),
    config_schema=_config_schema_from_defaults(
        _DIRECT_ODM_BATCH_DEFAULTS,
        {
            "approval_manifest_path": String,
            "approved_by": String,
            "create_approval": Bool,
            "metadata_report_path": String,
            "report_root": String,
            "store_kind": String,
            "store_root": String,
            "submit": Bool,
            "titiler_url": String,
        },
    ),
)
def map_direct_odm_batch(context) -> Any:
    """Create or advance all approved direct ODM entries in one scheduler tick.

    Args:
        context: Dagster execution context providing optional asset configuration overrides.

    Yields:
        One Dagster output containing the batch report and its approval/summary metadata.
    """

    config = _runtime_config_from_defaults(
        _DIRECT_ODM_BATCH_DEFAULTS,
        context.op_config,
    )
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
