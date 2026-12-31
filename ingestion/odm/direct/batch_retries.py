"""Submit operator-selected direct-ODM processor retries and retain failed-job evidence.

Legacy retries reuse the CephFS workspace. Local retries download sources again. A staged
entry retries its failed stage Job on the kept workspace, or its first stage after a failed
metadata Job. An entry that restored the workspace of another run has no metadata Job of its
own, so its retry checks none. After an OOM kill of a stage Job, the retry raises the memory
of that stage by half, up to its cap, and records the new value on the entry. A retry after a
review stop of the pose recipe can change the recipe choices of the entry, such as the
reviewed check record.
The shared Kubernetes owner submits and records replacement Job identity. This owner
persists the selected approval mutation and audit. The batch tick advances the replacement."""

from __future__ import annotations

import math
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    load_json_object as _load_json_object,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import utc_now_iso as _utc_now_iso
from ingestion.odm.direct import batch_kubernetes as _kubernetes
from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_retry_job_name as _direct_retry_job_name,
)
from ingestion.odm.direct.metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
    odm_retry_metadata_job_name,
)
from ingestion.odm.direct import pose_recipe, retry_policy
from ingestion.odm.direct.batch_process_job import OOM_EXIT_CODE
from ingestion.odm.direct.batch_profiles import (
    direct_odm_stage_memory_cap_gib,
    direct_odm_stage_profile,
)
from ingestion.odm.direct.processor_stages import checked_stage, staged_processor
from ingestion.odm.direct.workspace_reuse import first_stage
from ingestion.odm.direct.retry_jobs import build_retry_processor as _build_retry_processor


def retry_failed_direct_odm_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    retry_token: str,
    reason: str,
    batch_api: Any | None = None,
    retried_at: str | None = None,
    recipe_changes: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Submit one explicit retry with the workspace policy of its source entry.

    Direct processors are costly, so this is intentionally operator-selected rather than an
    automatic retry. The completed or failed source Job remains available for diagnostics while
    the manifest records a distinct replacement Job that the normal batch tick can advance.

    Args:
        approval_manifest_path: Durable approval manifest to update.
        report_root: Root directory for the retry audit artifact.
        dataset_id: Durable ID of the failed candidate to retry.
        retry_token: Operator-selected token included in the replacement Job name.
        reason: Auditable explanation for the explicit retry.
        batch_api: Optional Kubernetes BatchV1 API-compatible client.
        retried_at: Optional UTC timestamp for deterministic audit output.
        recipe_changes: Pose recipe choices that the entry takes before the retry, from
            :data:`~ingestion.odm.direct.pose_recipe.RECIPE_CHOICE_FIELDS`. The retry history
            and the audit record them.

    Returns:
        Dataset ID, replacement Job name, and its processing state.

    Raises:
        ValueError: If the entry has no failed processor or versioned metadata stage,
            its required metadata preflight has not succeeded, or the token, reason,
            metadata identity, recipe change, or replacement Job is invalid.
    """

    changes = dict(recipe_changes or {})
    others = sorted(set(changes) - set(pose_recipe.RECIPE_CHOICE_FIELDS))
    if others:
        raise ValueError(
            f"a retry can change only {pose_recipe.RECIPE_CHOICE_FIELDS}: {', '.join(others)}"
        )

    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    request = retry_policy.open_failed_entry_action(
        manifest,
        dataset_id,
        retry_token=retry_token,
        reason=reason,
        action="direct ODM retry",
    )
    entry, execution = request.entry, request.execution
    retry_token, reason = request.retry_token, request.reason
    previous_stage = retry_policy.failed_retry_stage(execution, dataset_id)
    previous_job_name = str(execution[f"{previous_stage}_job_name"])
    previous_job_namespace = _kubernetes.job_namespace(
        execution, f"{previous_stage}_job_namespace"
    )

    metadata_name = odm_metadata_job_name(dataset_id)
    recorded_version = execution.get("odm_metadata_orientation_version")
    metadata_retry_token = execution.get("odm_metadata_retry_token")
    # An entry that restored the workspace of another run has that run's metadata records.
    reused_metadata = execution.get("odm_metadata_reused_from") is not None
    if previous_stage == "odm_metadata":
        metadata_name = odm_retry_metadata_job_name(dataset_id, retry_token)
    elif recorded_version == ORIENTATION_PREFLIGHT_VERSION and not reused_metadata:
        if metadata_retry_token is not None:
            if (
                not isinstance(metadata_retry_token, str)
                or not metadata_retry_token
                or metadata_retry_token != metadata_retry_token.strip()
            ):
                raise ValueError("direct ODM retry has an invalid metadata retry token")
            metadata_name = odm_retry_metadata_job_name(dataset_id, metadata_retry_token)
        if execution.get("odm_metadata_job_name") != metadata_name:
            raise ValueError("direct ODM retry has a mismatched orientation metadata Job")
    elif recorded_version is None:
        metadata_name = odm_retry_metadata_job_name(dataset_id, retry_token)
    elif recorded_version != ORIENTATION_PREFLIGHT_VERSION:
        raise ValueError(
            "direct ODM retry requires a versioned orientation metadata preflight"
        )

    client = batch_api or _kubernetes.batch_api()
    if previous_stage == "odm_metadata" and _kubernetes.job_state(
        client, previous_job_name, namespace=previous_job_namespace
    ) not in {"failed", "missing"}:
        raise ValueError("direct ODM retry requires a failed or missing metadata Job")
    metadata_namespace = (
        _kubernetes.job_namespace(execution, "odm_metadata_job_namespace")
        if recorded_version == ORIENTATION_PREFLIGHT_VERSION
        and previous_stage != "odm_metadata"
        else _DIRECT_ODM_JOB_NAMESPACE
    )
    if (
        not reused_metadata
        and _kubernetes.job_state(client, metadata_name, namespace=metadata_namespace)
        != "succeeded"
    ):
        raise ValueError("direct ODM retry requires a successful orientation metadata Job")
    retry_name = _direct_retry_job_name(dataset_id, retry_token)
    retry_namespace = _DIRECT_ODM_JOB_NAMESPACE
    if _kubernetes.job_state(client, retry_name, namespace=retry_namespace) != "missing":
        raise ValueError(f"direct ODM retry Job already exists: {retry_name}")

    local_workspace = entry.get("workspace_mode") == "node_local"
    odm_stage = None
    memory_raise = None
    if staged_processor(entry):
        odm_stage = (
            checked_stage(execution.get("odm_stage") or first_stage(entry))
            if previous_stage == "direct_odm"
            else first_stage(entry)
        )
        if (
            previous_stage == "direct_odm"
            and execution.get("odm_stage_exit_code") == OOM_EXIT_CODE
        ):
            memory_raise = _raise_stage_memory(entry, odm_stage)
    # The manifest is written only after the submit, so a refused change leaves it as it was.
    entry.update(changes)
    job = _build_retry_processor(
        entry,
        retry_token=retry_token,
        previous_job_name=previous_job_name,
        metadata_job_name=(
            metadata_name
            if previous_stage == "odm_metadata"
            or recorded_version is None
            or metadata_retry_token is not None
            else None
        ),
        odm_stage=odm_stage,
    )
    next_state = "local_odm_submitted" if local_workspace else "odm_submitted"
    previous_execution = deepcopy(execution)
    submitted_job = _kubernetes.submit_job(
        client,
        job,
        execution,
        stage="direct_odm",
    )
    retry_name = submitted_job.name
    retry_namespace = submitted_job.namespace

    retry_at = retried_at or _utc_now_iso(timespec="seconds")
    execution["requeue_reason"] = reason
    execution["requeued_at"] = retry_at
    execution["state"] = next_state
    execution.pop("reason", None)
    if odm_stage is not None:
        execution["odm_stage"] = odm_stage
    exit_code = execution.pop("odm_stage_exit_code", None)
    if previous_stage == "odm_metadata":
        _kubernetes.record_job_identity(
            execution,
            {"metadata": {"name": metadata_name, "namespace": metadata_namespace}},
            stage="odm_metadata",
        )
        execution.update(
            odm_metadata_orientation_version=ORIENTATION_PREFLIGHT_VERSION,
            odm_metadata_retry_token=retry_token,
        )
    execution.setdefault("retry_history", []).append(
        {
            "at": retry_at,
            "job_name": retry_name,
            "job_namespace": retry_namespace,
            "previous_job_name": previous_job_name,
            "previous_job_namespace": previous_job_namespace,
            "previous_reason": previous_execution.get("reason"),
            "previous_state": previous_execution.get("state"),
            "reason": reason,
            "retry_token": retry_token,
            "reused_cephfs_workspace": not local_workspace,
            **({"odm_stage": odm_stage} if odm_stage is not None else {}),
            **({"previous_exit_code": exit_code} if exit_code is not None else {}),
            **({"memory_gib": memory_raise} if memory_raise is not None else {}),
            **({"recipe_changes": changes} if changes else {}),
        }
    )
    if previous_stage == "odm_metadata":
        execution["retry_history"][-1].update(
            previous_stage=previous_stage,
            previous_metadata_orientation_version=previous_execution[
                "odm_metadata_orientation_version"
            ],
            metadata_job_name=metadata_name,
            metadata_retry_token=retry_token,
        )
    _write_json_object_atomically(manifest_path, manifest)
    _write_json_object_atomically(
        retry_policy.operator_audit_path(report_root, "retry-audits", retry_at, retry_token),
        {
            "at": retry_at,
            "created_job": retry_name,
            "dataset_id": dataset_id,
            "manifest": str(manifest_path),
            "operation": "targeted_direct_odm_retry",
            "previous_job": previous_job_name,
            "reason": reason,
            "retry_token": retry_token,
            "status": "submitted",
            **({"previous_stage": previous_stage} if previous_stage == "odm_metadata" else {}),
            **({"recipe_changes": changes} if changes else {}),
        },
    )
    return {"dataset_id": dataset_id, "job_name": retry_name, "state": next_state}


def _raise_stage_memory(entry: dict[str, Any], stage: str) -> dict[str, Any]:
    """Raise the memory of a stage after an OOM kill, by half, up to the stage cap.

    The new value goes to ``odm_stage_memory_gib`` on the entry, so every later Job of that
    stage, and a later retry, starts from it.

    Args:
        entry: Mutable approval entry of a staged processor.
        stage: Stage whose Job ended with an OOM kill.

    Returns:
        The memory before and after in GiB, and whether the stage reached its cap.
    """

    before = int(direct_odm_stage_profile(entry, stage).memory.removesuffix("Gi"))
    cap = direct_odm_stage_memory_cap_gib(stage)
    after = min(cap, math.ceil(before * 1.5 / 4) * 4)
    if after > before:
        entry["odm_stage_memory_gib"] = dict(entry.get("odm_stage_memory_gib") or {}) | {
            stage: after
        }
    return {"from": before, "to": max(after, before), "at_cap": after >= cap}


__all__ = ["retry_failed_direct_odm_entry"]
