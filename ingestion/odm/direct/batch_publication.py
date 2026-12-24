"""Advance direct-ODM workspace-upload and COG publication states.

The ordinary transition owner delegates here after high-resource ODM processing. This module
owns the later durable-state registry and observation policy while the Kubernetes owner
resolves durable Job identity and state. Bounded retry policy and verified catalog registration
belong to their direct owners; manifest and aggregate tick persistence remain with
``ingestion.odm.runner``. Registry entries bind retry and registration operations directly
to their existing owners. A completed entry on a claim workspace gets its cleanup planned here,
which :mod:`ingestion.odm.direct.workspace_cleanup` then runs.
"""

from __future__ import annotations

from collections.abc import Callable
import os

from ingestion.odm.direct.batch_context import DirectOdmTransition
from ingestion.odm.direct import batch_kubernetes as _kubernetes
from ingestion.odm.direct import batch_publication_retries as _retries
from ingestion.odm.direct import batch_registration as _registration
from ingestion.odm.direct.geometry_review import gate_odm_geometry as _gate_odm_geometry
from ingestion.odm.direct.batch_transfer_jobs import (
    direct_odm_transfer_job_name as _transfer_job_name,
)
from ingestion.odm.direct.fullres_cog_jobs import build_fullres_cog_job as _build_cog_job
from ingestion.odm.direct.fullres_cog_jobs import fullres_cog_job_name as _cog_job_name
from ingestion.odm.direct.orthophoto_quality_job import (
    ORTHOPHOTO_REVIEW_IMAGE_ENV,
    build_orthophoto_quality_job as _build_quality_job,
    submission_failure_reason as _failure_reason,
)
from ingestion.odm.direct.workspace_cleanup import plan_workspace_cleanup


_PublicationStateHandler = Callable[[DirectOdmTransition], dict[str, str]]


def advance_publication_state(
    transition: DirectOdmTransition,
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
    transition: DirectOdmTransition,
) -> dict[str, str]:
    """Observe workspace upload, queue a bounded retry, or submit COG publication."""

    observation = _kubernetes.observe_job(
        transition.context.batch_api,
        transition.execution,
        stage="workspace_upload",
        default_name=_transfer_job_name(transition.dataset_id, stage="workspace-upload"),
    )
    if observation.state in {"failed", "missing"}:
        return _retries.queue_publication_retry(
            transition,
            stage="workspace_upload",
            failure_reason=(
                "workspace_upload_job_failed"
                if observation.state == "failed"
                else "workspace_upload_job_missing"
            ),
            job_name=observation.identity.name,
            job_namespace=observation.identity.namespace,
        )
    if observation.state == "succeeded" and transition.context.submit:
        if not _gate_odm_geometry(
            transition.entry,
            transition.execution,
            transition.context.report_directory,
        ):
            return transition.result()
        cog_job = _build_cog_job(
            transition.entry,
            transition.product,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.submit_job(
            transition.context.batch_api,
            cog_job,
            transition.execution,
            stage="cog",
        )
        transition.execution["state"] = "cog_submitted"
    return transition.result()


def _advance_cog_submitted(transition: DirectOdmTransition) -> dict[str, str]:
    """Observe COG publication, queue a bounded retry, or review the COG and await it."""

    observation = _kubernetes.observe_job(
        transition.context.batch_api,
        transition.execution,
        stage="cog",
        default_name=_cog_job_name(transition.dataset_id),
    )
    if observation.state in {"failed", "missing"}:
        return _retries.queue_publication_retry(
            transition,
            stage="cog",
            failure_reason=(
                "fullres_cog_job_failed"
                if observation.state == "failed"
                else "fullres_cog_job_missing"
            ),
            job_name=observation.identity.name,
            job_namespace=observation.identity.namespace,
        )
    if observation.state == "succeeded":
        _submit_quality_review(transition)
        transition.execution["state"] = "awaiting_public_cog"
    return transition.result()


def _submit_quality_review(transition: DirectOdmTransition) -> None:
    """Submit the review Job of a new COG, and record on the entry whether it went.

    The review only reports, so publication never waits for it. NRP can refuse Job creates
    for hours. So a review that could not be submitted gets ``quality_review``
    ``not_submitted`` and a reason, and the publication goes on at once. The review backfill
    finds the map later, because it has no review result.
    """

    if not transition.context.submit:
        return
    execution = transition.execution
    image = os.environ.get(ORTHOPHOTO_REVIEW_IMAGE_ENV, "").strip()
    try:
        if not image:
            raise LookupError(f"{ORTHOPHOTO_REVIEW_IMAGE_ENV} is not set")
        product = transition.product
        job = _build_quality_job(
            dataset_id=str(product.get("dataset_id") or transition.dataset_id),
            orthophoto=str(product["storage_uri"]),
            image=image,
            batch_id=transition.context.batch_id,
            capture_date=str(product.get("capture_start") or "")[:10] or None,
            modality=str(product.get("modality") or "") or None,
        )
        _kubernetes.submit_job(
            transition.context.batch_api, job, execution, stage="quality_review"
        )
    except Exception as error:  # A report must never hold publication.
        execution["quality_review"] = "not_submitted"
        execution["quality_review_reason"] = _failure_reason(error)
        return
    execution["quality_review"] = "submitted"
    execution.pop("quality_review_reason", None)


def _register_publication(transition: DirectOdmTransition) -> dict[str, str]:
    """Register the product, and plan the cleanup of a claim workspace once it is complete."""

    result = _registration.register_publication(transition)
    if transition.execution.get("state") == "completed":
        plan_workspace_cleanup(transition.entry, transition.execution)
    return result


_PUBLICATION_STATE_HANDLERS: dict[str, _PublicationStateHandler] = {
    "awaiting_public_cog": _register_publication,
    "cog_retry_queued": _retries.resume_publication_retry,
    "cog_submitted": _advance_cog_submitted,
    "workspace_upload_retry_queued": _retries.resume_publication_retry,
    "workspace_upload_submitted": _advance_workspace_upload_submitted,
}
PUBLICATION_STATES = frozenset(_PUBLICATION_STATE_HANDLERS)


__all__ = [
    "PUBLICATION_STATES",
    "advance_publication_state",
]
