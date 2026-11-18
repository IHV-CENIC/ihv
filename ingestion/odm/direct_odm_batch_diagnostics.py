"""Submit isolated node-local diagnostics while preserving approval bytes and failed Jobs."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from common.io.json_helpers import (
    load_json_object as _load_json_object,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import utc_now_iso as _utc_now_iso
from ingestion.odm import direct_odm_batch_kubernetes as _kubernetes
from ingestion.odm.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
)
from ingestion.odm.direct_odm_local_job import (
    DIRECT_ODM_DIAGNOSTIC_ROOT,
    build_local_odm_diagnostic_job,
)
from ingestion.odm.direct_odm_metadata_job import odm_retry_metadata_job_name
from ingestion.kubernetes.kubernetes_job_identity import bounded_kubernetes_job_name
from ingestion.odm import direct_odm_retry_policy as retry_policy


def diagnose_failed_local_odm_entry(
    *,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    dataset_id: str,
    retry_token: str,
    reason: str,
    batch_api: Any | None = None,
    submitted_at: str | None = None,
) -> dict[str, str]:
    """Submit a private diagnostic Job without changing the failed approval entry.

    Args:
        approval_manifest_path: Durable approval snapshot to read and hash.
        report_root: Root for planned and submitted diagnostic audits.
        dataset_id: Exact failed node-local processor candidate.
        retry_token: Unused processor-retry token matching its successful preflight.
        reason: Non-empty operator explanation for the isolated diagnostic.
        batch_api: Optional Kubernetes BatchV1 API-compatible client.
        submitted_at: Optional UTC timestamp for deterministic audit output.

    Returns:
        Dataset ID, submitted Job name, and isolated diagnostic output URI.

    Raises:
        ValueError: If the candidate, workspace, token, reason, source Job state,
            matching preflight, or replacement Job identity is invalid.

    Write the planned audit before submission and its final status afterward. Preserve
    approval bytes and the original failed Job. Submission errors retain the planned audit.
    """

    manifest_path = Path(approval_manifest_path)
    manifest_bytes = manifest_path.read_bytes()
    manifest = _load_json_object(manifest_path)
    entry = retry_policy.manifest_entry(manifest, dataset_id)
    execution = dict(entry.get("execution") or {})
    if execution.get("state") != "failed" or not execution.get("direct_odm_job_name"):
        raise ValueError("diagnostic requires a failed direct ODM processor entry")
    if entry.get("workspace_mode") != "node_local":
        raise ValueError("diagnostic requires a node-local processor entry")
    retry_token = retry_token.strip()
    reason = reason.strip()
    if not retry_token or not reason:
        raise ValueError("diagnostic requires a retry token and reason")
    if retry_policy.retry_token_was_used(execution, retry_token):
        raise ValueError("diagnostic token was already used by a processor retry")

    client = batch_api or _kubernetes.batch_api()
    previous_name = str(execution["direct_odm_job_name"])
    previous_namespace = _kubernetes.job_namespace(execution, "direct_odm_job_namespace")
    if _kubernetes.job_state(client, previous_name, namespace=previous_namespace) == "running":
        raise ValueError("diagnostic requires a terminal direct ODM Job")
    metadata_name = odm_retry_metadata_job_name(dataset_id, retry_token)
    if _kubernetes.job_state(client, metadata_name, namespace=_DIRECT_ODM_JOB_NAMESPACE) != (
        "succeeded"
    ):
        raise ValueError("diagnostic requires its matching successful metadata preflight")
    name = bounded_kubernetes_job_name("map-odm-diagnostic", f"{dataset_id}-{retry_token}")
    if _kubernetes.job_state(client, name, namespace=_DIRECT_ODM_JOB_NAMESPACE) != "missing":
        raise ValueError(f"diagnostic Job already exists: {name}")

    job = build_local_odm_diagnostic_job(entry, job_name=name, metadata_job_name=metadata_name)
    output_uri = f"s3://ihv-cenic/{DIRECT_ODM_DIAGNOSTIC_ROOT}/{name}/"
    at = submitted_at or _utc_now_iso(timespec="seconds")
    timestamp = at.replace(":", "").replace("+00:00", "Z")
    audit_path = (
        Path(report_root)
        / "direct-odm-batch"
        / "diagnostic-audits"
        / (
            f"{timestamp}-{retry_policy.slug_label(dataset_id)}-"
            f"{retry_policy.slug_label(retry_token)}.json"
        )
    )
    audit = {
        "at": at,
        "approval_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "dataset_id": dataset_id,
        "job_name": name,
        "job_namespace": _DIRECT_ODM_JOB_NAMESPACE,
        "manifest": str(manifest_path),
        "metadata_job_name": metadata_name,
        "operation": "isolated_local_odm_diagnostic",
        "output_uri": output_uri,
        "previous_job_name": previous_name,
        "processing_file_count": entry.get("processing_file_count"),
        "reason": reason,
        "retry_token": retry_token,
        "set_prefix": entry.get("set_prefix"),
        "source_image_selection": entry.get("source_image_selection"),
        "status": "planned",
    }
    _write_json_object_atomically(audit_path, audit)
    _kubernetes.submit_job(client, job, {}, stage="direct_odm")
    audit["status"] = "submitted"
    _write_json_object_atomically(audit_path, audit)
    return {"dataset_id": dataset_id, "job_name": name, "output_uri": output_uri}


__all__ = ["diagnose_failed_local_odm_entry"]
