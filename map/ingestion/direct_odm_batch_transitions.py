"""Advance direct-ODM entries through source-download and processor states.

The per-entry owner builds and persists a deterministic processing plan before delegating here.
This module owns ordinary Kubernetes execution and routes later durable states directly to the
publication owner without taking ownership of its retries, COG evidence, or registration.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from map.ingestion import direct_odm_batch_kubernetes as _kubernetes
from map.ingestion import direct_odm_batch_publication as _publication
from map.ingestion.direct_odm_batch_job_support import (
    direct_odm_job_name as _direct_job_name,
)
from map.ingestion.direct_odm_batch_process_job import (
    build_direct_odm_job as _build_direct_job,
)
from map.ingestion.direct_odm_batch_transfer_jobs import (
    build_direct_odm_transfer_job as _build_transfer_job,
)
from map.ingestion.direct_odm_batch_transfer_jobs import (
    direct_odm_transfer_job_name as _transfer_job_name,
)
from map.ingestion.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)


class _TransitionContext(Protocol):
    """Expose immutable batch values used while advancing an approved entry.

    Attributes:
        report_directory: Root for plan, verification, and registration artifacts.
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


@dataclass(frozen=True)
class _Transition:
    """Bundle one planned entry and its immutable execution dependencies.

    Attributes:
        entry: Mutable approval-manifest candidate being advanced.
        execution: Mutable durable execution record owned by ``entry``.
        plan: Deterministic sorted-ODM plan persisted for the candidate.
        product: First planned orthomosaic product selected for publication.
        context: Immutable batch configuration and Kubernetes transport.
    """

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
    """Advance one planned entry through its directly owned durable state.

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
    if state in _publication.PUBLICATION_STATES:
        return _publication.advance_publication_state(transition)
    handler = _STATE_HANDLERS.get(state)
    if handler is None:
        execution["reason"] = f"unknown_execution_state:{state}"
        execution["state"] = "failed"
        return transition.result()
    return handler(transition)


def _advance_queued(transition: _Transition) -> dict[str, str]:
    """Register an existing public COG or submit the source-download Job."""

    if _public_asset_is_available(str(transition.product["public_asset_uri"])):
        transition.execution["state"] = "awaiting_public_cog"
        return _publication.advance_publication_state(transition)
    if transition.context.submit:
        download_job = _build_transfer_job(
            transition.entry,
            stage="source-download",
            batch_id=transition.context.batch_id,
        )
        _kubernetes.submit_job(
            transition.context.batch_api,
            download_job,
            transition.execution,
            stage="direct_odm_download",
        )
        transition.execution["state"] = "odm_download_submitted"
    return transition.result()


def _advance_download_submitted(transition: _Transition) -> dict[str, str]:
    """Observe source download and submit the high-resource ODM Job after success."""

    observation = _kubernetes.observe_job(
        transition.context.batch_api,
        transition.execution,
        stage="direct_odm_download",
        default_name=_transfer_job_name(transition.dataset_id, stage="source-download"),
    )
    if observation.state in {"failed", "missing"}:
        transition.execution["state"] = "failed"
        transition.execution["reason"] = f"direct_odm_download_job_{observation.state}"
    elif observation.state == "succeeded" and transition.context.submit:
        direct_job = _build_direct_job(
            transition.entry,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.submit_job(
            transition.context.batch_api,
            direct_job,
            transition.execution,
            stage="direct_odm",
        )
        transition.execution["state"] = "odm_submitted"
    return transition.result()


def _advance_odm_submitted(transition: _Transition) -> dict[str, str]:
    """Observe ODM processing and submit its low-resource workspace upload."""

    observation = _kubernetes.observe_job(
        transition.context.batch_api,
        transition.execution,
        stage="direct_odm",
        default_name=_direct_job_name(transition.dataset_id),
    )
    if observation.state == "failed":
        transition.execution["state"] = "failed"
        transition.execution["reason"] = "direct_odm_job_failed"
    elif observation.state == "succeeded" and transition.context.submit:
        upload_job = _build_transfer_job(
            transition.entry,
            stage="workspace-upload",
            batch_id=transition.context.batch_id,
        )
        _kubernetes.submit_job(
            transition.context.batch_api,
            upload_job,
            transition.execution,
            stage="workspace_upload",
        )
        transition.execution["state"] = "workspace_upload_submitted"
    return transition.result()


_STATE_HANDLERS: dict[str, _StateHandler] = {
    "odm_download_submitted": _advance_download_submitted,
    "odm_submitted": _advance_odm_submitted,
    "queued": _advance_queued,
}


__all__ = ["advance_execution_state"]
