"""Contracts for the scoped Prometheus firing-alert query."""

from __future__ import annotations

import pytest

from k8s.monitoring import prometheus_alert_query
from k8s.monitoring.prometheus_alert_scope import AlertScope
from tests.support.prometheus_alert_test_support import firing_alert


def test_alert_scope_keeps_blank_default_and_stable_deduplication(monkeypatch) -> None:
    """Read one scope with defaults, an ordered de-duplicated namespace list, and a check.

    A setting that names no namespace gives an empty list. The scope check and the query
    settings both reject that scope.
    """

    for name in ("NAMESPACE", "TEAM", "STATE_OWNER"):
        monkeypatch.delenv(f"PROMETHEUS_ALERT_{name}", raising=False)
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", "   ")
    assert AlertScope.from_environment() == AlertScope(
        namespace="nrp-thingsboard",
        namespaces=("nrp-thingsboard",),
        team="ihv",
        bridge_cronjob="ihv-prometheus-alert-email",
    )

    monkeypatch.setenv(
        "PROMETHEUS_ALERT_NAMESPACES",
        " ihv-cenic, nrp-thingsboard,ihv-cenic ",
    )
    assert AlertScope.from_environment().namespaces == ("ihv-cenic", "nrp-thingsboard")

    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", " , ")
    empty = AlertScope.from_environment()
    assert empty.namespaces == ()
    with pytest.raises(ValueError, match="at least one namespace"):
        empty.require_namespaces()
    with pytest.raises(ValueError, match="at least one namespace"):
        prometheus_alert_query.PrometheusAlertQuerySettings.from_environment(empty)


def test_scoped_query_fetches_only_firing_series_and_preserves_rule_annotations(
    monkeypatch,
) -> None:
    """Ask Prometheus for owned firing series only, then keep each rule's annotations."""

    calls: list[tuple[str, list[tuple[str, str]], float]] = []

    def fake_request(
        url: str,
        parameters: list[tuple[str, str]],
        *,
        timeout_seconds: float,
    ) -> dict[str, object]:
        """Return staged Prometheus query and rule responses, and record each call."""

        calls.append((url, parameters, timeout_seconds))
        if url.endswith("/query"):
            return {
                "status": "success",
                "data": {
                    "resultType": "vector",
                    "result": [
                        {
                            "metric": {
                                "__name__": "ALERTS",
                                "alertname": "IHVWorkloadMemoryWarning",
                                "alertstate": "firing",
                                "namespace": "nrp-thingsboard",
                                "team": "ihv",
                                "severity": "warning",
                                "pod": "influxdb-standby-0",
                            },
                            "value": [1_777_000_000, "1"],
                        }
                    ],
                },
            }
        return {
            "status": "success",
            "data": {
                "groups": [
                    {
                        "rules": [
                            {
                                "alerts": [firing_alert("IHVWorkloadMemoryWarning")],
                            }
                        ]
                    }
                ]
            },
        }

    monkeypatch.setattr(prometheus_alert_query, "request_json", fake_request)

    alerts = prometheus_alert_query.fetch_firing_alerts(
        scope=AlertScope(),
    )

    assert alerts == [firing_alert("IHVWorkloadMemoryWarning")]
    query_parameters = dict(calls[0][1])
    assert query_parameters["query"] == (
        'ALERTS{alertstate="firing",namespace="nrp-thingsboard",team="ihv",'
        'alertname=~"IHV.+",'
        'cronjob!="ihv-prometheus-alert-email"}'
    )
    assert calls[1][1] == [
        ("type", "alert"),
        ("match[]", '{team="ihv"}'),
    ]
    assert calls[0][2] == 10


def test_scoped_query_retries_transport_failures(monkeypatch) -> None:
    """Retry a failed query up to the configured attempt count before it gives up."""

    attempts = 0
    delays: list[float] = []

    def fake_fetch_once(
        settings: prometheus_alert_query.PrometheusAlertQuerySettings,
    ) -> list[dict[str, object]]:
        """Fail the first two query attempts, then return an empty alert list."""

        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise OSError("temporary query failure")
        return []

    monkeypatch.setenv("PROMETHEUS_ALERT_FETCH_ATTEMPTS", "3")
    monkeypatch.setenv("PROMETHEUS_ALERT_RETRY_DELAY_SECONDS", "0.25")
    monkeypatch.setattr(prometheus_alert_query, "_fetch_once", fake_fetch_once)
    monkeypatch.setattr(prometheus_alert_query.time, "sleep", delays.append)

    assert (
        prometheus_alert_query.fetch_firing_alerts(
            scope=AlertScope(),
        )
        == []
    )
    assert attempts == 3
    assert delays == [0.25, 0.25]
