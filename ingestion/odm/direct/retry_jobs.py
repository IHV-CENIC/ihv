"""Render retry processor and orientation Jobs without execution or approval mutation."""

from typing import Any

from ingestion.odm.direct.batch_job_support import (
    direct_odm_retry_job_name as _direct_retry_job_name,
)
from ingestion.odm.direct.batch_process_job import (
    build_direct_odm_job as _build_direct_job,
)
from ingestion.odm.direct.batch_process_job import build_direct_odm_stage_job
from ingestion.odm.direct.local_job import (
    build_local_odm_job,
    build_local_odm_metadata_job,
)
from ingestion.odm.direct.metadata_job import build_odm_metadata_job
from ingestion.odm.direct import retry_policy
from ingestion.odm.direct.processor_stages import PROCESSOR_STAGES, staged_processor


def _exclude_node(pod_spec: dict[str, Any], excluded_node: str) -> None:
    """Apply one exclusion to every existing required node-affinity term."""
    required = (
        pod_spec.setdefault("affinity", {})
        .setdefault("nodeAffinity", {})
        .setdefault("requiredDuringSchedulingIgnoredDuringExecution", {})
    )
    for term in required.setdefault("nodeSelectorTerms", [{}]):
        term.setdefault("matchExpressions", []).append(
            {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": [excluded_node]}
        )


def build_retry_processor(
    entry: dict[str, Any],
    *,
    retry_token: str,
    previous_job_name: str,
    metadata_job_name: str | None = None,
    excluded_node: str | None = None,
    odm_stage: str | None = None,
) -> dict[str, Any]:
    """Render the existing retry contract with an optional approved node exclusion.

    A staged entry retries one stage Job, ``odm_stage``, or its first stage when that is None.
    It resumes ODM in the workspace that the failed stage kept on the claim.
    """
    name = _direct_retry_job_name(str(entry["dataset_id"]), retry_token)
    if entry.get("workspace_mode") == "node_local":
        job = build_local_odm_job(
            entry,
            batch_id=f"direct-retry-{retry_token}",
            job_name=name,
            require_metadata=True,
            metadata_job_name=metadata_job_name,
        )
    elif staged_processor(entry):
        job = build_direct_odm_stage_job(
            entry,
            stage=odm_stage or PROCESSOR_STAGES[0],
            batch_id=f"direct-retry-{retry_token}",
            job_name=name,
        )
    else:
        job = _build_direct_job(
            entry, batch_id=f"direct-retry-{retry_token}", require_metadata=True
        )
    labels = dict(job["metadata"]["labels"])
    labels.update(
        {
            "ihv.cenic/retry-of": retry_policy.slug_label(previous_job_name),
            "ihv.cenic/retry-token": retry_policy.slug_label(retry_token),
        }
    )
    job["metadata"].update(name=name, labels=labels)
    pod = job["spec"]["template"]
    pod["metadata"]["labels"] = labels
    if excluded_node is not None:
        if not excluded_node or excluded_node != excluded_node.strip():
            raise ValueError("Retry node exclusion is invalid")
        _exclude_node(pod["spec"], excluded_node)
    return job


def build_retry_metadata_job(
    entry: dict[str, Any], *, job_name: str, excluded_node: str | None = None
) -> dict[str, Any]:
    """Render orientation preflight using the source entry's workspace policy.

    Args:
        entry: Failed source entry selected and validated by the caller.
        job_name: Exact retry metadata identity derived by the caller.
        excluded_node: Optional hostname already validated by the preflight workflow.

    Returns:
        Metadata Job with the existing workspace and required-affinity policy.
    """
    builder = (
        build_local_odm_metadata_job
        if entry.get("workspace_mode") == "node_local"
        else build_odm_metadata_job
    )
    job = builder(entry, batch_id="orientation-retry-preflight", job_name=job_name)
    if excluded_node is not None:
        _exclude_node(job["spec"]["template"]["spec"], excluded_node)
    return job


__all__ = ["build_retry_processor", "build_retry_metadata_job"]
