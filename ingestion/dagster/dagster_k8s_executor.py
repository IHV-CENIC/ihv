"""Keep Kubernetes Job backoff authoritative for Dagster step health.

Dagster's Kubernetes step handler treats any failed Job pod as a failed step, even while
the Job controller still has retries available. This adapter keeps the upstream executor
definition and waits for terminal Kubernetes failure. A successful replacement Job must also
have a terminal Dagster step event, so a no-op worker cannot leave the run waiting forever.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from kubernetes.client import V1DeleteOptions, V1Preconditions
from kubernetes.client.exceptions import ApiException

from dagster._core.executor.step_delegating import (  # type: ignore[import-not-found]
    CheckStepHealthResult,
)
from dagster._core.execution.stats import StepEventStatus  # type: ignore[import-not-found]
from dagster_k8s import k8s_job_executor  # type: ignore[import-not-found]
from dagster_k8s.executor import K8sStepHandler  # type: ignore[import-not-found]

from ingestion.workflows.splat_execution_budget import GpuStartupWait, gpu_startup_wait


_TERMINAL_FAILURE_CONDITIONS = {"Failed", "FailureTarget"}


def job_status_has_terminal_failure(status: Any) -> bool:
    """Return whether Kubernetes has declared a Job terminally failed."""

    return any(
        getattr(condition, "type", None) in _TERMINAL_FAILURE_CONDITIONS
        and str(getattr(condition, "status", "")).lower() == "true"
        for condition in (getattr(status, "conditions", None) or ())
    )


def _job_pods_before_start(
    api_client: Any,
    *,
    job_name: str,
    namespace: str,
    pods: list[Any] | None,
    include_init: bool,
) -> list[Any]:
    """Return unchanged pending pods of the Job before their containers start.

    Args:
        api_client: Dagster Kubernetes client wrapper with ``get_pods_in_job``.
        job_name: Name of the step Job that must control each pod.
        namespace: Namespace of the Job.
        pods: The Job's pods from one listing. ``None`` lists them here.
        include_init: Whether a started init container also counts as a start.

    Returns:
        Pending, non-terminating pods with a UID and resource version, controlled by the
        Job, in which no counted container has run or restarted.
    """
    if pods is None:
        pods = api_client.get_pods_in_job(job_name=job_name, namespace=namespace)
    before_start = []
    for pod in pods:
        metadata, status = pod.metadata, pod.status
        if status.phase != "Pending" or metadata.deletion_timestamp:
            continue
        if not any(
            owner.kind == "Job" and owner.name == job_name and owner.controller
            for owner in (metadata.owner_references or [])
        ):
            continue
        if not metadata.uid or not metadata.resource_version:
            continue
        containers = list(status.container_statuses or [])
        if include_init:
            containers += status.init_container_statuses or []
        if any(
            container.restart_count
            or (container.state and (container.state.running or container.state.terminated))
            or (container.last_state and container.last_state.terminated)
            for container in containers
        ):
            continue
        before_start.append(pod)
    return before_start


def _delete_observed_pod(api_client: Any, pod: Any, namespace: str) -> bool:
    """Delete only the observed pod version. A 404 or 409 leaves it to the next pass."""
    try:
        api_client.core_api.delete_namespaced_pod(
            name=pod.metadata.name,
            namespace=namespace,
            body=V1DeleteOptions(
                preconditions=V1Preconditions(
                    uid=pod.metadata.uid,
                    resource_version=pod.metadata.resource_version,
                )
            ),
            _request_timeout=(5, 15),
        )
    except ApiException as exc:
        if exc.status not in {404, 409}:
            raise
        return False
    return True


def _true_condition(status: Any, condition_type: str) -> Any | None:
    """Return the pod condition of this type when it is true now."""
    for condition in status.conditions or []:
        if condition.type == condition_type and condition.status == "True":
            return condition
    return None


def _requests_gpu(spec: Any) -> bool:
    """Return whether any container requests or limits at least one NVIDIA GPU."""
    for container in (spec.containers or []) + (spec.init_containers or []):
        resources = container.resources
        for quantities in (resources.limits, resources.requests) if resources else ():
            if float((quantities or {}).get("nvidia.com/gpu", 0) or 0) > 0:
                return True
    return False


def _gpu_startup(pod: Any, now: datetime) -> GpuStartupWait | None:
    """Measure a GPU pod's wait since scheduling. ``None`` for other pods."""
    scheduled = _true_condition(pod.status, "PodScheduled")
    scheduled_at = getattr(scheduled, "last_transition_time", None)
    if scheduled_at is None or not _requests_gpu(pod.spec):
        return None
    ready = _true_condition(pod.status, "PodReadyToStartContainers")
    return gpu_startup_wait(
        scheduled_at=scheduled_at,
        now=now,
        ready_at=getattr(ready, "last_transition_time", None),
    )


def release_stalled_gpu_pods(
    api_client: Any,
    *,
    job_name: str,
    namespace: str,
    pods: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Release GPU pods that reach the hard idle limit before a main container starts.

    The clock starts at scheduling, when Kubernetes binds the GPU. Image pulls, mounts and
    init containers count against the 900-second hard limit. Ordinary deletion lets
    Kubernetes count the failed attempt and enforce backoffLimit. No main container has
    run, so no checkpoint or output can be lost.

    Args:
        api_client: Dagster Kubernetes client wrapper with ``get_pods_in_job`` and
            ``core_api``.
        job_name: Name of the step Job that must control each pod.
        namespace: Namespace of the Job.
        pods: The Job's pods from one listing. ``None`` lists them here.

    Returns:
        One record per released pod: ``pod``, ``waited_seconds`` and
        ``mounts_ready_seconds``. The mount time is ``None`` when the pod was not yet
        ready to start containers.

    Raises:
        ApiException: The pod listing failed, or the API rejected the delete with a status
            other than 404 or 409.
    """
    released = []
    now = datetime.now(timezone.utc)
    for pod in _job_pods_before_start(
        api_client, job_name=job_name, namespace=namespace, pods=pods, include_init=False
    ):
        wait = _gpu_startup(pod, now)
        if wait is None or wait.state != "hard_limit":
            continue
        if _delete_observed_pod(api_client, pod, namespace):
            released.append(
                {
                    "pod": pod.metadata.name,
                    "waited_seconds": wait.waited_seconds,
                    "mounts_ready_seconds": wait.mounts_ready_seconds,
                }
            )
    return released


def retry_stalled_mount_pods(
    api_client: Any,
    *,
    job_name: str,
    namespace: str,
    startup_timeout_seconds: float = 300,
    pods: list[Any] | None = None,
) -> list[str]:
    """Replace pods blocked on mounts before startup and let Job backoff bound retries.

    Started containers, completed mounts, other owners, and young pods are excluded.
    UID and resource-version preconditions prevent deletion after an observed pod changes.
    Ordinary deletion lets Kubernetes count the failed attempt and enforce backoffLimit.

    Args:
        api_client: Dagster Kubernetes client wrapper with ``get_pods_in_job`` and
            ``core_api``.
        job_name: Name of the step Job that must control each pod.
        namespace: Namespace of the Job.
        startup_timeout_seconds: Minimum pod age before a mount failure is retried.
        pods: The Job's pods from one listing. ``None`` lists them here.

    Returns:
        Names of the pods deleted for a retry.

    Raises:
        ApiException: A pod or event listing failed, or the API rejected the delete with a
            status other than 404 or 409.
    """
    retried = []
    for pod in _job_pods_before_start(
        api_client, job_name=job_name, namespace=namespace, pods=pods, include_init=True
    ):
        metadata = pod.metadata
        if not metadata.creation_timestamp:
            continue
        age = (datetime.now(timezone.utc) - metadata.creation_timestamp).total_seconds()
        if age < startup_timeout_seconds:
            continue
        if _true_condition(pod.status, "PodReadyToStartContainers") is not None:
            continue
        events = api_client.core_api.list_namespaced_event(
            namespace=namespace,
            field_selector=f"involvedObject.uid={metadata.uid}",
            _request_timeout=(5, 15),
        )
        if not any(
            event.reason in {"FailedMount", "FailedAttachVolume"} for event in events.items
        ):
            continue
        if _delete_observed_pod(api_client, pod, namespace):
            retried.append(metadata.name)
    return retried


def _check_step_health_after_kubernetes_retries(
    self: K8sStepHandler,
    step_handler_context: Any,
) -> CheckStepHealthResult:
    """Check the terminal Job condition instead of its cumulative failed-pod count."""

    step_key = self._get_step_key(step_handler_context)
    job_name = self._get_k8s_step_job_name(step_handler_context)
    namespace = self._get_container_context(step_handler_context).namespace
    if not namespace:
        raise ValueError(f"Kubernetes job {job_name} for step {step_key} has no namespace.")
    status = self._api_client.get_job_status(
        namespace=namespace,
        job_name=job_name,
    )
    if not status:
        return CheckStepHealthResult.unhealthy(
            reason=f"Kubernetes job {job_name} for step {step_key} could not be found."
        )
    if job_status_has_terminal_failure(status):
        return CheckStepHealthResult.unhealthy(
            reason=(
                f"Discovered terminally failed Kubernetes job {job_name} for step {step_key}."
            ),
        )
    if status.succeeded:
        step_stats = step_handler_context.instance.get_run_step_stats(
            step_handler_context.execute_step_args.run_id, step_keys=[step_key]
        )
        terminal_states = {
            StepEventStatus.SUCCESS,
            StepEventStatus.FAILURE,
            StepEventStatus.SKIPPED,
        }
        if not any(stat.status in terminal_states for stat in step_stats):
            return CheckStepHealthResult.unhealthy(
                reason=(
                    f"Kubernetes job {job_name} completed without a terminal Dagster step "
                    f"event for {step_key}. Its replacement worker may have skipped "
                    "an unfinished step."
                )
            )
    else:
        # One listing serves both checks. A released pod is not retried again.
        pods = list(self._api_client.get_pods_in_job(job_name=job_name, namespace=namespace))
        released_names = set()
        for released in release_stalled_gpu_pods(
            self._api_client,
            job_name=job_name,
            namespace=namespace,
            pods=pods,
        ):
            released_names.add(released["pod"])
            mounts = released["mounts_ready_seconds"]
            step_handler_context.get_step_context(step_key).log.warning(
                "Released GPU pod %s %.0f seconds after scheduling without a started "
                "container (%s); Kubernetes Job backoff controls remaining retries.",
                released["pod"],
                released["waited_seconds"],
                "mounts incomplete"
                if mounts is None
                else f"mounts ready after {mounts:.0f} s",
            )
        remaining = {
            pod.metadata.name: pod for pod in pods if pod.metadata.name not in released_names
        }
        now = datetime.now(timezone.utc)
        for pod_name in retry_stalled_mount_pods(
            self._api_client,
            job_name=job_name,
            namespace=namespace,
            pods=list(remaining.values()),
        ):
            wait = _gpu_startup(remaining[pod_name], now)
            step_handler_context.get_step_context(step_key).log.warning(
                "Replaced pre-start pod %s after five minutes of mount failure%s; "
                "Kubernetes Job backoff controls remaining retries.",
                pod_name,
                ""
                if wait is None
                else f" (GPU idle {wait.waited_seconds:.0f} s since scheduling)",
            )
    return CheckStepHealthResult.healthy()


K8sStepHandler.check_step_health = _check_step_health_after_kubernetes_retries


__all__ = [
    "job_status_has_terminal_failure",
    "k8s_job_executor",
    "release_stalled_gpu_pods",
    "retry_stalled_mount_pods",
]
