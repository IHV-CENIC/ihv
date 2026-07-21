"""Advance a capacity-driven direct-ODM batch one durable scheduler tick at a time."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from map.ingestion.catalog_backends import catalog_store_from_settings as _catalog_store
from map.ingestion.direct_odm_batch_approval import (
    build_direct_odm_batch_approval_manifest as _build_approval,
)
from map.ingestion.direct_odm_batch_jobs import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
)
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_download_job as _build_download_job,
)
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_job as _build_direct_job,
)
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_workspace_upload_job as _build_workspace_upload_job,
)
from map.ingestion.direct_odm_batch_jobs import (
    build_fullres_cog_job as _build_cog_job,
)
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_download_job_name as _download_job_name,
)
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_retry_job_name as _direct_retry_job_name,
)
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_job_name as _direct_job_name,
)
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_workspace_upload_job_name as _workspace_upload_job_name,
)
from map.ingestion.direct_odm_batch_jobs import (
    fullres_cog_job_name as _cog_job_name,
)
from map.ingestion.sorted_odm_planning import (
    build_sorted_odm_pipeline_report as _build_plan,
)
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)
from map.ingestion.sorted_odm_publication import (
    public_cog_spatial_metadata as _public_cog_spatial_metadata,
)
from map.ingestion.sorted_odm_registration import (
    register_published_sorted_odm_products as _register_products,
)
from scripts.json_helpers import write_json

DEFAULT_TITILER_URL = "http://map-titiler.ihv-cenic.svc:8000"
_PUBLICATION_AUTO_RETRY_LIMIT = 2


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
    """Submit one explicit direct-ODM retry without re-copying its CephFS workspace.

    Direct processors are costly, so this is intentionally operator-selected rather than an
    automatic retry. The completed/failed source Job remains available for diagnostics while
    the manifest records a distinct replacement Job that the normal batch tick can advance.

    Raises:
        ValueError: If the selected manifest entry is absent, not terminally failed, or has no
            recorded direct-ODM Job.
    """

    manifest_path = Path(approval_manifest_path)
    manifest = _read_object(manifest_path)
    entry = _manifest_entry(manifest, dataset_id)
    execution = entry.setdefault("execution", {})
    if str(execution.get("state") or "") != "failed":
        raise ValueError(f"direct ODM retry requires a failed entry: {dataset_id}")
    previous_job_name = str(execution.get("direct_odm_job_name") or "")
    if not previous_job_name:
        raise ValueError(f"failed entry has no direct ODM Job: {dataset_id}")
    previous_job_namespace = _job_namespace(execution, "direct_odm_job_namespace")
    retry_token = retry_token.strip()
    reason = reason.strip()
    if not retry_token or not reason:
        raise ValueError("direct ODM retry requires non-empty retry_token and reason")

    client = batch_api or _batch_api()
    retry_name = _direct_retry_job_name(dataset_id, retry_token)
    retry_namespace = _DIRECT_ODM_JOB_NAMESPACE
    if _job_state(client, retry_name, namespace=retry_namespace) != "missing":
        raise ValueError(f"direct ODM retry Job already exists: {retry_name}")

    job = _build_direct_job(entry, batch_id=f"direct-retry-{retry_token}")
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
    _create_job(client, job)

    retry_at = retried_at or _utc_now()
    previous_execution = deepcopy(execution)
    execution["direct_odm_job_name"] = retry_name
    execution["direct_odm_job_namespace"] = retry_namespace
    execution["requeue_reason"] = reason
    execution["requeued_at"] = retry_at
    execution["state"] = "odm_submitted"
    execution.pop("reason", None)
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
            "reused_cephfs_workspace": True,
        }
    )
    _write_object(manifest_path, manifest)
    audit_path = Path(report_root) / "direct-odm-batch" / "retry-audits" / (
        f"{retry_at.replace(':', '').replace('+00:00', 'Z')}-{_slug_label(retry_token)}.json"
    )
    _write_object(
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
        },
    )
    return {"dataset_id": dataset_id, "job_name": retry_name, "state": "odm_submitted"}


def advance_direct_odm_batch(
    *,
    metadata_report_path: str | Path,
    approval_manifest_path: str | Path,
    report_root: str | Path,
    approved_by: str,
    create_approval: bool,
    submit: bool,
    store_kind: str,
    store_root: str | Path,
    titiler_url: str = DEFAULT_TITILER_URL,
    batch_api: Any | None = None,
) -> dict[str, Any]:
    """Create, advance, and persist all approved direct-ODM batch entries.

    A tick first copies each source set with a low-resource Job. Kubernetes
    schedules the size-tiered ODM processor only after that copy succeeds;
    completed processors then advance to COG publication and registration.
    """

    metadata_path = Path(metadata_report_path)
    manifest_path = Path(approval_manifest_path)
    report_directory = Path(report_root)
    metadata = _read_object(metadata_path)
    manifest = _load_or_create_manifest(
        manifest_path,
        metadata,
        metadata_report_path=metadata_path,
        approved_by=approved_by,
        create_approval=create_approval,
    )
    if manifest is None:
        return {"status": "not_initialized", "approval_manifest": str(manifest_path)}
    client = batch_api or _batch_api()
    batch_id = _batch_id(manifest)
    results: list[dict[str, str]] = []
    for entry in manifest.get("candidates", []):
        if not isinstance(entry, dict):
            continue
        results.append(
            _advance_entry(
                entry,
                metadata=metadata,
                report_directory=report_directory,
                batch_id=batch_id,
                submit=submit,
                store_kind=store_kind,
                store_root=store_root,
                titiler_url=titiler_url,
                batch_api=client,
            )
        )
    manifest["last_tick"] = {"entry_results": results}
    _write_object(manifest_path, manifest)
    summary = _summary(manifest)
    batch_report = {
        "approval_manifest": str(manifest_path),
        "entries": results,
        "summary": summary,
    }
    _write_object(report_directory / "direct-odm-batch-latest.json", batch_report)
    return batch_report


def _load_or_create_manifest(
    path: Path,
    metadata: Mapping[str, Any],
    *,
    metadata_report_path: Path,
    approved_by: str,
    create_approval: bool,
) -> dict[str, Any] | None:
    if path.exists():
        return _read_object(path)
    if not create_approval:
        return None
    manifest = _build_approval(
        metadata,
        report_uri=str(metadata_report_path),
        approved_by=approved_by,
    )
    _write_object(path, manifest)
    return manifest


def _advance_entry(
    entry: dict[str, Any],
    *,
    metadata: Mapping[str, Any],
    report_directory: Path,
    batch_id: str,
    submit: bool,
    store_kind: str,
    store_root: str | Path,
    titiler_url: str,
    batch_api: Any,
) -> dict[str, str]:
    execution = entry.setdefault("execution", {"state": "queued", "report_paths": {}})
    state = str(execution.get("state") or "queued")
    dataset_id = str(entry["dataset_id"])
    if state in {"completed", "failed"}:
        return {"dataset_id": dataset_id, "state": state}
    plan = _build_plan(metadata, selected_set_id=str(entry["relative_set_path"]))
    if not plan.get("orthomosaic_products"):
        execution["state"] = "failed"
        execution["reason"] = "batch_entry_not_plannable"
        return {"dataset_id": dataset_id, "state": "failed"}
    plan_path = report_directory / "direct-odm-batch" / f"{dataset_id}-plan.json"
    _write_object(plan_path, plan)
    execution.setdefault("report_paths", {})["plan"] = str(plan_path)
    product = dict(plan["orthomosaic_products"][0])
    if state in {"workspace_upload_retry_queued", "cog_retry_queued"}:
        return _resume_publication_retry(
            entry,
            execution,
            product,
            batch_id=batch_id,
            submit=submit,
            batch_api=batch_api,
            state=state,
        )
    if state == "queued":
        if _public_asset_is_available(str(product["public_asset_uri"])):
            return _register_entry(
                entry,
                plan,
                product,
                store_kind,
                store_root,
                titiler_url,
                report_directory,
            )
        if submit:
            download_job = _build_download_job(entry, batch_id=batch_id)
            _create_job(batch_api, download_job)
            execution["direct_odm_download_job_name"] = str(download_job["metadata"]["name"])
            execution["direct_odm_download_job_namespace"] = str(
                download_job["metadata"]["namespace"]
            )
            execution["state"] = "odm_download_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "odm_download_submitted":
        job_state = _job_state(
            batch_api,
            str(
                execution.get("direct_odm_download_job_name")
                or _download_job_name(dataset_id)
            ),
            namespace=_job_namespace(execution, "direct_odm_download_job_namespace"),
        )
        if job_state in {"failed", "missing"}:
            execution["state"] = "failed"
            execution["reason"] = f"direct_odm_download_job_{job_state}"
        elif job_state == "succeeded" and submit:
            direct_job = _build_direct_job(entry, batch_id=batch_id)
            _create_job(batch_api, direct_job)
            execution["direct_odm_job_name"] = str(direct_job["metadata"]["name"])
            execution["direct_odm_job_namespace"] = str(direct_job["metadata"]["namespace"])
            execution["state"] = "odm_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "odm_submitted":
        direct_job_namespace = _job_namespace(execution, "direct_odm_job_namespace")
        job_state = _job_state(
            batch_api,
            str(execution.get("direct_odm_job_name") or _direct_job_name(dataset_id)),
            namespace=direct_job_namespace,
        )
        if job_state == "failed":
            execution["state"] = "failed"
            execution["reason"] = "direct_odm_job_failed"
        elif job_state == "succeeded" and submit:
            workspace_upload_job = _build_workspace_upload_job(entry, batch_id=batch_id)
            _create_job(batch_api, workspace_upload_job)
            execution["workspace_upload_job_name"] = str(
                workspace_upload_job["metadata"]["name"]
            )
            execution["workspace_upload_job_namespace"] = str(
                workspace_upload_job["metadata"]["namespace"]
            )
            execution["state"] = "workspace_upload_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "workspace_upload_submitted":
        job_state = _job_state(
            batch_api,
            str(
                execution.get("workspace_upload_job_name")
                or _workspace_upload_job_name(dataset_id)
            ),
            namespace=_job_namespace(execution, "workspace_upload_job_namespace"),
        )
        if job_state in {"failed", "missing"}:
            return _queue_publication_retry(
                entry,
                execution,
                stage="workspace_upload",
                failure_reason=(
                    "workspace_upload_job_failed"
                    if job_state == "failed"
                    else "workspace_upload_job_missing"
                ),
                job_name=str(
                    execution.get("workspace_upload_job_name")
                    or _workspace_upload_job_name(dataset_id)
                ),
                job_namespace=_job_namespace(execution, "workspace_upload_job_namespace"),
                batch_api=batch_api,
            )
        elif job_state == "succeeded" and submit:
            cog_job = _build_cog_job(entry, product, batch_id=batch_id)
            _create_job(batch_api, cog_job)
            execution["cog_job_name"] = str(cog_job["metadata"]["name"])
            execution["cog_job_namespace"] = str(cog_job["metadata"]["namespace"])
            execution["state"] = "cog_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "cog_submitted":
        job_state = _job_state(
            batch_api,
            str(execution.get("cog_job_name") or _cog_job_name(dataset_id)),
            namespace=_job_namespace(execution, "cog_job_namespace"),
        )
        if job_state in {"failed", "missing"}:
            return _queue_publication_retry(
                entry,
                execution,
                stage="cog",
                failure_reason=(
                    "fullres_cog_job_failed"
                    if job_state == "failed"
                    else "fullres_cog_job_missing"
                ),
                job_name=str(execution.get("cog_job_name") or _cog_job_name(dataset_id)),
                job_namespace=_job_namespace(execution, "cog_job_namespace"),
                batch_api=batch_api,
            )
        elif job_state == "succeeded":
            execution["state"] = "awaiting_public_cog"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "awaiting_public_cog":
        return _register_entry(
            entry,
            plan,
            product,
            store_kind,
            store_root,
            titiler_url,
            report_directory,
        )
    execution["state"] = "failed"
    execution["reason"] = f"unknown_execution_state:{state}"
    return {"dataset_id": dataset_id, "state": "failed"}


def _queue_publication_retry(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    *,
    stage: str,
    failure_reason: str,
    job_name: str,
    job_namespace: str,
    batch_api: Any,
) -> dict[str, str]:
    """Delete one failed low-resource publication Job and queue its bounded replacement."""

    attempts = execution.setdefault("publication_retry_attempts", {})
    previous_attempts = int(attempts.get(stage) or 0)
    dataset_id = str(entry["dataset_id"])
    if previous_attempts >= _PUBLICATION_AUTO_RETRY_LIMIT:
        execution["state"] = "failed"
        execution["reason"] = f"{failure_reason}_auto_retry_exhausted"
        return {"dataset_id": dataset_id, "state": "failed"}
    attempts[stage] = previous_attempts + 1
    execution.setdefault("retry_history", []).append(
        {
            "attempt": previous_attempts + 1,
            "automatic": True,
            "job_name": job_name,
            "job_namespace": job_namespace,
            "reason": failure_reason,
            "stage": stage,
        }
    )
    execution["state"] = f"{stage}_retry_queued"
    execution["reason"] = failure_reason
    _delete_job(batch_api, name=job_name, namespace=job_namespace)
    return {"dataset_id": dataset_id, "state": str(execution["state"])}


def _resume_publication_retry(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    product: Mapping[str, Any],
    *,
    batch_id: str,
    submit: bool,
    batch_api: Any,
    state: str,
) -> dict[str, str]:
    """Submit a replacement only after the previous deterministic Job is gone."""

    dataset_id = str(entry["dataset_id"])
    if state == "workspace_upload_retry_queued":
        stage = "workspace_upload"
        job = _build_workspace_upload_job(entry, batch_id=batch_id)
        submitted_state = "workspace_upload_submitted"
    else:
        stage = "cog"
        job = _build_cog_job(entry, product, batch_id=batch_id)
        submitted_state = "cog_submitted"
    metadata = dict(job["metadata"])
    job_name = str(metadata["name"])
    job_namespace = str(metadata["namespace"])
    job_state = _job_state(batch_api, job_name, namespace=job_namespace)
    if job_state == "failed":
        _delete_job(batch_api, name=job_name, namespace=job_namespace)
        return {"dataset_id": dataset_id, "state": state}
    if job_state == "missing":
        if not submit:
            return {"dataset_id": dataset_id, "state": state}
        _create_job(batch_api, job)
    elif job_state not in {"missing", "running", "succeeded"}:
        return {"dataset_id": dataset_id, "state": state}
    execution[f"{stage}_job_name"] = job_name
    execution[f"{stage}_job_namespace"] = job_namespace
    execution.pop("reason", None)
    execution["state"] = submitted_state
    return {"dataset_id": dataset_id, "state": submitted_state}


def _register_entry(
    entry: dict[str, Any],
    plan: Mapping[str, Any],
    product: Mapping[str, Any],
    store_kind: str,
    store_root: str | Path,
    titiler_url: str,
    report_directory: Path,
) -> dict[str, str]:
    execution = entry["execution"]
    dataset_id = str(entry["dataset_id"])
    public_uri = str(product["public_asset_uri"])
    if not _public_asset_is_available(public_uri):
        return {"dataset_id": dataset_id, "state": "awaiting_public_cog"}
    verification = _verify_published_cog(public_uri, titiler_url)
    verification_path = (
        report_directory / "direct-odm-batch" / f"{dataset_id}-cog-verification.json"
    )
    _write_object(verification_path, verification)
    execution["report_paths"]["cog_verification"] = str(verification_path)
    if verification["status"] != "verified":
        execution["state"] = "awaiting_public_cog"
        execution["reason"] = str(verification["reason"])
        return {"dataset_id": dataset_id, "state": "awaiting_public_cog"}
    store = _catalog_store(store_kind=store_kind, store_root=store_root)
    registration = _register_products(
        plan,
        store,
        report_uri=execution["report_paths"]["plan"],
        public_asset_probe=lambda _uri: True,
        public_spatial_metadata_resolver=lambda _uri: verification["spatial_metadata"],
    )
    registration_path = (
        report_directory / "direct-odm-batch" / f"{dataset_id}-registration.json"
    )
    _write_object(registration_path, registration)
    execution["report_paths"]["registration"] = str(registration_path)
    if registration["summary"]["registered_orthomosaic_count"] != 1:
        execution["state"] = "failed"
        execution["reason"] = "derived_stac_registration_failed"
        return {"dataset_id": dataset_id, "state": "failed"}
    execution.pop("reason", None)
    execution["state"] = "completed"
    return {"dataset_id": dataset_id, "state": "completed"}


def _verify_published_cog(public_uri: str, titiler_url: str) -> dict[str, Any]:
    """Return persisted public range, GDAL, and TiTiler COG verification evidence."""

    range_read = _range_read(public_uri)
    if not range_read["ok"]:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "public_cog_range_read_failed",
            "status": "pending",
        }
    titiler_info = _titiler_cog_info(public_uri, titiler_url)
    if titiler_info is None:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "titiler_cog_info_failed",
            "status": "pending",
        }
    spatial_metadata = _public_cog_spatial_metadata(public_uri)
    if spatial_metadata is None:
        return {
            "public_asset_uri": public_uri,
            "range_read": range_read,
            "reason": "public_cog_spatial_inspection_failed",
            "status": "pending",
            "titiler_info": titiler_info,
        }
    return {
        "public_asset_uri": public_uri,
        "range_read": range_read,
        "spatial_metadata": dict(spatial_metadata),
        "status": "verified",
        "titiler_info": titiler_info,
    }


def _range_read(public_uri: str) -> dict[str, Any]:
    """Read the first COG bytes through HTTP range semantics without a full download."""

    request = Request(public_uri, headers={"Range": "bytes=0-16383"}, method="GET")
    try:
        with urlopen(request, timeout=60) as response:
            body = response.read(16384)
            content_range = response.headers.get("Content-Range", "")
            is_range_response = response.status == 206 and bool(content_range)
            return {
                "bytes_read": len(body),
                "content_range": content_range,
                "http_status": response.status,
                "ok": is_range_response and bool(body),
            }
    except OSError as exc:
        return {"error": type(exc).__name__, "ok": False}


def _titiler_cog_info(public_uri: str, titiler_url: str) -> dict[str, Any] | None:
    """Return TiTiler COG metadata when its endpoint can inspect the published asset."""

    query = urlencode({"url": public_uri})
    request = Request(f"{titiler_url.rstrip('/')}/cog/info?{query}", method="GET")
    try:
        with urlopen(request, timeout=60) as response:
            if not 200 <= response.status < 300:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            return dict(payload) if isinstance(payload, Mapping) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _create_job(batch_api: Any, body: Mapping[str, Any]) -> None:
    metadata = dict(body.get("metadata") or {})
    namespace = str(metadata.get("namespace") or _DIRECT_ODM_JOB_NAMESPACE)
    try:
        batch_api.create_namespaced_job(namespace=namespace, body=dict(body))
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) != 409:
            raise


def _delete_job(batch_api: Any, *, name: str, namespace: str) -> None:
    """Request deletion of one deterministic Job so the next tick can recreate it."""

    try:
        batch_api.delete_namespaced_job(
            name=name,
            namespace=namespace,
            propagation_policy="Background",
        )
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) != 404:
            raise


def _job_namespace(execution: Mapping[str, Any], field: str) -> str:
    """Return a recorded namespace or the canonical direct-ODM namespace."""

    return str(execution.get(field) or _DIRECT_ODM_JOB_NAMESPACE)


def _manifest_entry(manifest: Mapping[str, Any], dataset_id: str) -> dict[str, Any]:
    """Return exactly one mutable manifest candidate selected by its durable dataset ID."""

    entries = [
        entry
        for entry in manifest.get("candidates", [])
        if isinstance(entry, dict) and entry.get("dataset_id") == dataset_id
    ]
    if len(entries) != 1:
        raise ValueError(f"direct ODM retry needs exactly one matching entry: {dataset_id}")
    return entries[0]


def _slug_label(value: str) -> str:
    """Return a non-empty Kubernetes label value for retry audit metadata."""

    normalized = "".join(char if char.isalnum() else "-" for char in value.lower()).strip("-")
    return normalized[:63] or "retry"


def _utc_now() -> str:
    """Return a UTC timestamp suitable for a durable retry audit."""

    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _job_state(batch_api: Any, name: str, *, namespace: str) -> str:
    try:
        job = batch_api.read_namespaced_job(name=name, namespace=namespace)
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) == 404:
            return "missing"
        raise
    status: Any
    if isinstance(job, Mapping):
        status = job.get("status", {})
    else:
        status = getattr(job, "status", None)
    if isinstance(status, Mapping):
        succeeded = status.get("succeeded")
        failed = status.get("failed")
    else:
        succeeded = getattr(status, "succeeded", None)
        failed = getattr(status, "failed", None)
    if failed:
        return "failed"
    if succeeded:
        return "succeeded"
    return "running"


def _batch_api() -> Any:
    from kubernetes import client, config  # type: ignore[import-not-found]

    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.BatchV1Api()


def _batch_id(manifest: Mapping[str, Any]) -> str:
    source = str(manifest.get("generated_at") or "direct-odm-batch")
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]


def _summary(manifest: Mapping[str, Any]) -> dict[str, Any]:
    states: dict[str, int] = {}
    for entry in manifest.get("candidates", []):
        state = str(dict(entry.get("execution") or {}).get("state") or "queued")
        states[state] = states.get(state, 0) + 1
    return {
        "candidate_states": dict(sorted(states.items())),
        **dict(manifest.get("summary") or {}),
    }


def _read_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object at {path}")
    return payload


def _write_object(path: Path, payload: Mapping[str, Any]) -> None:
    """Atomically replace ``path`` without sharing a temporary file with another tick."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temporary_file:
        temporary = Path(temporary_file.name)
    try:
        write_json(temporary, payload, create_parents=True, sort_keys=True)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


__all__ = ["DEFAULT_TITILER_URL", "advance_direct_odm_batch"]
