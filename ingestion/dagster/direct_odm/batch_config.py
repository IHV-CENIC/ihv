"""Defaults and run config for the approved capacity-driven ODM batch."""

from __future__ import annotations

import os as _os
from typing import Any as _Any

from common.config.environment import bool_env as _bool_env
from ingestion.dagster.config.artifact_config import (
    DAGSTER_REPORT_DIR as _DAGSTER_REPORT_DIR,
)
from ingestion.dagster.config.artifact_config import (
    dagster_report_path as _dagster_report_path,
)
from ingestion.dagster.config.run_config_helpers import (
    ops_run_config as _ops_run_config,
)


def direct_odm_batch_defaults() -> dict[str, _Any]:
    """Return safe defaults for the durable direct-ODM batch advance job."""

    return {
        "approval_manifest_path": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_APPROVAL_MANIFEST",
            _dagster_report_path("direct-odm-batch-approval.json"),
        ),
        "approved_by": _os.environ.get("MAP_DIRECT_ODM_BATCH_APPROVED_BY", "operator"),
        "create_approval": _bool_env("MAP_DIRECT_ODM_BATCH_CREATE_APPROVAL", False),
        "metadata_report_path": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_METADATA_REPORT_PATH",
            _dagster_report_path("sorted-media-metadata-report.json"),
        ),
        "report_root": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_REPORT_ROOT", _DAGSTER_REPORT_DIR
        ),
        "store_kind": _os.environ.get("MAP_DIRECT_ODM_BATCH_STORE_KIND", "local"),
        "store_root": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_STORE_ROOT",
            _dagster_report_path("direct-odm-batch-catalog"),
        ),
        "submit": _bool_env("MAP_DIRECT_ODM_BATCH_SUBMIT", False),
        "titiler_url": _os.environ.get(
            "MAP_DIRECT_ODM_BATCH_TITILER_URL",
            "http://map-titiler.ihv-cenic.svc:8000",
        ),
    }


DIRECT_ODM_BATCH_DEFAULTS = direct_odm_batch_defaults()


def map_direct_odm_batch_run_config(
    *,
    approved_by: str | None = None,
    create_approval: bool | None = None,
    store_kind: str | None = None,
    submit: bool | None = None,
) -> dict[str, _Any]:
    """Return config for one direct-ODM batch advancement tick.

    Args:
        approved_by: Optional approval identity for a newly persisted batch.
        create_approval: Whether to create the approval manifest before planning.
        store_kind: Optional catalog-store override for this tick.
        submit: Whether to submit approved direct-ODM jobs.

    Returns:
        Dagster config for the direct-ODM batch asset, with only supplied
        optional values overriding the environment-backed defaults.
    """

    overrides = {
        "approved_by": approved_by,
        "create_approval": create_approval,
        "store_kind": store_kind,
        "submit": submit,
    }
    config = DIRECT_ODM_BATCH_DEFAULTS | {
        key: value for key, value in overrides.items() if value is not None
    }
    return _ops_run_config({"map_direct_odm_batch": config})


__all__ = [
    "DIRECT_ODM_BATCH_DEFAULTS",
    "direct_odm_batch_defaults",
    "map_direct_odm_batch_run_config",
]
