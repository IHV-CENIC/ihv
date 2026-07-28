"""Keep Kubernetes Job backoff authoritative for Dagster step health.

Dagster's Kubernetes step handler treats any failed Job pod as a failed step, even while
the Job controller still has retries available. This adapter keeps the upstream executor
definition but reports a failed step only after Kubernetes adds a terminal ``Failed`` or
``FailureTarget`` Job condition.
"""

from __future__ import annotations

from typing import Any

from dagster._core.executor.step_delegating import (  # type: ignore[import-not-found]
    CheckStepHealthResult,
)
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
    return CheckStepHealthResult.healthy()


K8sStepHandler.check_step_health = _check_step_health_after_kubernetes_retries


__all__ = ["job_status_has_terminal_failure", "k8s_job_executor"]
