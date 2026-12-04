"""Route IHV alert series to immediate messages or to the warning digest.

Only ``severity="critical"`` series get immediate failing and recovery messages from the
bridge. Every other series goes to the four-hourly digest in
:mod:`k8s.monitoring.prometheus_alert_digest`. Failure capture ignores this routing.

Before this routing, the bridge sent immediate messages for every severity. Its transition
state can therefore hold warning series as failing. A one-time migration clears those records
without a recovery message. State records do not keep a severity. A firing series supplies
its own label. For a series that stopped, the scoped rule definitions supply the severity of
its alert name.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from typing import Any

from k8s.failure_logging.k8s_failure_alert_state import resource_key
from k8s.monitoring import prometheus_alert_contract


IMMEDIATE_SEVERITY = "critical"
ROUTING_STATE_KEY = "prometheus_alert_routing"
_ROUTING_MARKER = {"immediate_severity": IMMEDIATE_SEVERITY}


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


def rule_severities(rules: Iterable[Mapping[str, Any]]) -> dict[str, frozenset[str]]:
    """Collect the severity labels of each scoped alert rule by alert name.

    Args:
        rules: Alerting rule definitions from the Prometheus rules API.

    Returns:
        Every severity seen for each alert name, across all rule sources.
    """

    severities: dict[str, set[str]] = {}
    for rule in rules:
        name = rule.get("name")
        labels = rule.get("labels")
        if not isinstance(name, str) or not isinstance(labels, Mapping):
            continue
        severity = labels.get("severity")
        severities.setdefault(name, set())
        if isinstance(severity, str):
            severities[name].add(severity)
    return {name: frozenset(values) for name, values in severities.items()}


def migration_pending(state: Mapping[str, Any]) -> bool:
    """Return whether this state still needs the one-time routing migration.

    Args:
        state: Bridge transition state.

    Returns:
        ``True`` until the migration marker is stored in the state.
    """

    return state.get(ROUTING_STATE_KEY) != _ROUTING_MARKER


def migrate_state(
    state: dict[str, Any],
    *,
    current: Mapping[tuple[str, str], Mapping[str, Any]],
    namespaces: Collection[str],
    read_rules: Callable[[], Iterable[Mapping[str, Any]]],
) -> list[tuple[str, str]]:
    """Clear failing records of non-critical series without a recovery message.

    A firing series keeps its record only when its own label is critical. A series that
    stopped keeps its record only when a scoped rule with its alert name is critical. A record
    whose rule no longer exists is cleared too. The rule read happens only when a failing
    series has stopped. The migration marks the state as done.

    Args:
        state: Bridge transition state, changed in place.
        current: Firing alerts of a complete Prometheus read, keyed by series identity.
        namespaces: Namespaces whose records the bridge owns.
        read_rules: Callable that returns the scoped alerting rule definitions.

    Returns:
        The cleared series identities, in sorted order.

    Raises:
        ValueError: A series stopped and the rule read returned no rules. An empty read
            cannot show which stopped records are critical. The state is then unchanged.
        Exception: Any error from ``read_rules``. The state is then unchanged.
    """

    failing = prometheus_alert_contract.previous_firing_alerts(state, namespaces=namespaces)
    stopped = failing - set(current)
    severities = rule_severities(read_rules()) if stopped else {}
    if stopped and not severities:
        raise ValueError("The scoped rule read returned no alerting rules.")
    cleared: list[tuple[str, str]] = []
    for namespace, name in sorted(failing):
        if (namespace, name) in current:
            keep = is_immediate(current[namespace, name])
        else:
            alert_name = name.split("[", 1)[0]
            keep = IMMEDIATE_SEVERITY in severities.get(alert_name, frozenset())
        if not keep:
            alert_type = prometheus_alert_contract.ALERT_RESOURCE_TYPE
            del state["resources"][resource_key(namespace, alert_type, name)]
            cleared.append((namespace, name))
    state[ROUTING_STATE_KEY] = dict(_ROUTING_MARKER)
    return cleared


__all__ = [
    "IMMEDIATE_SEVERITY",
    "ROUTING_STATE_KEY",
    "immediate_alerts",
    "is_immediate",
    "migrate_state",
    "migration_pending",
    "rule_severities",
]
