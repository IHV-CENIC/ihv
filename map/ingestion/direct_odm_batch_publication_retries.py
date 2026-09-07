"""Queue and resume bounded automatic direct-ODM publication retries.

The publication state registry delegates failed workspace-upload and COG Jobs here. This owner
retains the retry-attempt limit, durable retry history, Job deletion, and replacement decision;
the shared Kubernetes owner submits or adopts the replacement and records its identity. State
observation and final catalog registration remain outside this module.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from map.ingestion import direct_odm_batch_kubernetes as _kubernetes
from map.ingestion.direct_odm_batch_transfer_jobs import (
    build_direct_odm_transfer_job as _build_transfer_job,
)
from map.ingestion.fullres_cog_jobs import build_fullres_cog_job as _build_cog_job

_AUTO_RETRY_LIMIT = 2


class _PublicationRetryContext(Protocol):
    """Expose immutable batch values required to submit a replacement Job.

    Attributes:
        batch_id: Stable identifier embedded in replacement Job labels.
        submit: Whether the current tick may create Kubernetes Jobs.
        batch_api: Kubernetes BatchV1 API-compatible client.
    """

    @property
    def batch_id(self) -> str:
        """Return the stable batch identifier used in Job labels."""

    @property
    def submit(self) -> bool:
        """Return whether this tick can create Kubernetes Jobs."""

    @property
    def batch_api(self) -> Any:
        """Return the Kubernetes batch client."""


class _PublicationRetryTransition(Protocol):
    """Describe the mutable publication transition required by retry policy.

    Attributes:
        entry: Mutable approval-manifest candidate being retried.
        execution: Mutable durable execution record owned by ``entry``.
        product: Planned orthomosaic product used by the COG renderer.
        context: Immutable batch configuration and Kubernetes transport.
        dataset_id: Stable dataset identifier used by Jobs and tick results.
        state: Normalized durable execution state.
    """

    @property
    def entry(self) -> dict[str, Any]:
        """Return the mutable approval-manifest candidate."""

    @property
    def execution(self) -> dict[str, Any]:
        """Return the mutable durable execution record."""

    @property
    def product(self) -> Mapping[str, Any]:
        """Return the planned orthomosaic product."""

    @property
    def context(self) -> _PublicationRetryContext:
        """Return the immutable batch dependencies."""

    @property
    def dataset_id(self) -> str:
        """Return the stable dataset identifier."""

    @property
    def state(self) -> str:
        """Return the normalized durable execution state."""

    def result(self) -> dict[str, str]:
        """Return the scheduler tick result from the current durable state."""


def queue_publication_retry(
    transition: _PublicationRetryTransition,
    *,
    stage: str,
    failure_reason: str,
    job_name: str,
    job_namespace: str,
) -> dict[str, str]:
    """Delete one failed publication Job and queue its bounded replacement.

    Args:
        transition: Mutable publication state and immutable batch dependencies.
        stage: Publication stage, either ``workspace_upload`` or ``cog``.
        failure_reason: Stable reason recorded in manifest retry history.
        job_name: Failed or missing deterministic Job name.
        job_namespace: Namespace of that Job.

    Returns:
        Dataset ID and the queued or terminal execution state.
    """

    attempts = transition.execution.setdefault("publication_retry_attempts", {})
    previous_attempts = int(attempts.get(stage) or 0)
    if previous_attempts >= _AUTO_RETRY_LIMIT:
        transition.execution["state"] = "failed"
        transition.execution["reason"] = f"{failure_reason}_auto_retry_exhausted"
        return transition.result()
    attempts[stage] = previous_attempts + 1
    transition.execution.setdefault("retry_history", []).append(
        {
            "attempt": previous_attempts + 1,
            "automatic": True,
            "job_name": job_name,
            "job_namespace": job_namespace,
            "reason": failure_reason,
            "stage": stage,
        }
    )
    transition.execution["state"] = f"{stage}_retry_queued"
    transition.execution["reason"] = failure_reason
    _kubernetes.delete_job(
        transition.context.batch_api,
        name=job_name,
        namespace=job_namespace,
    )
    return transition.result()


def resume_publication_retry(
    transition: _PublicationRetryTransition,
) -> dict[str, str]:
    """Submit a replacement publication Job after its previous Job is gone.

    Args:
        transition: Queued workspace-upload or COG retry with batch dependencies.

    Returns:
        Dataset ID and the retained or newly submitted execution state.

    Raises:
        ValueError: If the durable state is not a supported publication retry state.
    """

    stage: _kubernetes.DirectOdmJobStage
    if transition.state == "workspace_upload_retry_queued":
        stage = "workspace_upload"
        job = _build_transfer_job(
            transition.entry,
            stage="workspace-upload",
            batch_id=transition.context.batch_id,
        )
        submitted_state = "workspace_upload_submitted"
    elif transition.state == "cog_retry_queued":
        stage = "cog"
        job = _build_cog_job(
            transition.entry,
            transition.product,
            batch_id=transition.context.batch_id,
        )
        submitted_state = "cog_submitted"
    else:
        raise ValueError(f"unsupported direct-ODM publication retry state: {transition.state}")
    metadata = dict(job["metadata"])
    job_name = str(metadata["name"])
    job_namespace = str(metadata["namespace"])
    current_job_state = _kubernetes.job_state(
        transition.context.batch_api,
        job_name,
        namespace=job_namespace,
    )
    if current_job_state == "failed":
        _kubernetes.delete_job(
            transition.context.batch_api,
            name=job_name,
            namespace=job_namespace,
        )
        return transition.result()
    if current_job_state == "missing":
        if not transition.context.submit:
            return transition.result()
        _kubernetes.submit_job(
            transition.context.batch_api,
            job,
            transition.execution,
            stage=stage,
        )
    elif current_job_state not in {"running", "succeeded"}:
        return transition.result()
    else:
        _kubernetes.record_job_identity(
            transition.execution,
            job,
            stage=stage,
        )
    transition.execution.pop("reason", None)
    transition.execution["state"] = submitted_state
    return transition.result()


__all__ = ["queue_publication_retry", "resume_publication_retry"]
