"""Define pure Prometheus alert-series identity, severity routing, and transition policy.

Only ``severity="critical"`` series get immediate failing and recovery messages from the
bridge. Every other series goes to the four-hourly digest in
:mod:`k8s.monitoring.prometheus_alert_digest`. Failure capture ignores this routing.
"""

from __future__ import annotations

import re
from typing import Any, Collection, Mapping, Sequence

from k8s.failure_logging.k8s_failure_alert_state import STATUS_FAILING
from k8s.monitoring.prometheus_alert_scope import AlertScope


ALERT_RESOURCE_TYPE = "prometheus-alert"
IMMEDIATE_SEVERITY = "critical"
_TERMINAL_JOB = re.compile(
    r"IHVBatchJobFailed\[job_name=([a-z0-9-]{1,253}),job_uid=([A-Za-z0-9-]{1,128})\]"
)
_IDENTITY_EXCLUDED_LABELS = frozenset(
    {"alertname", "namespace", "severity", "team", "prometheus", "prometheus_replica"}
)


def _string_mapping(value: object) -> dict[str, str]:
    """Retain string keys and values from labels or annotations."""

    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str) and isinstance(item, str)
    }


def alert_resource_name(alert: Mapping[str, Any]) -> str:
    """Build a readable stable identity for one Prometheus alert series.

    Args:
        alert: Prometheus alert object containing its series labels.

    Returns:
        Alert name with stable non-routing series labels when present.
    """

    labels = _string_mapping(alert.get("labels"))
    alert_name = labels.get("alertname", "unknown-alert")
    if alert_name == "IHVBatchJobFailed" and labels.get("job_uid"):
        return (
            f"{alert_name}[job_name={labels.get('job_name', '')},job_uid={labels['job_uid']}]"
        )
    series_labels = [
        f"{key}={value}"
        for key, value in sorted(labels.items())
        if key not in _IDENTITY_EXCLUDED_LABELS
    ]
    return f"{alert_name}[{','.join(series_labels)}]" if series_labels else alert_name


def alert_series_key(alert: Mapping[str, Any]) -> tuple[str, str]:
    """Return namespace and resource name for one alert series."""

    labels = _string_mapping(alert.get("labels"))
    return labels.get("namespace", ""), alert_resource_name(alert)


def terminal_job_reference(resource_name: str) -> tuple[str, str] | None:
    """Read the Kubernetes name and UID from a stored, confirmed alert identity."""
    match = _TERMINAL_JOB.fullmatch(resource_name)
    return (match[1], match[2]) if match else None


def firing_alerts(
    alerts: Sequence[dict[str, Any]],
    *,
    scope: AlertScope,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Select firing IHV alert series owned by monitored namespaces and one team.

    Args:
        alerts: Prometheus alert objects in API response order.
        scope: Allowed alert namespace labels and the required team label.

    Returns:
        Selected alert objects keyed by stable series identity.
    """

    selected: dict[tuple[str, str], dict[str, Any]] = {}
    for alert in alerts:
        labels = _string_mapping(alert.get("labels"))
        namespace = labels.get("namespace", "")
        if (
            alert.get("state") == "firing"
            and namespace in scope.namespaces
            and labels.get("team") == scope.team
            and labels.get("alertname", "").startswith("IHV")
        ):
            selected[alert_series_key(alert)] = alert
    return selected


def is_immediate(alert: Mapping[str, Any]) -> bool:
    """Return whether one alert gets immediate failing and recovery messages.

    Args:
        alert: Prometheus alert object with its labels.

    Returns:
        ``True`` only when the alert's ``severity`` label is ``critical``.
    """

    labels = alert.get("labels")
    return isinstance(labels, Mapping) and labels.get("severity") == IMMEDIATE_SEVERITY


def immediate_alerts(
    alerts: Mapping[tuple[str, str], dict[str, Any]],
) -> dict[tuple[str, str], dict[str, Any]]:
    """Select the firing series that get immediate messages.

    Args:
        alerts: Firing alert objects keyed by series identity.

    Returns:
        The critical subset, keyed by the same identities.
    """

    return {identity: alert for identity, alert in alerts.items() if is_immediate(alert)}


def previous_firing_alerts(
    state: Mapping[str, Any],
    *,
    namespaces: Collection[str],
) -> set[tuple[str, str]]:
    """Read previously firing Prometheus identities from transition state.

    Args:
        state: Shared transition-state object.
        namespaces: Allowed state-record namespaces.

    Returns:
        Stable series identities previously recorded as failing.
    """

    resources = state.get("resources")
    if not isinstance(resources, dict):
        return set()
    return {
        (record["namespace"], record["resource_name"])
        for record in resources.values()
        if isinstance(record, dict)
        and record.get("namespace") in namespaces
        and record.get("resource_type") == ALERT_RESOURCE_TYPE
        and record.get("status") == STATUS_FAILING
        and isinstance(record.get("namespace"), str)
        and isinstance(record.get("resource_name"), str)
    }


def alert_reason(alert: Mapping[str, Any]) -> str:
    """Compose rule-authored operator context for one alert transition.

    Args:
        alert: Prometheus alert object containing optional annotations.

    Returns:
        Summary and description when present, otherwise a stable fallback.
    """

    annotations = _string_mapping(alert.get("annotations"))
    summary = annotations.get("summary", "").strip()
    description = annotations.get("description", "").strip()
    if summary and description and summary != description:
        return f"{summary}: {description}"
    if summary or description:
        return summary or description
    return f"Prometheus alert {alert_resource_name(alert)} is firing."


__all__ = [
    "ALERT_RESOURCE_TYPE",
    "IMMEDIATE_SEVERITY",
    "alert_reason",
    "alert_resource_name",
    "alert_series_key",
    "firing_alerts",
    "immediate_alerts",
    "is_immediate",
    "previous_firing_alerts",
]
