"""Prepare one direct-ODM approval entry for durable state advancement.

The batch runner owns manifest lifecycle and aggregate reports. This module owns terminal-state
handling, deterministic plan construction, and per-entry plan persistence before delegating
execution transitions to :mod:`ingestion.odm.direct.batch_transitions`. A completed entry
whose claim workspace cleanup is pending or submitted advances that cleanup with
:mod:`ingestion.odm.direct.workspace_cleanup`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingestion.odm.direct import batch_transitions as _transitions
from ingestion.odm.direct import workspace_cleanup as _cleanup
from ingestion.odm.direct.entry_outputs import apply_entry_outputs as _apply_entry_outputs
from ingestion.odm.sorted.planning import (
    build_sorted_odm_pipeline_report as _build_plan,
)
from common.io.json_helpers import (
    write_json_object_atomically as _write_json_object_atomically,
)


@dataclass(frozen=True)
class DirectOdmBatchEntryContext:
    """Provide one batch tick's immutable context to every approval entry.

    Attributes:
        metadata: Sorted-media metadata report used to rebuild one candidate plan.
        report_directory: Root for plans and publication evidence.
        batch_id: Stable identifier embedded in rendered Kubernetes Job labels.
        submit: Whether this tick may create Kubernetes Jobs.
        store_kind: Catalog backend selected for completed product registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used for public COG verification.
        batch_api: Kubernetes BatchV1 API-compatible client.
    """

    metadata: Mapping[str, Any]
    report_directory: Path
    batch_id: str
    submit: bool
    store_kind: str
    store_root: str | Path
    titiler_url: str
    batch_api: Any


def advance_direct_odm_batch_entry(
    entry: dict[str, Any],
    *,
    context: DirectOdmBatchEntryContext,
) -> dict[str, str]:
    """Advance one candidate through download, ODM, and publication states.

    Args:
        entry: Mutable approval-manifest candidate to advance.
        context: Immutable batch-level configuration and transport dependencies.

    Returns:
        Candidate dataset ID and state after this scheduler tick.
    """

    execution = entry.setdefault("execution", {"state": "queued", "report_paths": {}})
    state = str(execution.get("state") or "queued")
    dataset_id = str(entry["dataset_id"])
    if state == "completed" and _cleanup.cleanup_in_progress(execution):
        _cleanup.advance_workspace_cleanup(
            entry,
            execution,
            batch_id=context.batch_id,
            submit=context.submit,
            batch_api=context.batch_api,
        )
    if state in {"completed", "failed"}:
        return {"dataset_id": dataset_id, "state": state}
    plan = _build_plan(
        _entry_metadata(entry, context), selected_set_id=str(entry["relative_set_path"])
    )
    if not plan.get("orthomosaic_products"):
        execution["state"] = "failed"
        execution["reason"] = "batch_entry_not_plannable"
        return {"dataset_id": dataset_id, "state": "failed"}
    plan = _apply_entry_outputs(plan, entry)
    plan_path = context.report_directory / "direct-odm-batch" / f"{dataset_id}-plan.json"
    _write_json_object_atomically(plan_path, plan)
    execution.setdefault("report_paths", {})["plan"] = str(plan_path)
    product = dict(plan["orthomosaic_products"][0])
    return _transitions.advance_execution_state(
        entry,
        execution,
        plan,
        product,
        context=context,
    )


def _entry_metadata(
    entry: Mapping[str, Any], context: DirectOdmBatchEntryContext
) -> Mapping[str, Any]:
    """Return the metadata report that plans an entry.

    The rerun of a processing group keeps the set record of its group in
    ``group_set_record``, as no report lists the group. The other entries plan from the
    report of the tick.
    """

    record = entry.get("group_set_record")
    if record is None:
        return context.metadata
    return {
        "source": dict(context.metadata.get("source") or {}),
        "set_validation": {"sets": [record]},
    }


__all__ = ["DirectOdmBatchEntryContext", "advance_direct_odm_batch_entry"]
