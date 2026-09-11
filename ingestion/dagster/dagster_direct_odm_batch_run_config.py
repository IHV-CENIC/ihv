"""Build the capacity-driven direct-ODM Dagster run-config contract.

The direct-ODM scheduler consumes this owner while ``dagster_run_config_helpers``
owns the common Dagster ``ops`` envelope.
"""

from __future__ import annotations

from typing import Any as _Any

from ingestion.dagster.dagster_direct_odm_batch_config import (
    DIRECT_ODM_BATCH_DEFAULTS as _DIRECT_ODM_BATCH_DEFAULTS,
)
from ingestion.dagster.dagster_run_config_helpers import (
    ops_run_config as _ops_run_config,
)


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

    config = dict(_DIRECT_ODM_BATCH_DEFAULTS)
    if approved_by is not None:
        config["approved_by"] = approved_by
    if create_approval is not None:
        config["create_approval"] = create_approval
    if store_kind is not None:
        config["store_kind"] = store_kind
    if submit is not None:
        config["submit"] = submit
    return _ops_run_config({"map_direct_odm_batch": config})


__all__ = ["map_direct_odm_batch_run_config"]
