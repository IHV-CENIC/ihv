"""Shared Prometheus alert fixtures for the split alert delivery suites."""

from __future__ import annotations

__all__ = ["firing_alert"]


def firing_alert(
    name: str,
    *,
    state: str = "firing",
    namespace: str = "nrp-thingsboard",
    team: str = "ihv",
    pod: str = "influxdb-standby-0",
    severity: str = "warning",
) -> dict[str, object]:
    """Build one alert series in the shape the Prometheus API returns.

    The defaults describe an owned IHV alert that the bridge selects, so a test
    that changes one label can show exactly which label decides the outcome.

    Args:
        name: Value of the ``alertname`` label.
        state: Alert state, such as ``firing`` or ``pending``.
        namespace: Namespace label the bridge matches against its owned list.
        team: Team label the bridge matches against its owned team.
        pod: Pod label that gives the alert series its stable name.
        severity: Severity label. Only ``critical`` alerts get immediate messages.

    Returns:
        One alert record with labels, annotations, state, and activation time.
    """

    return {
        "labels": {
            "alertname": name,
            "namespace": namespace,
            "team": team,
            "severity": severity,
            "pod": pod,
        },
        "annotations": {"summary": "summary", "description": "description"},
        "state": state,
        "activeAt": "2026-08-21T02:00:00Z",
        "value": "1",
    }
