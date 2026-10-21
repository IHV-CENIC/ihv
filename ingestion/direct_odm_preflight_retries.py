"""Submit operator-selected orientation preflights without changing failed approval entries."""

from __future__ import annotations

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
)
from ingestion.direct_odm_local_job import build_local_odm_metadata_job
from ingestion.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    build_odm_metadata_job,
    odm_retry_metadata_job_name,
)
from ingestion import direct_odm_retry_policy as retry_policy


def preflight_failed_direct_odm_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    retry_token: str,
    reason: str,
    excluded_node: str | None = None,
    batch_api: Any | None = None,
    submitted_at: str | None = None,
) -> dict[str, str]:
    """Submit a low-resource orientation preflight for one failed ODM entry.

    This action reads but does not rewrite the active approval manifest. A later explicit
    processor retry still requires the new metadata Job to succeed. Node-local entries
    download their source images into a temporary disk workspace first.

    Args:
        approval_manifest_path: Durable approval manifest to read.
        report_root: Root directory for the preflight audit artifact.
        dataset_id: Durable ID of the failed candidate.
        retry_token: Operator token shared with the later processor retry.
        reason: Operator explanation for rechecking the source set.
        excluded_node: Kubernetes hostname to avoid after a node failure.
        batch_api: Optional Kubernetes BatchV1 API-compatible client.
        submitted_at: Optional UTC timestamp for deterministic audit output.

    Returns:
        Dataset ID, metadata Job name, and unchanged failed state.

    Raises:
        ValueError: If the entry has no failed processor or versioned metadata stage,
            or the token, reason, excluded node, or source Job state is invalid.
    """

    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    entry = retry_policy.manifest_entry(manifest, dataset_id)
    execution = dict(entry.get("execution") or {})
    if str(execution.get("state") or "") != "failed":
        raise ValueError(f"orientation preflight requires a failed entry: {dataset_id}")
    previous_stage = retry_policy.failed_retry_stage(execution, dataset_id)
    retry_token = retry_token.strip()
    reason = reason.strip()
    excluded_node = excluded_node.strip() if excluded_node is not None else None
    if not retry_token or not reason:
        raise ValueError("orientation preflight requires a retry token and reason")
    if excluded_node == "":
        raise ValueError("excluded node must be a non-empty hostname")
    if retry_policy.retry_token_was_used(execution, retry_token):
        raise ValueError("orientation preflight retry token was already used")

    client = batch_api or _kubernetes.batch_api()
    previous_name = str(execution[f"{previous_stage}_job_name"])
    previous_namespace = _kubernetes.job_namespace(
        execution, f"{previous_stage}_job_namespace"
    )
    previous_state = _kubernetes.job_state(client, previous_name, namespace=previous_namespace)
    if previous_stage == "odm_metadata" and previous_state not in {"failed", "missing"}:
        raise ValueError("orientation preflight requires a failed or missing metadata Job")
    if previous_stage == "direct_odm" and previous_state == "running":
        raise ValueError("orientation preflight requires a terminal direct ODM Job")
    metadata_name = odm_retry_metadata_job_name(dataset_id, retry_token)
    builder = (
        build_local_odm_metadata_job
        if entry.get("workspace_mode") == "node_local"
        else build_odm_metadata_job
    )
    job = builder(entry, batch_id="orientation-retry-preflight", job_name=metadata_name)
    if excluded_node is not None:
        pod = job["spec"]["template"]["spec"]
        affinity = pod.setdefault("affinity", {}).setdefault("nodeAffinity", {})
        required = affinity.setdefault("requiredDuringSchedulingIgnoredDuringExecution", {})
        terms = required.setdefault("nodeSelectorTerms", [{}])
        for term in terms:
            term.setdefault("matchExpressions", []).append(
                {
                    "key": "kubernetes.io/hostname",
                    "operator": "NotIn",
                    "values": [excluded_node],
                }
            )
    preflight_at = submitted_at or _utc_now_iso(timespec="seconds")
    audit_timestamp = preflight_at.replace(":", "").replace("+00:00", "Z")
    audit_path = (
        Path(report_root)
        / "direct-odm-batch"
        / "orientation-preflight-audits"
        / (
            f"{audit_timestamp}-{retry_policy.slug_label(dataset_id)}-"
            f"{retry_policy.slug_label(retry_token)}.json"
        )
    )
    audit = {
        "at": preflight_at,
        "dataset_id": dataset_id,
        "job_name": metadata_name,
        "job_namespace": _DIRECT_ODM_JOB_NAMESPACE,
        "manifest": str(manifest_path),
        "operation": "failed_direct_odm_orientation_preflight",
        "reason": reason,
        "excluded_node": excluded_node,
        "retry_token": retry_token,
        "state": "failed",
        "status": "planned",
        "workspace_mode": str(entry.get("workspace_mode") or "cephfs"),
    }
    if previous_stage == "odm_metadata":
        audit.update(
            previous_stage=previous_stage,
            previous_job_name=previous_name,
            previous_job_namespace=previous_namespace,
            metadata_orientation_version=ORIENTATION_PREFLIGHT_VERSION,
        )
    _write_json_object_atomically(audit_path, audit)
    existing_state = _kubernetes.job_state(
        client, metadata_name, namespace=_DIRECT_ODM_JOB_NAMESPACE
    )
    if existing_state == "missing":
        _kubernetes.submit_job(client, job, {}, stage="odm_metadata")
        audit["status"] = "submitted"
    else:
        audit["status"] = f"existing_{existing_state}"
    _write_json_object_atomically(audit_path, audit)
    return {"dataset_id": dataset_id, "job_name": metadata_name, "state": "failed"}


__all__ = ["preflight_failed_direct_odm_entry"]
