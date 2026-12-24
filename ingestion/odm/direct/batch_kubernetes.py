"""Own Kubernetes Job transport, durable identity, and observation for direct ODM.

The direct-ODM runner and publication lifecycle share this adapter so state decisions stay
independent from optional Kubernetes client imports, ApiException response handling, and
stage-scoped manifest identity projection and observation.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass
from typing import Any, Literal

from ingestion.odm.direct.batch_job_support import (
    DIRECT_ODM_JOB_NAMESPACE as _DIRECT_ODM_JOB_NAMESPACE,
)


DirectOdmJobStage = Literal[
    "direct_odm_download",
    "odm_metadata",
    "direct_odm",
    "workspace_upload",
    "cog",
    "quality_review",
    "workspace_cleanup",
]
DirectOdmJobState = Literal["missing", "failed", "succeeded", "running"]


@dataclass(frozen=True)
class DirectOdmJobIdentity:
    """Name and namespace persisted for one submitted or adopted direct-ODM Job.

    Attributes:
        name: Rendered Kubernetes Job name.
        namespace: Namespace containing the Job.
    """

    name: str
    namespace: str


@dataclass(frozen=True)
class DirectOdmJobObservation:
    """Resolved durable identity and normalized state for one direct-ODM Job.

    Attributes:
        identity: Persisted or deterministic fallback Job name and namespace.
        state: Normalized Kubernetes lifecycle state.
    """

    identity: DirectOdmJobIdentity
    state: DirectOdmJobState


def _create_job(batch_api: Any, body: Mapping[str, Any]) -> str | None:
    """Create one rendered Job, accepting an existing Kubernetes conflict.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        body: Rendered Job manifest with metadata and optional namespace.

    Returns:
        A non-empty UID from the API response, or None when it is unavailable.

    Raises:
        Exception: Any Kubernetes API error other than an already-existing Job conflict.
    """

    metadata = dict(body.get("metadata") or {})
    namespace = str(metadata.get("namespace") or _DIRECT_ODM_JOB_NAMESPACE)
    try:
        response = batch_api.create_namespaced_job(namespace=namespace, body=dict(body))
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) != 409:
            raise
        return None
    response_metadata = (
        response.get("metadata")
        if isinstance(response, Mapping)
        else getattr(response, "metadata", None)
    )
    uid = (
        response_metadata.get("uid")
        if isinstance(response_metadata, Mapping)
        else getattr(response_metadata, "uid", None)
    )
    return uid if isinstance(uid, str) and uid and uid == uid.strip() else None


def _archive_job_uid(execution: MutableMapping[str, Any], *, stage: DirectOdmJobStage) -> None:
    """Retain a prior UID observation before changing its stage identity.

    The audit preserves the recorded name and namespace without filling unknown fields.
    Other stage UIDs and existing history remain unchanged.
    """

    field = f"{stage}_job_uid"
    if field not in execution:
        return
    execution.setdefault("job_identity_history", []).append(
        {
            "stage": stage,
            "job_name": execution.get(f"{stage}_job_name"),
            "job_namespace": execution.get(f"{stage}_job_namespace"),
            "job_uid": execution[field],
        }
    )
    del execution[field]


def record_job_identity(
    execution: MutableMapping[str, Any],
    body: Mapping[str, Any],
    *,
    stage: DirectOdmJobStage,
) -> DirectOdmJobIdentity:
    """Persist a rendered Job's identity under its typed direct-ODM stage.

    This also adopts deterministic retry Jobs that are already running or succeeded, without
    resubmitting them. A changed name or namespace archives the old optional UID. An unchanged
    identity retains that observation, including the canonical legacy namespace fallback.

    Args:
        execution: Mutable durable execution section from one approval-manifest entry.
        body: Rendered Job manifest with explicit name and namespace metadata.
        stage: Durable execution-field prefix for the Job's direct-ODM stage.

    Returns:
        Exact Job name and namespace written to ``execution``.

    Raises:
        KeyError: If the rendered Job omits its name or namespace metadata.
    """

    metadata = dict(body["metadata"])
    identity = DirectOdmJobIdentity(
        name=str(metadata["name"]),
        namespace=str(metadata["namespace"]),
    )
    if (
        execution.get(f"{stage}_job_name") != identity.name
        or job_namespace(execution, f"{stage}_job_namespace") != identity.namespace
    ):
        _archive_job_uid(execution, stage=stage)
    execution[f"{stage}_job_name"] = identity.name
    execution[f"{stage}_job_namespace"] = identity.namespace
    return identity


def submit_job(
    batch_api: Any,
    body: Mapping[str, Any],
    execution: MutableMapping[str, Any],
    *,
    stage: DirectOdmJobStage,
) -> DirectOdmJobIdentity:
    """Create one direct-ODM Job and persist its durable stage identity.

    Every successful or conflict submission archives the prior UID, even for a reused name.
    Only the creation response can supply the new UID. A missing response UID leaves it
    unknown. Rendered manifest UIDs are not authoritative.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        body: Rendered Job manifest with explicit name and namespace metadata.
        execution: Mutable durable execution section from one approval-manifest entry.
        stage: Durable execution-field prefix for the submitted Job.

    Returns:
        Exact submitted Job name and namespace written to ``execution``.

    Raises:
        Exception: Any Kubernetes API error other than an already-existing Job conflict.
        KeyError: If the rendered Job omits its name or namespace metadata.
    """

    uid = _create_job(batch_api, body)
    _archive_job_uid(execution, stage=stage)
    identity = record_job_identity(execution, body, stage=stage)
    if uid is not None:
        execution[f"{stage}_job_uid"] = uid
    return identity


def delete_job(batch_api: Any, *, name: str, namespace: str) -> None:
    """Request background deletion of a deterministic Job before recreating it.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        name: Existing Job name to delete.
        namespace: Namespace containing the Job.

    Raises:
        Exception: Any Kubernetes API error other than a missing Job response.
    """

    try:
        batch_api.delete_namespaced_job(
            name=name,
            namespace=namespace,
            propagation_policy="Background",
        )
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) != 404:
            raise


def job_namespace(execution: Mapping[str, Any], field: str) -> str:
    """Return a recorded Job namespace or the canonical direct-ODM namespace.

    Args:
        execution: Durable execution section from one approval-manifest entry.
        field: Namespace field to read from that execution section.

    Returns:
        The recorded namespace, or the direct-ODM namespace when it is absent.
    """

    return str(execution.get(field) or _DIRECT_ODM_JOB_NAMESPACE)


def job_state(batch_api: Any, name: str, *, namespace: str) -> DirectOdmJobState:
    """Return the normalized lifecycle state for one Kubernetes Job.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        name: Job name to query.
        namespace: Namespace containing the Job.

    Returns:
        ``missing``, ``failed``, ``succeeded``, or ``running``.

    Raises:
        Exception: A Kubernetes API error other than a missing Job response.
    """

    try:
        job = batch_api.read_namespaced_job(name=name, namespace=namespace)
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) == 404:
            return "missing"
        raise
    status: Any
    if isinstance(job, Mapping):
        status = job.get("status", {})
    else:
        status = getattr(job, "status", None)
    if isinstance(status, Mapping):
        succeeded = status.get("succeeded")
        failed = status.get("failed")
    else:
        succeeded = getattr(status, "succeeded", None)
        failed = getattr(status, "failed", None)
    if failed:
        return "failed"
    if succeeded:
        return "succeeded"
    return "running"


def job_failure_exit_code(batch_api: Any, name: str, *, namespace: str) -> int | None:
    """Return the exit code that a Pod failure policy recorded on a failed Job, if any.

    A ``FailJob`` rule of a Pod failure policy sets the Failed condition of the Job to reason
    ``PodFailurePolicy`` and names the exit code in its message. The condition stays after
    Kubernetes removes the Pod.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        name: Job name to query.
        namespace: Namespace containing the Job.

    Returns:
        The exit code of the matching rule, or None when the Job is missing, has not failed,
        or failed for another reason.

    Raises:
        Exception: A Kubernetes API error other than a missing Job response.
    """

    try:
        job = batch_api.read_namespaced_job(name=name, namespace=namespace)
    except Exception as exc:  # Kubernetes ApiException is optional outside the cluster.
        if getattr(exc, "status", None) == 404:
            return None
        raise

    def field(value: Any, key: str) -> Any:
        return value.get(key) if isinstance(value, Mapping) else getattr(value, key, None)

    for condition in field(field(job, "status"), "conditions") or []:
        if (
            field(condition, "type") == "Failed"
            and field(condition, "status") == "True"
            and field(condition, "reason") == "PodFailurePolicy"
        ):
            match = re.search(r"exit code (\d+)", str(field(condition, "message") or ""))
            return int(match.group(1)) if match else None
    return None


def observe_job(
    batch_api: Any,
    execution: Mapping[str, Any],
    *,
    stage: DirectOdmJobStage,
    default_name: str,
) -> DirectOdmJobObservation:
    """Observe one submitted Job through its durable direct-ODM stage identity.

    Persisted names and namespaces take precedence so retries and adopted Jobs continue from
    the exact Kubernetes object recorded in the approval manifest. Deterministic names and the
    canonical namespace remain the fallback for older or partially written execution records.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        execution: Durable execution section from one approval-manifest entry.
        stage: Typed stage prefix for persisted Job identity fields.
        default_name: Deterministic Job name used when the stage name was not persisted.

    Returns:
        Resolved Job identity and its normalized Kubernetes state.

    Raises:
        Exception: A Kubernetes API error other than a missing Job response.
    """

    identity = DirectOdmJobIdentity(
        name=str(execution.get(f"{stage}_job_name") or default_name),
        namespace=job_namespace(execution, f"{stage}_job_namespace"),
    )
    return DirectOdmJobObservation(
        identity=identity,
        state=job_state(
            batch_api,
            identity.name,
            namespace=identity.namespace,
        ),
    )


def processor_reservations(batch_api: Any) -> dict[str, bool]:
    """Observe processor names and whether their Jobs still reserve resources.

    Include pending and terminating Jobs. A failed Pod does not release its Job's
    reservation before the terminal condition. Direct and node-local processors share
    the same stage label. API and malformed-response errors stop admission.
    """

    def field(value: Any, name: str, default: Any = None) -> Any:
        return (
            value.get(name, default)
            if isinstance(value, Mapping)
            else getattr(value, name, default)
        )

    reservations: dict[str, bool] = {}
    token = None
    while True:
        response = batch_api.list_namespaced_job(
            namespace=_DIRECT_ODM_JOB_NAMESPACE,
            label_selector="app.kubernetes.io/name=map-direct-odm-batch,ihv.cenic/stage=direct-odm",
            limit=100,
            _continue=token,
            _request_timeout=(3, 20),
        )
        items = field(response, "items")
        if not isinstance(items, list):
            raise ValueError("Processor Job inventory is missing")
        for job in items:
            name = field(field(job, "metadata"), "name")
            if not isinstance(name, str) or not name or name in reservations:
                raise ValueError("Processor Job identity is invalid or repeated")
            status = field(job, "status")
            terminal = any(
                field(c, "type") in {"Complete", "Failed"} and field(c, "status") == "True"
                for c in field(status, "conditions", []) or []
            )
            reservations[name] = bool(
                field(status, "active", 0)
                or field(status, "terminating", 0)
                or (not terminal and not field(field(job, "spec"), "suspend", False))
            )
        metadata = field(response, "metadata")
        token = (
            metadata.get("continue")
            if isinstance(metadata, Mapping)
            else getattr(metadata, "_continue", None)
        )
        if not token:
            return reservations


def _field(value: Any, name: str, default: Any = None) -> Any:
    """Read a field of a Kubernetes client object or of its dictionary form."""

    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def unfinished_jobs(batch_api: Any, label_selector: str) -> dict[str, str]:
    """Return the name of each unfinished Job of a selector, by its dataset label.

    Args:
        batch_api: Kubernetes BatchV1 API-compatible client.
        label_selector: Labels of the Jobs, such as an application and a stage.

    Returns:
        The ``ihv.cenic/dataset`` label of each Job that is neither complete nor failed,
        mapped to the Job name.
    """

    unfinished: dict[str, str] = {}
    token = None
    while True:
        response = batch_api.list_namespaced_job(
            namespace=_DIRECT_ODM_JOB_NAMESPACE,
            label_selector=label_selector,
            limit=100,
            _continue=token,
            _request_timeout=(3, 20),
        )
        for job in _field(response, "items", []) or []:
            conditions = _field(_field(job, "status"), "conditions", []) or []
            if not any(
                _field(c, "type") in {"Complete", "Failed"} and _field(c, "status") == "True"
                for c in conditions
            ):
                metadata = _field(job, "metadata")
                labels = _field(metadata, "labels", {}) or {}
                unfinished[str(labels.get("ihv.cenic/dataset", ""))] = str(
                    _field(metadata, "name", "")
                )
        page = _field(response, "metadata")
        token = _field(page, "_continue") or _field(page, "continue") or None
        if not token:
            return unfinished


def batch_api() -> Any:
    """Build a BatchV1 API client for in-cluster or local execution.

    Returns:
        Configured Kubernetes BatchV1 API client.

    Raises:
        kubernetes.config.ConfigException: If neither in-cluster nor local configuration loads.
    """

    from kubernetes import client, config

    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.BatchV1Api()


__all__ = [
    "DirectOdmJobIdentity",
    "DirectOdmJobObservation",
    "DirectOdmJobStage",
    "DirectOdmJobState",
    "batch_api",
    "delete_job",
    "job_failure_exit_code",
    "job_namespace",
    "job_state",
    "observe_job",
    "processor_reservations",
    "record_job_identity",
    "submit_job",
    "unfinished_jobs",
]
