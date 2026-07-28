"""Advance one direct-ODM approval entry through its durable state machine.

The batch runner owns manifest lifecycle and aggregate reports. This module owns
the per-entry download, processing, workspace-upload, COG, and registration
transitions while delegating Kubernetes transport and publication evidence to
their direct owners.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from map.ingestion import direct_odm_batch_documents as _documents
from map.ingestion import direct_odm_batch_kubernetes as _kubernetes
from map.ingestion import direct_odm_batch_publication as _publication
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_download_job as _build_download_job,
)
from map.ingestion.direct_odm_batch_jobs import build_direct_odm_job as _build_direct_job
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_workspace_upload_job as _build_workspace_upload_job,
)
from map.ingestion.direct_odm_batch_jobs import build_fullres_cog_job as _build_cog_job
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_download_job_name as _download_job_name,
)
from map.ingestion.direct_odm_batch_jobs import direct_odm_job_name as _direct_job_name
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_workspace_upload_job_name as _workspace_upload_job_name,
)
from map.ingestion.direct_odm_batch_jobs import fullres_cog_job_name as _cog_job_name
from map.ingestion.sorted_odm_planning import (
    build_sorted_odm_pipeline_report as _build_plan,
)
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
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
    if state in {"completed", "failed"}:
        return {"dataset_id": dataset_id, "state": state}
    plan = _build_plan(context.metadata, selected_set_id=str(entry["relative_set_path"]))
    if not plan.get("orthomosaic_products"):
        execution["state"] = "failed"
        execution["reason"] = "batch_entry_not_plannable"
        return {"dataset_id": dataset_id, "state": "failed"}
    plan_path = context.report_directory / "direct-odm-batch" / f"{dataset_id}-plan.json"
    _documents.write_object(plan_path, plan)
    execution.setdefault("report_paths", {})["plan"] = str(plan_path)
    product = dict(plan["orthomosaic_products"][0])
    if state in {"workspace_upload_retry_queued", "cog_retry_queued"}:
        return _publication.resume_publication_retry(
            entry,
            execution,
            product,
            batch_id=context.batch_id,
            submit=context.submit,
            batch_api=context.batch_api,
            state=state,
        )
    if state == "queued":
        if _public_asset_is_available(str(product["public_asset_uri"])):
            return _publication.register_entry(
                entry,
                plan,
                product,
                store_kind=context.store_kind,
                store_root=context.store_root,
                titiler_url=context.titiler_url,
                report_directory=context.report_directory,
                write_object=_documents.write_object,
            )
        if context.submit:
            download_job = _build_download_job(entry, batch_id=context.batch_id)
            _kubernetes.create_job(context.batch_api, download_job)
            execution["direct_odm_download_job_name"] = str(download_job["metadata"]["name"])
            execution["direct_odm_download_job_namespace"] = str(
                download_job["metadata"]["namespace"]
            )
            execution["state"] = "odm_download_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "odm_download_submitted":
        job_state = _kubernetes.job_state(
            context.batch_api,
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
        elif job_state == "succeeded" and context.submit:
            direct_job = _build_direct_job(entry, batch_id=context.batch_id)
            _kubernetes.create_job(context.batch_api, direct_job)
            execution["direct_odm_job_name"] = str(direct_job["metadata"]["name"])
            execution["direct_odm_job_namespace"] = str(direct_job["metadata"]["namespace"])
            execution["state"] = "odm_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "odm_submitted":
        direct_job_namespace = _kubernetes.job_namespace(execution, "direct_odm_job_namespace")
        job_state = _kubernetes.job_state(
            context.batch_api,
            str(execution.get("direct_odm_job_name") or _direct_job_name(dataset_id)),
            namespace=direct_job_namespace,
        )
        if job_state == "failed":
            execution["state"] = "failed"
            execution["reason"] = "direct_odm_job_failed"
        elif job_state == "succeeded" and context.submit:
            workspace_upload_job = _build_workspace_upload_job(
                entry,
                batch_id=context.batch_id,
            )
            _kubernetes.create_job(context.batch_api, workspace_upload_job)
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
            context.batch_api,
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
                batch_api=context.batch_api,
            )
        elif job_state == "succeeded" and context.submit:
            cog_job = _build_cog_job(entry, product, batch_id=context.batch_id)
            _kubernetes.create_job(context.batch_api, cog_job)
            execution["cog_job_name"] = str(cog_job["metadata"]["name"])
            execution["cog_job_namespace"] = str(cog_job["metadata"]["namespace"])
            execution["state"] = "cog_submitted"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "cog_submitted":
        job_state = _kubernetes.job_state(
            context.batch_api,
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
                batch_api=context.batch_api,
            )
        elif job_state == "succeeded":
            execution["state"] = "awaiting_public_cog"
        return {"dataset_id": dataset_id, "state": str(execution["state"])}
    if state == "awaiting_public_cog":
        return _publication.register_entry(
            entry,
            plan,
            product,
            store_kind=context.store_kind,
            store_root=context.store_root,
            titiler_url=context.titiler_url,
            report_directory=context.report_directory,
            write_object=_documents.write_object,
        )
    execution["state"] = "failed"
    execution["reason"] = f"unknown_execution_state:{state}"
    return {"dataset_id": dataset_id, "state": "failed"}


__all__ = ["DirectOdmBatchEntryContext", "advance_direct_odm_batch_entry"]
