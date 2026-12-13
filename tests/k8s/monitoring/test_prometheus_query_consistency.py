"""Keep logical alert identity stable across complete Thanos query responses."""

from __future__ import annotations

import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from common.io import prometheus
from k8s.monitoring import external_cluster_monitor as external
from k8s.monitoring import prometheus_alert_contract as contract
from k8s.monitoring import prometheus_alert_query as query
from k8s.monitoring.prometheus_alert_scope import AlertScope
from tests.support.prometheus_alert_test_support import firing_alert


def test_query_replica_labels_do_not_rearm_an_existing_alert() -> None:
    """Retain an alert's existing identity when query transport adds replica labels."""
    alert = firing_alert("IHVCronJobRunFailed")
    expected = contract.alert_series_key(alert)
    labels = alert["labels"]
    assert isinstance(labels, dict)
    for replica in ("prometheus-k8s-0", "prometheus-k8s-1"):
        labels.update(prometheus="monitoring/k8s", prometheus_replica=replica)
        assert contract.alert_series_key(alert) == expected


def test_alert_transport_requires_complete_query_responses(monkeypatch) -> None:
    """Reject a successful partial response rather than clearing unseen alerts."""
    requests = []

    def response(request, **_kwargs):
        requests.append(request)
        return io.BytesIO(
            json.dumps(
                {"status": "success", "warnings": ["store unavailable"], "data": {}}
            ).encode()
        )

    monkeypatch.setattr(prometheus.urllib.request, "urlopen", response)
    with pytest.raises(ValueError, match="partial"):
        query.request_json("https://thanos.example.test/api/v1/query", [], timeout_seconds=10)
    assert parse_qs(urlsplit(requests[0].full_url).query)["partial_response"] == ["false"]


def test_external_monitor_rejects_partial_scalar_responses(monkeypatch) -> None:
    """Keep an incomplete monitoring response unhealthy even when its scalar passes."""
    requests = []

    def response(request, **_kwargs):
        requests.append(request)
        return io.BytesIO(
            json.dumps(
                {
                    "status": "success",
                    "warnings": ["store unavailable"],
                    "data": {"resultType": "vector", "result": [{"value": [1, "0"]}]},
                }
            ).encode()
        )

    monkeypatch.setattr(prometheus.urllib.request, "urlopen", response)
    with pytest.raises(ValueError, match="partial"):
        external._query_scalar(
            "https://thanos.example.test/api/v1/query", "up", timeout_seconds=10
        )
    assert parse_qs(urlsplit(requests[0].full_url).query)["partial_response"] == ["false"]


def _replica_environment(monkeypatch) -> None:
    """Configure two explicit replica query and rule pairs for transport controls."""
    monkeypatch.setenv(
        "PROMETHEUS_ALERT_QUERY_URLS", "http://replica-0/query,http://replica-1/query"
    )
    monkeypatch.setenv(
        "PROMETHEUS_ALERT_RULES_URLS", "http://replica-0/rules,http://replica-1/rules"
    )
    monkeypatch.setenv("PROMETHEUS_ALERT_FETCH_ATTEMPTS", "1")


def test_replica_query_keeps_failures_reported_by_either_backend(monkeypatch) -> None:
    """Keep a union of firing identities while deduplicating a shared series."""
    _replica_environment(monkeypatch)
    common = firing_alert("IHVCommon")
    only_zero = firing_alert("IHVOnlyZero")
    only_one = firing_alert("IHVOnlyOne")

    def response(url, parameters, **_kwargs):
        alerts = [common, only_zero if "replica-0" in url else only_one]
        if url.endswith("rules"):
            return {"status": "success", "data": {"groups": [{"rules": [{"alerts": alerts}]}]}}
        result = [
            {"metric": {**a["labels"], "alertstate": "firing"}, "value": [1, "1"]}
            for a in alerts
        ]
        return {"status": "success", "data": {"resultType": "vector", "result": result}}

    monkeypatch.setattr(query, "request_json", response)
    alerts = query.fetch_firing_alerts(scope=AlertScope())
    assert {a["labels"]["alertname"] for a in alerts} == {
        "IHVCommon",
        "IHVOnlyZero",
        "IHVOnlyOne",
    }
    assert len(alerts) == 3


def test_one_failed_replica_does_not_become_an_empty_success(monkeypatch) -> None:
    """Retain outage handling when one replica fails instead of clearing its alerts."""
    _replica_environment(monkeypatch)

    def response(settings):
        if "replica-1" in settings.query_url:
            raise OSError("replica unavailable")
        return []

    monkeypatch.setattr(query, "_query_firing_alerts", response)
    with pytest.raises(RuntimeError, match="replica unavailable"):
        query.fetch_firing_alerts(scope=AlertScope())


def test_incomplete_reads_retain_available_alerts_across_retries(monkeypatch) -> None:
    """Keep positive observations while reporting the overall outage."""
    _replica_environment(monkeypatch)
    monkeypatch.setenv("PROMETHEUS_ALERT_FETCH_ATTEMPTS", "2")
    monkeypatch.setenv("PROMETHEUS_ALERT_RETRY_DELAY_SECONDS", "0")
    alert = firing_alert("IHVAvailable")
    available_reads = iter(([alert], []))

    def response(settings):
        if "replica-0" in settings.query_url:
            raise OSError("replica unavailable")
        return next(available_reads)

    monkeypatch.setattr(query, "_query_firing_alerts", response)
    monkeypatch.setattr(query, "_scoped_rule_alerts", lambda settings: [])

    with pytest.raises(RuntimeError, match="replica unavailable") as failure:
        query.fetch_firing_alerts(scope=AlertScope())

    assert getattr(failure.value, "alerts", None) == [alert]


def test_completed_retry_retains_only_terminal_observations(monkeypatch) -> None:
    """Keep terminal candidates seen before the complete snapshot for confirmation."""
    _replica_environment(monkeypatch)
    monkeypatch.setenv("PROMETHEUS_ALERT_FETCH_ATTEMPTS", "2")
    monkeypatch.setenv("PROMETHEUS_ALERT_RETRY_DELAY_SECONDS", "0")
    terminal = firing_alert("IHVBatchJobFailed")
    available_reads = iter(([terminal, firing_alert("IHVMemoryWarning")], []))
    unavailable_reads = iter((OSError("replica unavailable"), None))

    def response(settings):
        if "replica-0" in settings.query_url:
            error = next(unavailable_reads)
            if error is not None:
                raise error
            return []
        return next(available_reads)

    monkeypatch.setattr(query, "_query_firing_alerts", response)
    monkeypatch.setattr(query, "_scoped_rule_alerts", lambda settings: [])

    assert query.fetch_firing_alerts(scope=AlertScope()) == [terminal]


@pytest.mark.parametrize("state", ["firing", "pending", "unavailable", "inactive"])
def test_recovery_requires_every_replica_to_clear_the_identity(monkeypatch, state) -> None:
    """Block recovery while either replica is active or its rule read fails."""
    _replica_environment(monkeypatch)
    alert = firing_alert("IHVCommon", state=state)
    identity = contract.alert_series_key(alert)

    def rules(settings):
        if "replica-1" not in settings.rules_url:
            return []
        if state == "unavailable":
            raise OSError("replica rule read unavailable")
        return [alert]

    monkeypatch.setattr(query, "_scoped_rule_alerts", rules)
    if state == "unavailable":
        with pytest.raises(OSError, match="rule read unavailable"):
            query.confirm_resolved_alerts({identity}, scope=AlertScope())
    else:
        actual = query.confirm_resolved_alerts({identity}, scope=AlertScope())
        assert actual == ({identity} if state == "inactive" else set())
