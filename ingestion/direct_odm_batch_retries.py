"""Orchestrate operator-selected direct-ODM retries while retaining failed-job evidence.

This owner validates retry policy and writes the audit report while the shared Kubernetes owner
submits and records the replacement Job identity. Legacy retries reuse the CephFS workspace.
Local retries download sources again.
The batch tick advances either replacement normally.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal

from ingestion import direct_odm_batch_kubernetes as _kubernetes
from ingestion.direct_odm_batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
    direct_odm_retry_job_name as _direct_retry_job_name,
)
from ingestion.direct_odm_batch_process_job import (
    build_direct_odm_job as _build_direct_job,
)
from ingestion.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    build_odm_metadata_job,
    odm_metadata_job_name,
    odm_retry_metadata_job_name,
)
from ingestion.direct_odm_local_job import (
    DIRECT_ODM_DIAGNOSTIC_ROOT,
    build_local_odm_diagnostic_job,
    build_local_odm_job,
    build_local_odm_metadata_job,
)
from ingestion.kubernetes_job_identity import bounded_kubernetes_job_name
from common.json_helpers import load_json_object as _load_json_object
from common.json_helpers import write_json_object_atomically as _write_json_object_atomically
from common.time_helpers import utc_now_iso as _utc_now_iso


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
        ValueError: If the entry has no failed processor or versioned metadata stage.
    """

    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    entry = _manifest_entry(manifest, dataset_id)
    execution = dict(entry.get("execution") or {})
    if str(execution.get("state") or "") != "failed":
        raise ValueError(f"orientation preflight requires a failed entry: {dataset_id}")
    previous_stage = _failed_retry_stage(execution, dataset_id)
    retry_token = retry_token.strip()
    reason = reason.strip()
    excluded_node = excluded_node.strip() if excluded_node is not None else None
    if not retry_token or not reason:
        raise ValueError("orientation preflight requires a retry token and reason")
    if excluded_node == "":
        raise ValueError("excluded node must be a non-empty hostname")
    if _retry_token_was_used(execution, retry_token):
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
        / f"{audit_timestamp}-{_slug_label(dataset_id)}-{_slug_label(retry_token)}.json"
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
            or its required metadata preflight has not succeeded.
    """

    manifest_path = Path(approval_manifest_path)
    manifest = _load_json_object(manifest_path)
    entry = _manifest_entry(manifest, dataset_id)
    execution = entry.setdefault("execution", {})
    if str(execution.get("state") or "") != "failed":
        raise ValueError(f"direct ODM retry requires a failed entry: {dataset_id}")
    previous_stage = _failed_retry_stage(execution, dataset_id)
    previous_job_name = str(execution[f"{previous_stage}_job_name"])
    previous_job_namespace = _kubernetes.job_namespace(
        execution, f"{previous_stage}_job_namespace"
    )
    retry_token = retry_token.strip()
    reason = reason.strip()
    if not retry_token or not reason:
        raise ValueError("direct ODM retry requires non-empty retry_token and reason")
    if _retry_token_was_used(execution, retry_token):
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

    job = _build_direct_job(
        entry,
        batch_id=f"direct-retry-{retry_token}",
        require_metadata=True,
    )
    local_workspace = entry.get("workspace_mode") == "node_local"
    if local_workspace:
        job = build_local_odm_job(
            entry,
            batch_id=f"direct-retry-{retry_token}",
            job_name=retry_name,
            require_metadata=True,
            metadata_job_name=(
                metadata_name
                if previous_stage == "odm_metadata"
                or recorded_version is None
                or metadata_retry_token is not None
                else None
            ),
        )
    next_state = "local_odm_submitted" if local_workspace else "odm_submitted"
    labels = dict(job["metadata"]["labels"])
    labels.update(
        {
            "ihv.cenic/retry-of": _slug_label(previous_job_name),
            "ihv.cenic/retry-token": _slug_label(retry_token),
        }
    )
    job["metadata"]["name"] = retry_name
    job["metadata"]["labels"] = labels
    job["spec"]["template"]["metadata"]["labels"] = labels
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
    audit_filename = f"{audit_timestamp}-{_slug_label(retry_token)}.json"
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
    """Submit a private diagnostic Job without changing the failed approval entry."""

    manifest_path = Path(approval_manifest_path)
    manifest_bytes = manifest_path.read_bytes()
    manifest = _load_json_object(manifest_path)
    entry = _manifest_entry(manifest, dataset_id)
    execution = dict(entry.get("execution") or {})
    if execution.get("state") != "failed" or not execution.get("direct_odm_job_name"):
        raise ValueError("diagnostic requires a failed direct ODM processor entry")
    if entry.get("workspace_mode") != "node_local":
        raise ValueError("diagnostic requires a node-local processor entry")
    retry_token = retry_token.strip()
    reason = reason.strip()
    if not retry_token or not reason:
        raise ValueError("diagnostic requires a retry token and reason")
    if _retry_token_was_used(execution, retry_token):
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
        / f"{timestamp}-{_slug_label(dataset_id)}-{_slug_label(retry_token)}.json"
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


def _failed_retry_stage(
    execution: Mapping[str, Any], dataset_id: str
) -> Literal["direct_odm", "odm_metadata"]:
    """Select the recorded failed stage without inventing a processor identity."""

    if execution.get("direct_odm_job_name"):
        return "direct_odm"
    if execution.get("reason") not in {
        "odm_metadata_job_failed",
        "odm_metadata_job_missing",
    }:
        raise ValueError(f"failed entry has no direct ODM Job: {dataset_id}")
    if execution.get(
        "odm_metadata_orientation_version"
    ) != ORIENTATION_PREFLIGHT_VERSION or execution.get(
        "odm_metadata_job_name"
    ) != odm_metadata_job_name(dataset_id):
        raise ValueError("metadata-stage retry requires its versioned metadata Job")
    return "odm_metadata"


def _manifest_entry(manifest: Mapping[str, Any], dataset_id: str) -> dict[str, Any]:
    """Return exactly one mutable manifest candidate selected by durable dataset ID.

    Args:
        manifest: Direct-ODM approval manifest with candidate entries.
        dataset_id: Durable candidate identifier selected for retry.

    Returns:
        Exactly one mutable matching candidate.

    Raises:
        ValueError: If the manifest does not contain exactly one matching candidate.
    """

    entries = [
        entry
        for entry in manifest.get("candidates", [])
        if isinstance(entry, dict) and entry.get("dataset_id") == dataset_id
    ]
    if len(entries) != 1:
        raise ValueError(f"direct ODM retry needs exactly one matching entry: {dataset_id}")
    return entries[0]


def _slug_label(value: str) -> str:
    """Return a non-empty Kubernetes label value for retry audit metadata.

    Args:
        value: Source Job name or operator retry token.

    Returns:
        Lowercase alphanumeric-and-hyphen label capped at 63 characters.
    """

    normalized = "".join(char if char.isalnum() else "-" for char in value.lower()).strip("-")
    return normalized[:63] or "retry"


def _retry_token_was_used(execution: Mapping[str, Any], retry_token: str) -> bool:
    """Reject a processor retry token after it appears in durable retry history."""

    return any(
        isinstance(item, Mapping) and item.get("retry_token") == retry_token
        for item in execution.get("retry_history") or []
    )


__all__ = [
    "diagnose_failed_local_odm_entry",
    "preflight_failed_direct_odm_entry",
    "retry_failed_direct_odm_entry",
]
