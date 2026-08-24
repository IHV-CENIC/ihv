"""Define pure Prometheus alert-series identity and transition policy."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from scripts.k8s_failure_alert_state import STATUS_FAILING


ALERT_RESOURCE_TYPE = "prometheus-alert"
_IDENTITY_EXCLUDED_LABELS = frozenset({"alertname", "namespace", "severity", "team"})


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
    series_labels = [
        f"{key}={value}"
        for key, value in sorted(labels.items())
        if key not in _IDENTITY_EXCLUDED_LABELS
    ]
    return f"{alert_name}[{','.join(series_labels)}]" if series_labels else alert_name


def firing_alerts(
    alerts: Sequence[dict[str, Any]],
    *,
    namespace: str,
    team: str,
) -> dict[str, dict[str, Any]]:
    """Select firing IHV alert series owned by one namespace and team.

    Args:
        alerts: Prometheus alert objects in API response order.
        namespace: Required alert namespace label.
        team: Required alert team label.

    Returns:
        Selected alert objects keyed by stable series identity.
    """

    selected: dict[str, dict[str, Any]] = {}
    for alert in alerts:
        labels = _string_mapping(alert.get("labels"))
        if (
            alert.get("state") == "firing"
            and labels.get("namespace") == namespace
            and labels.get("team") == team
            and labels.get("alertname", "").startswith("IHV")
        ):
            selected[alert_resource_name(alert)] = alert
    return selected


def previous_firing_alerts(
    state: Mapping[str, Any],
    *,
    namespace: str,
) -> set[str]:
    """Read previously firing Prometheus identities from transition state.

    Args:
        state: Shared transition-state object.
        namespace: Required state-record namespace.

    Returns:
        Stable series identities previously recorded as failing.
    """

    resources = state.get("resources")
    if not isinstance(resources, dict):
        return set()
    return {
        record["resource_name"]
        for record in resources.values()
        if isinstance(record, dict)
        and record.get("namespace") == namespace
        and record.get("resource_type") == ALERT_RESOURCE_TYPE
        and record.get("status") == STATUS_FAILING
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
    "alert_reason",
    "alert_resource_name",
    "firing_alerts",
    "previous_firing_alerts",
]
