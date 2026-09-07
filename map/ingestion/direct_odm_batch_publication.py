"""Advance direct-ODM workspace-upload and COG publication states.

The ordinary transition owner delegates here after high-resource ODM processing. This module
owns the later durable-state registry and observation policy while the Kubernetes owner
resolves durable Job identity and state. Bounded retry policy and verified catalog registration
belong to their direct owners; manifest and aggregate tick persistence remain with
``direct_odm_batch_runner``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from map.ingestion import direct_odm_batch_kubernetes as _kubernetes
from map.ingestion import direct_odm_batch_publication_retries as _retries
from map.ingestion import direct_odm_batch_registration as _registration
from map.ingestion.direct_odm_batch_transfer_jobs import (
    direct_odm_transfer_job_name as _transfer_job_name,
)
from map.ingestion.fullres_cog_jobs import build_fullres_cog_job as _build_cog_job
from map.ingestion.fullres_cog_jobs import fullres_cog_job_name as _cog_job_name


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

    @property
    def report_directory(self) -> Path:
        """Return the root for publication reports."""

    @property
    def batch_id(self) -> str:
        """Return the stable batch identifier used in Job labels."""

    @property
    def submit(self) -> bool:
        """Return whether this tick can create Kubernetes Jobs."""

    @property
    def store_kind(self) -> str:
        """Return the catalog backend selected for registration."""

    @property
    def store_root(self) -> str | Path:
        """Return the catalog root or connection location."""

    @property
    def titiler_url(self) -> str:
        """Return the TiTiler origin for public COG inspection."""

    @property
    def batch_api(self) -> Any:
        """Return the Kubernetes batch client."""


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

    @property
    def entry(self) -> dict[str, Any]:
        """Return the mutable approval-manifest candidate."""

    @property
    def execution(self) -> dict[str, Any]:
        """Return the mutable durable execution record."""

    @property
    def plan(self) -> Mapping[str, Any]:
        """Return the persisted processing plan."""

    @property
    def product(self) -> Mapping[str, Any]:
        """Return the planned orthomosaic product."""

    @property
    def context(self) -> _PublicationContext:
        """Return the immutable batch dependencies."""

    @property
    def dataset_id(self) -> str:
        """Return the stable dataset identifier."""

    @property
    def state(self) -> str:
        """Return the normalized durable execution state."""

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


def _advance_cog_submitted(transition: _PublicationTransition) -> dict[str, str]:
    """Observe COG publication, queue a bounded retry, or await public visibility."""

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
        transition.execution["state"] = "awaiting_public_cog"
    return transition.result()


def _resume_publication_retry(transition: _PublicationTransition) -> dict[str, str]:
    """Resume one previously queued workspace-upload or COG retry."""

    return _retries.resume_publication_retry(transition)


def _register_transition(transition: _PublicationTransition) -> dict[str, str]:
    """Verify and register the transition's planned public COG."""

    return _registration.register_publication(transition)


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
