"""Advance direct-ODM entries through source-download and processor states.

The per-entry owner builds and persists a deterministic processing plan before delegating here.
This module owns ordinary Kubernetes execution and routes later durable states directly to the
publication owner without taking ownership of its retries, COG evidence, or registration.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ingestion.odm.direct_odm_batch_context import ExecutionContext
from ingestion.odm import direct_odm_batch_kubernetes as _kubernetes
from ingestion.odm import direct_odm_batch_publication as _publication
from ingestion.odm.direct_odm_batch_job_support import (
    direct_odm_job_name as _direct_job_name,
)
from ingestion.odm.direct_odm_batch_process_job import (
    build_direct_odm_job as _build_direct_job,
)
from ingestion.odm.direct_odm_batch_transfer_jobs import (
    build_direct_odm_transfer_job as _build_transfer_job,
)
from ingestion.odm.direct_odm_batch_transfer_jobs import (
    direct_odm_transfer_job_name as _transfer_job_name,
)
from ingestion.sorting.sorted_odm_publication import (
    public_asset_is_available as _public_asset_is_available,
)
from ingestion.odm.direct_odm_local_job import build_local_odm_job, local_odm_job_name
from ingestion.odm.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    build_odm_metadata_job,
    odm_metadata_job_name,
)

from ingestion.odm.prepared_metadata_retry import (
    advance_prepared_metadata_retry,
    observe_prepared_retry,
    QUEUED_STATE,
)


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
    context: ExecutionContext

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
_MAX_ACTIVE_PROCESSORS = 3


def advance_execution_state(
    entry: dict[str, Any],
    execution: dict[str, Any],
    plan: Mapping[str, Any],
    product: Mapping[str, Any],
    *,
    context: ExecutionContext,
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
    """Observe source download and submit pinned low-resource ODM metadata parsing."""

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
        metadata_job = build_odm_metadata_job(
            transition.entry,
            batch_id=transition.context.batch_id,
        )
        _kubernetes.submit_job(
            transition.context.batch_api,
            metadata_job,
            transition.execution,
            stage="odm_metadata",
        )
        transition.execution["odm_metadata_orientation_version"] = (
            ORIENTATION_PREFLIGHT_VERSION
        )
        transition.execution["state"] = "odm_metadata_submitted"
    return transition.result()


def _advance_metadata_submitted(transition: _Transition) -> dict[str, str]:
    """Reserve the high-resource processor only after verified metadata succeeds."""

    observation = _kubernetes.observe_job(
        transition.context.batch_api,
        transition.execution,
        stage="odm_metadata",
        default_name=odm_metadata_job_name(transition.dataset_id),
    )
    if observation.state in {"failed", "missing"}:
        transition.execution["state"] = "failed"
        transition.execution["reason"] = f"odm_metadata_job_{observation.state}"
    elif observation.state == "succeeded":
        if (
            transition.execution.get("odm_metadata_orientation_version")
            != ORIENTATION_PREFLIGHT_VERSION
            or observation.identity.name != odm_metadata_job_name(transition.dataset_id)
        ):
            transition.execution["state"] = "failed"
            transition.execution["reason"] = "odm_metadata_orientation_preflight_missing"
            return transition.result()
        if not transition.context.submit:
            return transition.result()
        if transition.entry.get("workspace_mode") == "node_local":
            job = build_local_odm_job(
                transition.entry,
                batch_id=transition.context.batch_id,
                require_metadata=True,
            )
            state = "local_odm_submitted"
        else:
            job = _build_direct_job(
                transition.entry,
                batch_id=transition.context.batch_id,
                require_metadata=True,
            )
            state = "odm_submitted"
        if not _processor_slot_available(
            transition.context.batch_api, job["metadata"]["name"]
        ):
            transition.execution["waiting_for_processor_capacity"] = True
            return transition.result()
        transition.execution.pop("waiting_for_processor_capacity", None)
        _kubernetes.submit_job(
            transition.context.batch_api,
            job,
            transition.execution,
            stage="direct_odm",
        )
        transition.execution["state"] = state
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


def _advance_local_odm_submitted(transition: _Transition) -> dict[str, str]:
    """Advance only after local processing and verified upload both succeed."""

    if "prepared_metadata_retry_result" in transition.execution:
        observation = observe_prepared_retry(
            transition.entry, batch_api=transition.context.batch_api
        )
    else:
        observation = _kubernetes.observe_job(
            transition.context.batch_api,
            transition.execution,
            stage="direct_odm",
            default_name=local_odm_job_name(transition.dataset_id),
        )
    if observation.state in {"failed", "missing"}:
        transition.execution["state"] = "failed"
        transition.execution["reason"] = f"local_odm_job_{observation.state}"
    elif observation.state == "succeeded":
        transition.execution["workspace_upload_job_name"] = observation.identity.name
        transition.execution["workspace_upload_job_namespace"] = observation.identity.namespace
        transition.execution["state"] = "workspace_upload_submitted"
    return transition.result()


def _processor_slot_available(batch_api: Any, name: str) -> bool:
    """Keep ordinary and approved retry admissions under the same processor policy."""
    reservations = _kubernetes.processor_reservations(batch_api)
    return name in reservations or sum(reservations.values()) < _MAX_ACTIVE_PROCESSORS


def _advance_prepared_retry(transition: _Transition) -> dict[str, str]:
    """Use the prepared retry owner without changing ordinary metadata identity rules."""
    return advance_prepared_metadata_retry(
        transition.entry,
        context=transition.context,
        can_admit=lambda name: _processor_slot_available(transition.context.batch_api, name),
    )


_STATE_HANDLERS: dict[str, _StateHandler] = {
    QUEUED_STATE: _advance_prepared_retry,
    "local_odm_submitted": _advance_local_odm_submitted,
    "odm_download_submitted": _advance_download_submitted,
    "odm_metadata_submitted": _advance_metadata_submitted,
    "odm_submitted": _advance_odm_submitted,
    "queued": _advance_queued,
}


__all__ = ["advance_execution_state"]
