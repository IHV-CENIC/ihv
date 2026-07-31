"""Advance direct-ODM workspace publication, COG delivery, and registration.

The ordinary transition owner delegates here after high-resource ODM processing. This module
owns every later durable state: workspace-upload and COG observation, bounded retry policy,
shared public COG evidence gating, and catalog registration. Manifest and aggregate tick
persistence remain with ``direct_odm_batch_runner``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from map.ingestion import direct_odm_batch_kubernetes as _kubernetes
from map.ingestion.catalog_backends import catalog_store_from_settings as _catalog_store
from map.ingestion.direct_odm_batch_jobs import (
    build_direct_odm_workspace_upload_job as _build_workspace_upload_job,
)
from map.ingestion.direct_odm_batch_jobs import (
    direct_odm_workspace_upload_job_name as _workspace_upload_job_name,
)
from map.ingestion.fullres_cog_jobs import build_fullres_cog_job as _build_cog_job
from map.ingestion.fullres_cog_jobs import fullres_cog_job_name as _cog_job_name
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)
from map.ingestion.sorted_odm_publication import (
    verify_public_cog as _verify_public_cog,
)
from map.ingestion.sorted_odm_registration import (
    register_published_sorted_odm_products as _register_products,
)
from scripts.json_helpers import write_json_object_atomically as _write_json_object_atomically


PUBLICATION_AUTO_RETRY_LIMIT = 2


class _PublicationContext(Protocol):
    """Expose immutable batch values required by publication states.

    Attributes:
        report_directory: Root for verification and registration artifacts.
        batch_id: Stable identifier embedded in rendered Kubernetes Job labels.
        submit: Whether the current tick may create Kubernetes Jobs.
        store_kind: Catalog backend selected for final registration.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used for public COG inspection.
        batch_api: Kubernetes BatchV1 API-compatible client.
    """

    report_directory: Path
    batch_id: str
    submit: bool
    store_kind: str
    store_root: str | Path
    titiler_url: str
    batch_api: Any


class _PublicationTransition(Protocol):
    """Describe the transition view supplied by the ordinary state owner.

    Attributes:
        entry: Mutable approval-manifest candidate being advanced.
        execution: Mutable durable execution record owned by ``entry``.
        plan: Deterministic sorted-ODM plan persisted for the candidate.
        product: First planned orthomosaic product selected for publication.
        context: Immutable batch configuration and Kubernetes transport.
        dataset_id: Stable dataset identifier used by Jobs and tick results.
        state: Normalized durable execution state.
    """

    entry: dict[str, Any]
    execution: dict[str, Any]
    plan: Mapping[str, Any]
    product: Mapping[str, Any]
    context: _PublicationContext
    dataset_id: str
    state: str

    def result(self) -> dict[str, str]:
        """Return the scheduler tick result from the current durable state."""


_PublicationStateHandler = Callable[[_PublicationTransition], dict[str, str]]


def advance_publication_state(
    transition: _PublicationTransition,
) -> dict[str, str]:
    """Advance one workspace-upload, COG, retry, or registration state.

    Args:
        transition: Planned entry and immutable batch context for the current tick.

    Returns:
        Candidate dataset ID and state after this publication tick.

    Raises:
        ValueError: If the transition is not in a publication-owned state.
    """

    handler = _PUBLICATION_STATE_HANDLERS.get(transition.state)
    if handler is None:
        raise ValueError(f"unsupported direct-ODM publication state: {transition.state}")
    return handler(transition)


def _advance_workspace_upload_submitted(
    transition: _PublicationTransition,
) -> dict[str, str]:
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
        return _queue_publication_retry(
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


def _advance_cog_submitted(transition: _PublicationTransition) -> dict[str, str]:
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
        return _queue_publication_retry(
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


def _resume_publication_retry(transition: _PublicationTransition) -> dict[str, str]:
    """Resume one previously queued workspace-upload or COG retry."""

    return _resume_publication_retry_job(
        transition.entry,
        transition.execution,
        transition.product,
        batch_id=transition.context.batch_id,
        submit=transition.context.submit,
        batch_api=transition.context.batch_api,
        state=transition.state,
    )


def _register_transition(transition: _PublicationTransition) -> dict[str, str]:
    """Verify and register the transition's planned public COG."""

    return _register_entry(
        transition.entry,
        transition.plan,
        transition.product,
        store_kind=transition.context.store_kind,
        store_root=transition.context.store_root,
        titiler_url=transition.context.titiler_url,
        report_directory=transition.context.report_directory,
    )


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
    """Delete one failed publication Job and queue its bounded replacement.

    Args:
        entry: Approval-manifest candidate with a durable dataset ID.
        execution: Mutable execution section for that candidate.
        stage: Publication stage, either ``workspace_upload`` or ``cog``.
        failure_reason: Stable reason recorded in manifest retry history.
        job_name: Failed or missing deterministic Job name.
        job_namespace: Namespace of that Job.
        batch_api: Kubernetes BatchV1 API-compatible client.

    Returns:
        Dataset ID and the queued or terminal execution state.
    """

    attempts = execution.setdefault("publication_retry_attempts", {})
    previous_attempts = int(attempts.get(stage) or 0)
    dataset_id = str(entry["dataset_id"])
    if previous_attempts >= PUBLICATION_AUTO_RETRY_LIMIT:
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
    _kubernetes.delete_job(batch_api, name=job_name, namespace=job_namespace)
    return {"dataset_id": dataset_id, "state": str(execution["state"])}


def _resume_publication_retry_job(
    entry: Mapping[str, Any],
    execution: dict[str, Any],
    product: Mapping[str, Any],
    *,
    batch_id: str,
    submit: bool,
    batch_api: Any,
    state: str,
) -> dict[str, str]:
    """Submit a replacement publication Job after its previous Job is gone.

    Args:
        entry: Approval-manifest candidate to resume.
        execution: Mutable execution section for that candidate.
        product: Planned orthomosaic product used by the COG renderer.
        batch_id: Durable batch identifier embedded in rendered Job labels.
        submit: Whether this tick may create a missing replacement Job.
        batch_api: Kubernetes BatchV1 API-compatible client.
        state: Queued retry state, either ``workspace_upload_retry_queued`` or
            ``cog_retry_queued``.

    Returns:
        Dataset ID and the retained or newly submitted execution state.

    Raises:
        ValueError: If ``state`` is not a supported publication retry state.
    """

    dataset_id = str(entry["dataset_id"])
    if state == "workspace_upload_retry_queued":
        stage = "workspace_upload"
        job = _build_workspace_upload_job(entry, batch_id=batch_id)
        submitted_state = "workspace_upload_submitted"
    elif state == "cog_retry_queued":
        stage = "cog"
        job = _build_cog_job(entry, product, batch_id=batch_id)
        submitted_state = "cog_submitted"
    else:
        raise ValueError(f"unsupported direct-ODM publication retry state: {state}")
    metadata = dict(job["metadata"])
    job_name = str(metadata["name"])
    job_namespace = str(metadata["namespace"])
    current_job_state = _kubernetes.job_state(
        batch_api,
        job_name,
        namespace=job_namespace,
    )
    if current_job_state == "failed":
        _kubernetes.delete_job(batch_api, name=job_name, namespace=job_namespace)
        return {"dataset_id": dataset_id, "state": state}
    if current_job_state == "missing":
        if not submit:
            return {"dataset_id": dataset_id, "state": state}
        _kubernetes.create_job(batch_api, job)
    elif current_job_state not in {"running", "succeeded"}:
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
    *,
    store_kind: str,
    store_root: str | Path,
    titiler_url: str,
    report_directory: Path,
) -> dict[str, str]:
    """Verify one public COG and register its planned product when evidence is complete.

    Args:
        entry: Mutable approval-manifest candidate.
        plan: Planned direct-ODM outputs for the candidate.
        product: Planned orthomosaic product to verify and register.
        store_kind: Catalog backend selection.
        store_root: Catalog backend root or connection location.
        titiler_url: TiTiler origin used for COG inspection.
        report_directory: Durable report root for verification and registration evidence.

    Returns:
        Dataset ID and resulting publication state.
    """

    execution = entry["execution"]
    dataset_id = str(entry["dataset_id"])
    public_uri = str(product["public_asset_uri"])
    if not _public_asset_is_available(public_uri):
        return {"dataset_id": dataset_id, "state": "awaiting_public_cog"}
    verification = _verify_public_cog(public_uri, titiler_url)
    verification_path = (
        report_directory / "direct-odm-batch" / f"{dataset_id}-cog-verification.json"
    )
    _write_json_object_atomically(verification_path, verification)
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
    _write_json_object_atomically(registration_path, registration)
    execution["report_paths"]["registration"] = str(registration_path)
    if registration["summary"]["registered_orthomosaic_count"] != 1:
        execution["state"] = "failed"
        execution["reason"] = "derived_stac_registration_failed"
        return {"dataset_id": dataset_id, "state": "failed"}
    execution.pop("reason", None)
    execution["state"] = "completed"
    return {"dataset_id": dataset_id, "state": "completed"}


_PUBLICATION_STATE_HANDLERS: dict[str, _PublicationStateHandler] = {
    "awaiting_public_cog": _register_transition,
    "cog_retry_queued": _resume_publication_retry,
    "cog_submitted": _advance_cog_submitted,
    "workspace_upload_retry_queued": _resume_publication_retry,
    "workspace_upload_submitted": _advance_workspace_upload_submitted,
}
PUBLICATION_STATES = frozenset(_PUBLICATION_STATE_HANDLERS)


__all__ = [
    "PUBLICATION_STATES",
    "advance_publication_state",
]
