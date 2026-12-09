"""Confirm terminal Job failures and retain their durable notification identity."""

from __future__ import annotations

import json
import re
import sys
from typing import Any

from k8s.failure_logging.k8s_failure_alert_state import (
    STATUS_FAILING,
    previous_status,
    resource_key,
)
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_alert_query
from k8s.monitoring.prometheus_alert_contract import is_immediate
from k8s.monitoring.prometheus_alert_scope import AlertScope
from k8s.monitoring.prometheus_failure_targets import failure_target
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


PENDING_STATE_KEY = "prometheus_terminal_job_pending"


def confirm_failures(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bind terminal failures to the current native Job UID."""
    confirmed = []
    client = None
    jobs: dict[tuple[str, str], dict[str, Any]] = {}
    for alert in alerts:
        labels = alert.get("labels", {})
        target = failure_target(alert)
        if labels.get("alertname") != "IHVBatchJobFailed":
            confirmed.append(alert)
            continue
        if target is None:
            continue
        namespace, name = target
        if target not in jobs:
            if client is None:
                client = KubernetesServiceAccountClient.from_environment()
            try:
                jobs[target] = client.request(
                    f"/apis/batch/v1/namespaces/{namespace}/jobs/{name}"
                )
            except KubernetesApiError as error:
                if error.status_code != 404:
                    raise
                jobs[target] = {}
        job = jobs[target]
        if not job:
            continue
        metadata = job.get("metadata", {})
        uid = metadata.get("uid", "")
        if (
            metadata.get("namespace") != namespace
            or metadata.get("name") != name
            or not isinstance(uid, str)
            or not re.fullmatch(r"[A-Za-z0-9-]{1,128}", uid)
        ):
            raise ValueError("Terminal Job response has an invalid identity")
        if any(
            condition.get("type") == "Failed" and condition.get("status") == "True"
            for condition in job.get("status", {}).get("conditions", [])
        ):
            confirmed.append({**alert, "labels": {**labels, "job_uid": uid}})
    return confirmed


def is_terminal_failure(resource_name: str) -> bool:
    """Retain terminal failure acknowledgments when their metric disappears."""
    return resource_name.startswith("IHVBatchJobFailed[")


def retain_pending_deliveries(
    current: dict[tuple[str, str], dict[str, Any]], state: dict[str, Any]
) -> bool:
    """Retain verified critical UID failures until accepted, even after the metric goes.

    Only a critical failure waits for an immediate message. A warning failure goes to the
    digest, so it never enters the queue, and a queued warning entry is dropped. An entry
    whose delivery the state records as failing is acknowledged and removed. Every other
    entry is added to ``current`` so that this poll can deliver it.

    Returns:
        Whether the pending queue changed in ``state``.

    Raises:
        ValueError: If the stored queue or one of its identities is invalid.
    """
    original = state.get(PENDING_STATE_KEY, {})
    if not isinstance(original, dict):
        raise ValueError("Terminal pending notification state is invalid")
    pending = json.loads(json.dumps(original))
    for identity, alert in current.items():
        if (
            is_terminal_failure(identity[1])
            and alert.get("labels", {}).get("job_uid")
            and is_immediate(alert)
        ):
            key = resource_key(
                identity[0], prometheus_alert_contract.ALERT_RESOURCE_TYPE, identity[1]
            )
            pending.setdefault(key, json.loads(json.dumps(alert)))
    for key, alert in list(pending.items()):
        if (
            not isinstance(alert, dict)
            or failure_target(alert) is None
            or alert.get("labels", {}).get("alertname") != "IHVBatchJobFailed"
            or not isinstance(alert.get("labels", {}).get("job_uid"), str)
            or not alert["labels"]["job_uid"]
        ):
            raise ValueError("Terminal pending notification identity is invalid")
        namespace, name = prometheus_alert_contract.alert_series_key(alert)
        if key != resource_key(namespace, prometheus_alert_contract.ALERT_RESOURCE_TYPE, name):
            raise ValueError("Terminal pending notification key differs from its UID")
        if not is_immediate(alert) or (
            previous_status(
                state,
                namespace=namespace,
                resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                resource_name=name,
            )
            == STATUS_FAILING
        ):
            del pending[key]
        else:
            current[namespace, name] = alert
    changed = pending != original
    if changed:
        if pending:
            state[PENDING_STATE_KEY] = pending
        else:
            state.pop(PENDING_STATE_KEY, None)
    return changed


def outage_failures(error: Exception, *, scope: AlertScope) -> list[dict[str, Any]]:
    """Confirm only owned terminal Job failures from the data an outage still returned.

    Args:
        error: The error of the failed scoped query.
        scope: Monitored namespaces and team that own the alerts.

    Returns:
        The confirmed terminal Job failures, or an empty list for an error without alerts.
    """

    if not isinstance(error, prometheus_alert_query.PrometheusAlertQueryUnavailable):
        return []
    available = prometheus_alert_contract.firing_alerts(error.alerts, scope=scope)
    candidates = [
        alert
        for alert in available.values()
        if alert.get("labels", {}).get("alertname") == "IHVBatchJobFailed"
    ]
    try:
        return confirm_failures(candidates)
    except Exception as exc:
        print(
            f"WARNING: Terminal Job confirmation unavailable during Prometheus outage: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return []
