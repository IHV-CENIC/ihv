"""Build Dagster run config for the capacity-driven direct ODM batch."""

from __future__ import annotations

from typing import Any

from map.ingestion.dagster_direct_odm_batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DIRECT_ODM_BATCH_DEFAULTS,
)


def map_direct_odm_batch_run_config(
    *,
    approved_by: str | None = None,
    create_approval: bool | None = None,
    store_kind: str | None = None,
    submit: bool | None = None,
) -> dict[str, Any]:
    """Return configuration for one direct-ODM batch advancement tick."""

    config = dict(_DIRECT_ODM_BATCH_DEFAULTS)
    if approved_by is not None:
        config["approved_by"] = approved_by
    if create_approval is not None:
        config["create_approval"] = create_approval
    if store_kind is not None:
        config["store_kind"] = store_kind
    if submit is not None:
        config["submit"] = submit
    return {"ops": {"map_direct_odm_batch": {"config": config}}}


__all__ = ["map_direct_odm_batch_run_config"]
