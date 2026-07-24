"""Coordinate durable direct-ODM approval manifests one scheduler tick at a time.

This module owns batch-level persistence and the download-to-ODM state machine. Kubernetes Job
transport and COG publication/verification live in direct modules, so this coordinator does not
rebuild their contracts.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from map.ingestion import direct_odm_batch_documents as _documents
from map.ingestion import direct_odm_batch_kubernetes as _kubernetes
from map.ingestion import direct_odm_batch_publication as _publication
from map.ingestion.direct_odm_batch_approval import (
    build_direct_odm_batch_approval_manifest as _build_approval,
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

DEFAULT_TITILER_URL = "http://map-titiler.ihv-cenic.svc:8000"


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

    Args:
        metadata_report_path: Sorted-media metadata report used to create or advance approval.
        approval_manifest_path: Durable direct-ODM approval manifest.
        report_root: Root directory for plans, evidence, and batch summaries.
        approved_by: Operator identity stored when creating approval.
        create_approval: Whether a missing approval manifest may be created.
        submit: Whether this tick may create Kubernetes Jobs.
        store_kind: Catalog backend selection for completed product registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used by COG publication verification.
        batch_api: Optional Kubernetes BatchV1 API-compatible client.

    Returns:
        Approval path, entry state results, and aggregate batch summary.
    """

    metadata_path = Path(metadata_report_path)
    manifest_path = Path(approval_manifest_path)
    report_directory = Path(report_root)
    metadata = _documents.read_object(metadata_path)
    manifest = _load_or_create_manifest(
        manifest_path,
        metadata,
        metadata_report_path=metadata_path,
        approved_by=approved_by,
        create_approval=create_approval,
    )
    if manifest is None:
        return {"status": "not_initialized", "approval_manifest": str(manifest_path)}
    client = batch_api or _kubernetes.batch_api()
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
    _documents.write_object(manifest_path, manifest)
    summary = _summary(manifest)
    batch_report = {
        "approval_manifest": str(manifest_path),
        "entries": results,
        "summary": summary,
    }
    _documents.write_object(report_directory / "direct-odm-batch-latest.json", batch_report)
    return batch_report


def _load_or_create_manifest(
    path: Path,
    metadata: Mapping[str, Any],
    *,
    metadata_report_path: Path,
    approved_by: str,
    create_approval: bool,
) -> dict[str, Any] | None:
    """Load a durable approval manifest or create it from current metadata.

    Args:
        path: Approval manifest location.
        metadata: Sorted-media metadata report used by the approval builder.
        metadata_report_path: Source report path recorded in a new approval manifest.
        approved_by: Operator identity recorded in a new approval manifest.
        create_approval: Whether a missing manifest may be created.

    Returns:
        Existing or newly created manifest, or ``None`` when creation is disabled.
    """

    if path.exists():
        return _documents.read_object(path)
    if not create_approval:
        return None
    manifest = _build_approval(
        metadata,
        report_uri=str(metadata_report_path),
        approved_by=approved_by,
    )
    _documents.write_object(path, manifest)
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
    """Advance one candidate through download, ODM, and publication states.

    Args:
        entry: Mutable approval-manifest candidate to advance.
        metadata: Sorted-media metadata report used to rebuild the candidate plan.
        report_directory: Root for durable plan and publication evidence.
        batch_id: Stable identifier passed to rendered Job manifests.
        submit: Whether this tick may create Kubernetes Jobs.
        store_kind: Catalog backend selection for completed product registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used by COG verification.
        batch_api: Kubernetes BatchV1 API-compatible client.

    Returns:
        Candidate dataset ID and state after this scheduler tick.
    """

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
    _documents.write_object(plan_path, plan)
    execution.setdefault("report_paths", {})["plan"] = str(plan_path)
    product = dict(plan["orthomosaic_products"][0])
    if state in {"workspace_upload_retry_queued", "cog_retry_queued"}:
        return _publication.resume_publication_retry(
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
            return _publication.register_entry(
                entry,
                plan,
                product,
                store_kind=store_kind,
                store_root=store_root,
                titiler_url=titiler_url,
                report_directory=report_directory,
                write_object=_documents.write_object,
            )
        if submit:
            download_job = _build_download_job(entry, batch_id=batch_id)
            _kubernetes.create_job(batch_api, download_job)
            execution["direct_odm_download_job_name"] = str(download_job["metadata"]["name"])
            execution["direct_odm_download_job_namespace"] = str(
                download_job["metadata"]["namespace"]
            )
            execution["state"] = "odm_download_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "odm_download_submitted":
        job_state = _kubernetes.job_state(
            batch_api,
            str(
                execution.get("direct_odm_download_job_name") or _download_job_name(dataset_id)
            ),
            namespace=_kubernetes.job_namespace(
                execution, "direct_odm_download_job_namespace"
            ),
        )
        if job_state in {"failed", "missing"}:
            execution["state"] = "failed"
            execution["reason"] = f"direct_odm_download_job_{job_state}"
        elif job_state == "succeeded" and submit:
            direct_job = _build_direct_job(entry, batch_id=batch_id)
            _kubernetes.create_job(batch_api, direct_job)
            execution["direct_odm_job_name"] = str(direct_job["metadata"]["name"])
            execution["direct_odm_job_namespace"] = str(direct_job["metadata"]["namespace"])
            execution["state"] = "odm_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "odm_submitted":
        direct_job_namespace = _kubernetes.job_namespace(execution, "direct_odm_job_namespace")
        job_state = _kubernetes.job_state(
            batch_api,
            str(execution.get("direct_odm_job_name") or _direct_job_name(dataset_id)),
            namespace=direct_job_namespace,
        )
        if job_state == "failed":
            execution["state"] = "failed"
            execution["reason"] = "direct_odm_job_failed"
        elif job_state == "succeeded" and submit:
            workspace_upload_job = _build_workspace_upload_job(entry, batch_id=batch_id)
            _kubernetes.create_job(batch_api, workspace_upload_job)
            execution["workspace_upload_job_name"] = str(
                workspace_upload_job["metadata"]["name"]
            )
            execution["workspace_upload_job_namespace"] = str(
                workspace_upload_job["metadata"]["namespace"]
            )
            execution["state"] = "workspace_upload_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "workspace_upload_submitted":
        job_state = _kubernetes.job_state(
            batch_api,
            str(
                execution.get("workspace_upload_job_name")
                or _workspace_upload_job_name(dataset_id)
            ),
            namespace=_kubernetes.job_namespace(execution, "workspace_upload_job_namespace"),
        )
        if job_state in {"failed", "missing"}:
            return _publication.queue_publication_retry(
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
                job_namespace=_kubernetes.job_namespace(
                    execution, "workspace_upload_job_namespace"
                ),
                batch_api=batch_api,
            )
        elif job_state == "succeeded" and submit:
            cog_job = _build_cog_job(entry, product, batch_id=batch_id)
            _kubernetes.create_job(batch_api, cog_job)
            execution["cog_job_name"] = str(cog_job["metadata"]["name"])
            execution["cog_job_namespace"] = str(cog_job["metadata"]["namespace"])
            execution["state"] = "cog_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "cog_submitted":
        job_state = _kubernetes.job_state(
            batch_api,
            str(execution.get("cog_job_name") or _cog_job_name(dataset_id)),
            namespace=_kubernetes.job_namespace(execution, "cog_job_namespace"),
        )
        if job_state in {"failed", "missing"}:
            return _publication.queue_publication_retry(
                entry,
                execution,
                stage="cog",
                failure_reason=(
                    "fullres_cog_job_failed"
                    if job_state == "failed"
                    else "fullres_cog_job_missing"
                ),
                job_name=str(execution.get("cog_job_name") or _cog_job_name(dataset_id)),
                job_namespace=_kubernetes.job_namespace(execution, "cog_job_namespace"),
                batch_api=batch_api,
            )
        elif job_state == "succeeded":
            execution["state"] = "awaiting_public_cog"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "awaiting_public_cog":
        return _publication.register_entry(
            entry,
            plan,
            product,
            store_kind=store_kind,
            store_root=store_root,
            titiler_url=titiler_url,
            report_directory=report_directory,
            write_object=_documents.write_object,
        )
    execution["state"] = "failed"
    execution["reason"] = f"unknown_execution_state:{state}"
    return {"dataset_id": dataset_id, "state": "failed"}


def _batch_id(manifest: Mapping[str, Any]) -> str:
    """Return a stable short identifier derived from the manifest generation time.

    Args:
        manifest: Durable direct-ODM approval manifest.

    Returns:
        Twelve-character SHA-1-derived batch identifier for Job labels.
    """

    source = str(manifest.get("generated_at") or "direct-odm-batch")
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:12]


def _summary(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Merge the manifest summary with current candidate states.

    Args:
        manifest: Durable direct-ODM approval manifest.

    Returns:
        Existing summary fields plus stable counts grouped by execution state.
    """

    states: dict[str, int] = {}
    for entry in manifest.get("candidates", []):
        state = str(dict(entry.get("execution") or {}).get("state") or "queued")
        states[state] = states.get(state, 0) + 1
    return {
        "candidate_states": dict(sorted(states.items())),
        **dict(manifest.get("summary") or {}),
    }


__all__ = ["DEFAULT_TITILER_URL", "advance_direct_odm_batch"]
