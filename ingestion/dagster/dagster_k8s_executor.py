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


_TERMINAL_FAILURE_CONDITIONS = {"Failed", "FailureTarget"}


def job_status_has_terminal_failure(status: Any) -> bool:
    """Return whether Kubernetes has declared a Job terminally failed."""

    return any(
        getattr(condition, "type", None) in _TERMINAL_FAILURE_CONDITIONS
        and str(getattr(condition, "status", "")).lower() == "true"
        for condition in (getattr(status, "conditions", None) or ())
    )


def retry_stalled_mount_pods(
    api_client: Any,
    *,
    job_name: str,
    namespace: str,
    startup_timeout_seconds: float = 300,
) -> list[str]:
    """Replace pods blocked on mounts before startup; let Job backoff bound retries.

    Started containers, completed mounts, other owners, and young pods are excluded.
    UID and resource-version preconditions prevent deletion after an observed pod changes.
    Ordinary deletion lets Kubernetes count the failed attempt and enforce backoffLimit.
    """
    retried = []
    for pod in api_client.get_pods_in_job(job_name=job_name, namespace=namespace):
        metadata, status = pod.metadata, pod.status
        if status.phase != "Pending" or metadata.deletion_timestamp:
            continue
        if not any(
            owner.kind == "Job" and owner.name == job_name and owner.controller
            for owner in (metadata.owner_references or [])
        ):
            continue
        if (
            not metadata.creation_timestamp
            or not metadata.uid
            or not metadata.resource_version
        ):
            continue
        age = (datetime.now(timezone.utc) - metadata.creation_timestamp).total_seconds()
        if age < startup_timeout_seconds:
            continue
        if any(
            condition.type == "PodReadyToStartContainers" and condition.status == "True"
            for condition in (status.conditions or [])
        ):
            continue
        containers = (status.container_statuses or []) + (status.init_container_statuses or [])
        if any(
            container.restart_count
            or (container.state and (container.state.running or container.state.terminated))
            or (container.last_state and container.last_state.terminated)
            for container in containers
        ):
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
        try:
            api_client.core_api.delete_namespaced_pod(
                name=metadata.name,
                namespace=namespace,
                body=V1DeleteOptions(
                    preconditions=V1Preconditions(
                        uid=metadata.uid,
                        resource_version=metadata.resource_version,
                    )
                ),
                _request_timeout=(5, 15),
            )
        except ApiException as exc:
            if exc.status not in {404, 409}:
                raise
        else:
            retried.append(metadata.name)
    return retried


def _check_step_health_after_kubernetes_retries(
    self: K8sStepHandler,
    step_handler_context: Any,
) -> CheckStepHealthResult:
    """Check the terminal Job condition instead of its cumulative failed-pod count."""

    step_key = self._get_step_key(step_handler_context)
    job_name = self._get_k8s_step_job_name(step_handler_context)
    container_context = self._get_container_context(step_handler_context)
    status = self._api_client.get_job_status(
        namespace=container_context.namespace,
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
        for pod_name in retry_stalled_mount_pods(
            self._api_client,
            job_name=job_name,
            namespace=container_context.namespace,
        ):
            step_handler_context.get_step_context(step_key).log.warning(
                "Replaced pre-start pod %s after five minutes of mount failure; "
                "Kubernetes Job backoff controls remaining retries.",
                pod_name,
            )
    return CheckStepHealthResult.healthy()


K8sStepHandler.check_step_health = _check_step_health_after_kubernetes_retries


__all__ = ["job_status_has_terminal_failure", "k8s_job_executor"]
