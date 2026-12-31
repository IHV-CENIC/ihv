"""Advance direct-ODM entries through source-download and processor states.

The per-entry owner builds and persists a deterministic processing plan before delegating here.
This module owns ordinary Kubernetes execution and routes later durable states directly to the
publication owner without taking ownership of its retries, COG evidence, or registration.

A staged entry (:mod:`ingestion.odm.direct.processor_stages`) stays in ``odm_submitted`` while
its stage Jobs run one after another. ``execution.odm_stage`` names the stage of the current
Job. When a stage Job succeeds, the next tick submits the next stage. A failed stage fails the
entry with its stage recorded and the workspace kept on the claim, so a retry resumes there.
An entry that reuses the uploaded workspace of an earlier run
(:mod:`ingestion.odm.direct.workspace_reuse`) skips the metadata Job and starts at products.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from common.config.environment import bounded_int_env
from ingestion.odm.direct.batch_context import DirectOdmTransition, ExecutionContext
from ingestion.odm.direct import batch_kubernetes as _kubernetes
from ingestion.odm.direct import batch_publication as _publication
from ingestion.odm.direct.batch_job_support import (
    direct_odm_job_name as _direct_job_name,
)
from ingestion.odm.direct.batch_job_support import (
    direct_odm_stage_job_name as _stage_job_name,
)
from ingestion.odm.direct.batch_process_job import (
    build_direct_odm_job as _build_direct_job,
)
from ingestion.odm.direct.batch_process_job import (
    build_direct_odm_stage_job as _build_stage_job,
)
from ingestion.odm.direct.processor_stages import (
    PROCESSOR_STAGES,
    checked_stage,
    next_stage,
    staged_processor,
)
from ingestion.odm.direct.batch_transfer_jobs import (
    build_direct_odm_transfer_job as _build_transfer_job,
)
from ingestion.odm.direct.batch_transfer_jobs import (
    direct_odm_transfer_job_name as _transfer_job_name,
)
from ingestion.odm.sorted.publication import (
    public_asset_is_available as _public_asset_is_available,
)
from ingestion.odm.direct.local_job import build_local_odm_job, local_odm_job_name
from ingestion.odm.direct.metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    build_odm_metadata_job,
    odm_metadata_job_name,
)

from ingestion.odm.direct.workspace_reuse import REUSE_FIELD, first_stage, reuses_workspace

from ingestion.odm.direct.prepared_metadata_retry import (
    advance_prepared_metadata_retry,
    observe_prepared_retry,
    QUEUED_STATE,
)


_StateHandler = Callable[[DirectOdmTransition], dict[str, str]]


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

    transition = DirectOdmTransition(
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


def _advance_queued(transition: DirectOdmTransition) -> dict[str, str]:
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


def _advance_download_submitted(transition: DirectOdmTransition) -> dict[str, str]:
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
        if reuses_workspace(transition.entry):
            _start_reused_workspace(transition)
            return transition.result()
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


def _start_reused_workspace(transition: DirectOdmTransition) -> None:
    """Start the stage Jobs of an entry that restored the uploaded workspace of a run.

    The restored workspace holds the metadata records of the reused run, whose metadata Job
    had the current orientation preflight, as the rerun owner checked. So the entry records
    that run and that preflight in place of its own metadata Job, and its first stage Job
    starts when the processor admission has a slot.
    """

    transition.execution["odm_metadata_orientation_version"] = ORIENTATION_PREFLIGHT_VERSION
    transition.execution["odm_metadata_reused_from"] = transition.entry[REUSE_FIELD]
    _submit_stage(transition, first_stage(transition.entry))


def _advance_metadata_submitted(transition: DirectOdmTransition) -> dict[str, str]:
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
        if staged_processor(transition.entry):
            if transition.entry.get("asset_class") != "drone_multispectral":
                transition.execution["state"] = "failed"
                transition.execution["reason"] = "staged_processor_needs_multispectral"
                return transition.result()
            _submit_stage(transition, PROCESSOR_STAGES[0])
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
        if _submit_processor(transition, job):
            transition.execution["state"] = state
    return transition.result()


def _submit_processor(transition: DirectOdmTransition, job: dict[str, Any]) -> bool:
    """Submit a processor or stage Job when the processor admission has a slot.

    Returns:
        True when the Job was submitted, False when it waits for a slot.
    """

    if not _processor_slot_available(transition.context.batch_api, job["metadata"]["name"]):
        transition.execution["waiting_for_processor_capacity"] = True
        return False
    transition.execution.pop("waiting_for_processor_capacity", None)
    _kubernetes.submit_job(
        transition.context.batch_api,
        job,
        transition.execution,
        stage="direct_odm",
    )
    return True


def _submit_stage(transition: DirectOdmTransition, stage: str) -> None:
    """Submit one stage Job of a staged processor and record its stage when admitted."""

    job = _build_stage_job(transition.entry, stage=stage, batch_id=transition.context.batch_id)
    if _submit_processor(transition, job):
        transition.execution["odm_stage"] = stage
        transition.execution["state"] = "odm_submitted"


def _advance_odm_submitted(transition: DirectOdmTransition) -> dict[str, str]:
    """Observe ODM processing and submit its next stage or its low-resource workspace upload.

    A staged entry records each finished stage in ``odm_stages_completed``. Its next stage
    waits for a processor slot like a first processor. A recorded stage counts as finished
    even after Kubernetes removes its Job. A failed stage keeps ``odm_stage``, so the targeted
    retry resumes the workspace at that stage. When the failure policy of the stage Job kept an
    exit code, such as 137 for an OOM kill, it goes to ``odm_stage_exit_code``.
    """

    stage = transition.execution.get("odm_stage")
    if stage is not None:
        stage = checked_stage(stage)
    observation = _kubernetes.observe_job(
        transition.context.batch_api,
        transition.execution,
        stage="direct_odm",
        default_name=(
            _stage_job_name(transition.dataset_id, stage)
            if stage is not None
            else _direct_job_name(transition.dataset_id)
        ),
    )
    completed = transition.execution.get("odm_stages_completed") or []
    succeeded = observation.state == "succeeded" or (
        observation.state == "missing" and stage is not None and stage in completed
    )
    if observation.state == "failed":
        transition.execution["state"] = "failed"
        transition.execution["reason"] = "direct_odm_job_failed"
        if stage is not None:
            _record_stage_exit_code(transition, observation.identity)
    elif succeeded and transition.context.submit:
        if stage is not None:
            if stage not in completed:
                transition.execution["odm_stages_completed"] = [*completed, stage]
            following = next_stage(stage)
            if following is not None:
                _submit_stage(transition, following)
                return transition.result()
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


def _record_stage_exit_code(
    transition: DirectOdmTransition, identity: _kubernetes.DirectOdmJobIdentity
) -> None:
    """Record the exit code that the failure policy of a failed stage Job kept, if any.

    Exit code 137 is an OOM kill, so the targeted retry of that stage raises its memory.
    """

    code = _kubernetes.job_failure_exit_code(
        transition.context.batch_api, identity.name, namespace=identity.namespace
    )
    if code is None:
        transition.execution.pop("odm_stage_exit_code", None)
    else:
        transition.execution["odm_stage_exit_code"] = code


def _advance_local_odm_submitted(transition: DirectOdmTransition) -> dict[str, str]:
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
    """Keep ordinary and approved retry admissions under the same processor policy.

    ``MAP_DIRECT_ODM_MAX_ACTIVE_PROCESSORS`` sets the most processor Jobs that may hold their
    resources at once. The default, 0, sets no limit, so every processor is admitted. A Job
    that already exists is adopted under any limit.
    """
    limit = bounded_int_env(
        "MAP_DIRECT_ODM_MAX_ACTIVE_PROCESSORS", default=0, minimum=0, maximum=10_000
    )
    if limit == 0:
        return True
    reservations = _kubernetes.processor_reservations(batch_api)
    return name in reservations or sum(reservations.values()) < limit


def _advance_prepared_retry(transition: DirectOdmTransition) -> dict[str, str]:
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
