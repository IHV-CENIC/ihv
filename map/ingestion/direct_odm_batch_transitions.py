"""Advance planned direct-ODM entries through their execution-state registry.

The per-entry owner builds and persists a deterministic processing plan before delegating here.
This module owns Kubernetes stage observation/submission, bounded publication retries, and
final registration dispatch without taking ownership of the manifest or aggregate batch report.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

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
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)


class _TransitionContext(Protocol):
    """Expose the immutable batch values required by execution transitions."""

    report_directory: Path
    batch_id: str
    submit: bool
    store_kind: str
    store_root: str | Path
    titiler_url: str
    batch_api: Any


@dataclass(frozen=True)
class _Transition:
    """Bundle one planned entry and its immutable execution dependencies."""

    entry: dict[str, Any]
    execution: dict[str, Any]
    plan: Mapping[str, Any]
    product: Mapping[str, Any]
    context: _TransitionContext

    @property
    def dataset_id(self) -> str:
        """Return the stable dataset identifier used by Jobs and tick results."""

        return str(self.entry["dataset_id"])

    @property
    def state(self) -> str:
        """Return the normalized durable execution state."""

        return str(self.execution.get("state") or "queued")

    def result(self) -> dict[str, str]:
        """Return the scheduler tick result from the entry's current state."""

        return {
            "dataset_id": self.dataset_id,
            "state": str(self.execution["state"]),
        }


_StateHandler = Callable[[_Transition], dict[str, str]]


def advance_execution_state(
    entry: dict[str, Any],
    execution: dict[str, Any],
    plan: Mapping[str, Any],
    product: Mapping[str, Any],
    *,
    context: _TransitionContext,
) -> dict[str, str]:
    """Advance one planned entry through its registered durable state.

    Args:
        entry: Mutable approval-manifest candidate being advanced.
        execution: Mutable durable execution record owned by ``entry``.
        plan: Deterministic sorted-ODM plan persisted for this candidate.
        product: First orthomosaic product selected from ``plan``.
        context: Immutable batch configuration and Kubernetes transport.

    Returns:
        Candidate dataset ID and state after this scheduler tick.
    """

    transition = _Transition(
        entry=entry,
        execution=execution,
        plan=plan,
        product=product,
        context=context,
    )
    state = transition.state
    handler = _STATE_HANDLERS.get(state)
    if handler is None:
        execution["reason"] = f"unknown_execution_state:{state}"
        execution["state"] = "failed"
        return transition.result()
    return handler(transition)


def _resume_publication_retry(transition: _Transition) -> dict[str, str]:
    """Resume one previously queued workspace-upload or COG retry."""

    return _publication.resume_publication_retry(
        transition.entry,
        transition.execution,
        transition.product,
        batch_id=transition.context.batch_id,
        submit=transition.context.submit,
        batch_api=transition.context.batch_api,
        state=transition.state,
    )


def _advance_queued(transition: _Transition) -> dict[str, str]:
    """Register an existing public COG or submit the source-download Job."""

    if _public_asset_is_available(str(transition.product["public_asset_uri"])):
        return _register_entry(transition)
    if transition.context.submit:
        download_job = _build_download_job(
            transition.entry,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.create_job(transition.context.batch_api, download_job)
        transition.execution["direct_odm_download_job_name"] = str(
            download_job["metadata"]["name"]
        )
        transition.execution["direct_odm_download_job_namespace"] = str(
            download_job["metadata"]["namespace"]
        )
        transition.execution["state"] = "odm_download_submitted"
    return transition.result()


def _advance_download_submitted(transition: _Transition) -> dict[str, str]:
    """Observe source download and submit the high-resource ODM Job after success."""

    job_state = _kubernetes.job_state(
        transition.context.batch_api,
        str(
            transition.execution.get("direct_odm_download_job_name")
            or _download_job_name(transition.dataset_id)
        ),
        namespace=_kubernetes.job_namespace(
            transition.execution,
            "direct_odm_download_job_namespace",
        ),
    )
    if job_state in {"failed", "missing"}:
        transition.execution["state"] = "failed"
        transition.execution["reason"] = f"direct_odm_download_job_{job_state}"
    elif job_state == "succeeded" and transition.context.submit:
        direct_job = _build_direct_job(
            transition.entry,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.create_job(transition.context.batch_api, direct_job)
        transition.execution["direct_odm_job_name"] = str(direct_job["metadata"]["name"])
        transition.execution["direct_odm_job_namespace"] = str(
            direct_job["metadata"]["namespace"]
        )
        transition.execution["state"] = "odm_submitted"
    return transition.result()


def _advance_odm_submitted(transition: _Transition) -> dict[str, str]:
    """Observe ODM processing and submit its low-resource workspace upload."""

    job_state = _kubernetes.job_state(
        transition.context.batch_api,
        str(
            transition.execution.get("direct_odm_job_name")
            or _direct_job_name(transition.dataset_id)
        ),
        namespace=_kubernetes.job_namespace(
            transition.execution,
            "direct_odm_job_namespace",
        ),
    )
    if job_state == "failed":
        transition.execution["state"] = "failed"
        transition.execution["reason"] = "direct_odm_job_failed"
    elif job_state == "succeeded" and transition.context.submit:
        upload_job = _build_workspace_upload_job(
            transition.entry,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.create_job(transition.context.batch_api, upload_job)
        transition.execution["workspace_upload_job_name"] = str(upload_job["metadata"]["name"])
        transition.execution["workspace_upload_job_namespace"] = str(
            upload_job["metadata"]["namespace"]
        )
        transition.execution["state"] = "workspace_upload_submitted"
    return transition.result()


def _advance_workspace_upload_submitted(transition: _Transition) -> dict[str, str]:
    """Observe workspace upload, queue a bounded retry, or submit COG publication."""

    job_name = str(
        transition.execution.get("workspace_upload_job_name")
        or _workspace_upload_job_name(transition.dataset_id)
    )
    job_namespace = _kubernetes.job_namespace(
        transition.execution,
        "workspace_upload_job_namespace",
    )
    job_state = _kubernetes.job_state(
        transition.context.batch_api,
        job_name,
        namespace=job_namespace,
    )
    if job_state in {"failed", "missing"}:
        return _publication.queue_publication_retry(
            transition.entry,
            transition.execution,
            stage="workspace_upload",
            failure_reason=(
                "workspace_upload_job_failed"
                if job_state == "failed"
                else "workspace_upload_job_missing"
            ),
            job_name=job_name,
            job_namespace=job_namespace,
            batch_api=transition.context.batch_api,
        )
    if job_state == "succeeded" and transition.context.submit:
        cog_job = _build_cog_job(
            transition.entry,
            transition.product,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.create_job(transition.context.batch_api, cog_job)
        transition.execution["cog_job_name"] = str(cog_job["metadata"]["name"])
        transition.execution["cog_job_namespace"] = str(cog_job["metadata"]["namespace"])
        transition.execution["state"] = "cog_submitted"
    return transition.result()


def _advance_cog_submitted(transition: _Transition) -> dict[str, str]:
    """Observe COG publication, queue a bounded retry, or await public visibility."""

    job_name = str(
        transition.execution.get("cog_job_name") or _cog_job_name(transition.dataset_id)
    )
    job_namespace = _kubernetes.job_namespace(
        transition.execution,
        "cog_job_namespace",
    )
    job_state = _kubernetes.job_state(
        transition.context.batch_api,
        job_name,
        namespace=job_namespace,
    )
    if job_state in {"failed", "missing"}:
        return _publication.queue_publication_retry(
            transition.entry,
            transition.execution,
            stage="cog",
            failure_reason=(
                "fullres_cog_job_failed"
                if job_state == "failed"
                else "fullres_cog_job_missing"
            ),
            job_name=job_name,
            job_namespace=job_namespace,
            batch_api=transition.context.batch_api,
        )
    if job_state == "succeeded":
        transition.execution["state"] = "awaiting_public_cog"
    return transition.result()


def _register_entry(transition: _Transition) -> dict[str, str]:
    """Verify and register the transition's planned public COG."""

    return _publication.register_entry(
        transition.entry,
        transition.plan,
        transition.product,
        store_kind=transition.context.store_kind,
        store_root=transition.context.store_root,
        titiler_url=transition.context.titiler_url,
        report_directory=transition.context.report_directory,
    )


_STATE_HANDLERS: dict[str, _StateHandler] = {
    "awaiting_public_cog": _register_entry,
    "cog_retry_queued": _resume_publication_retry,
    "cog_submitted": _advance_cog_submitted,
    "odm_download_submitted": _advance_download_submitted,
    "odm_submitted": _advance_odm_submitted,
    "queued": _advance_queued,
    "workspace_upload_retry_queued": _resume_publication_retry,
    "workspace_upload_submitted": _advance_workspace_upload_submitted,
}


__all__ = ["advance_execution_state"]
