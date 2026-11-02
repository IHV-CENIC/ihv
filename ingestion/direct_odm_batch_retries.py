"""Submit operator-selected direct-ODM processor retries and retain failed-job evidence.

Legacy retries reuse the CephFS workspace. Local retries download sources again.
The shared Kubernetes owner submits and records replacement Job identity. This owner
persists the selected approval mutation and audit. The batch tick advances the replacement."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from common.json_helpers import (
    load_json_object as _load_json_object,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.time_helpers import utc_now_iso as _utc_now_iso
from ingestion import direct_odm_batch_kubernetes as _kubernetes
from ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_retry_job_name as _direct_retry_job_name,
)
from ingestion.direct_odm_batch_process_job import build_direct_odm_job as _build_direct_job
from ingestion.direct_odm_local_job import build_local_odm_job
from ingestion.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
    odm_retry_metadata_job_name,
)
from ingestion import direct_odm_retry_policy as retry_policy


def build_retry_processor(
    entry: dict[str, Any],
    *,
    retry_token: str,
    previous_job_name: str,
    metadata_job_name: str | None = None,
    excluded_node: str | None = None,
) -> dict[str, Any]:
    """Render the existing retry contract with an optional approved node exclusion."""
    name = _direct_retry_job_name(str(entry["dataset_id"]), retry_token)
    if entry.get("workspace_mode") == "node_local":
        job = build_local_odm_job(
            entry,
            batch_id=f"direct-retry-{retry_token}",
            job_name=name,
            require_metadata=True,
            metadata_job_name=metadata_job_name,
        )
    else:
        job = _build_direct_job(
            entry, batch_id=f"direct-retry-{retry_token}", require_metadata=True
        )
    labels = dict(job["metadata"]["labels"])
    labels.update(
        {
            "ihv.cenic/retry-of": retry_policy.slug_label(previous_job_name),
            "ihv.cenic/retry-token": retry_policy.slug_label(retry_token),
        }
    )
    job["metadata"].update(name=name, labels=labels)
    pod = job["spec"]["template"]
    pod["metadata"]["labels"] = labels
    if excluded_node is not None:
        if not excluded_node or excluded_node != excluded_node.strip():
            raise ValueError("Retry node exclusion is invalid")
        required = (
            pod["spec"]
            .setdefault("affinity", {})
            .setdefault("nodeAffinity", {})
            .setdefault("requiredDuringSchedulingIgnoredDuringExecution", {})
        )
        for term in required.setdefault("nodeSelectorTerms", [{}]):
            term.setdefault("matchExpressions", []).append(
                {
                    "key": "kubernetes.io/hostname",
                    "operator": "NotIn",
                    "values": [excluded_node],
                }
            )
    return job


def retry_failed_direct_odm_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    retry_token: str,
    reason: str,
    batch_api: Any | None = None,
    retried_at: str | None = None,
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

    Returns:
        Dataset ID, replacement Job name, and its processing state.

    Raises:
        ValueError: If the entry has no failed processor or versioned metadata stage,
            its required metadata preflight has not succeeded, or the token, reason,
            metadata identity, or replacement Job is invalid.
    """

    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    entry = retry_policy.manifest_entry(manifest, dataset_id)
    execution = entry.setdefault("execution", {})
    if str(execution.get("state") or "") != "failed":
        raise ValueError(f"direct ODM retry requires a failed entry: {dataset_id}")
    previous_stage = retry_policy.failed_retry_stage(execution, dataset_id)
    previous_job_name = str(execution[f"{previous_stage}_job_name"])
    previous_job_namespace = _kubernetes.job_namespace(
        execution, f"{previous_stage}_job_namespace"
    )
    retry_token = retry_token.strip()
    reason = reason.strip()
    if not retry_token or not reason:
        raise ValueError("direct ODM retry requires non-empty retry_token and reason")
    if retry_policy.retry_token_was_used(execution, retry_token):
        raise ValueError("direct ODM retry token was already used")

    metadata_name = odm_metadata_job_name(dataset_id)
    recorded_version = execution.get("odm_metadata_orientation_version")
    metadata_retry_token = execution.get("odm_metadata_retry_token")
    if previous_stage == "odm_metadata":
        metadata_name = odm_retry_metadata_job_name(dataset_id, retry_token)
    elif recorded_version == ORIENTATION_PREFLIGHT_VERSION:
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
    else:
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
        _kubernetes.job_state(client, metadata_name, namespace=metadata_namespace)
        != "succeeded"
    ):
        raise ValueError("direct ODM retry requires a successful orientation metadata Job")
    retry_name = _direct_retry_job_name(dataset_id, retry_token)
    retry_namespace = _DIRECT_ODM_JOB_NAMESPACE
    if _kubernetes.job_state(client, retry_name, namespace=retry_namespace) != "missing":
        raise ValueError(f"direct ODM retry Job already exists: {retry_name}")

    local_workspace = entry.get("workspace_mode") == "node_local"
    job = build_retry_processor(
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
    audit_timestamp = retry_at.replace(":", "").replace("+00:00", "Z")
    audit_filename = f"{audit_timestamp}-{retry_policy.slug_label(retry_token)}.json"
    audit_path = Path(report_root) / "direct-odm-batch" / "retry-audits" / audit_filename
    _write_json_object_atomically(
        audit_path,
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
        },
    )
    return {"dataset_id": dataset_id, "job_name": retry_name, "state": next_state}


__all__ = ["retry_failed_direct_odm_entry", "build_retry_processor"]
