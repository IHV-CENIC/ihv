"""Route critical alerts to immediate messages and keep warnings for the digest."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from k8s.failure_logging.k8s_failure_alert_state import record_status, resource_key
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_alert_email_bridge as bridge
from k8s.monitoring import prometheus_alert_routing as routing
from tests.k8s.test_prometheus_alert_email_bridge import _FakeStore
from tests.support.prometheus_alert_test_support import firing_alert


NAMESPACE = "nrp-thingsboard"
MIGRATED = {routing.ROUTING_STATE_KEY: {"immediate_severity": "critical"}}


def _key(name: str) -> str:
    return resource_key(NAMESPACE, prometheus_alert_contract.ALERT_RESOURCE_TYPE, name)


def _state(*names: str, **extra: object) -> dict[str, object]:
    """Return alert state that holds each named series as failing."""
    return {
        "version": 1,
        "resources": {
            _key(name): {
                "namespace": NAMESPACE,
                "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                "resource_name": name,
                "status": "failing",
            }
            for name in names
        },
        **extra,
    }


def _rule(name: str, severity: str) -> dict[str, object]:
    return {"name": name, "labels": {"severity": severity, "team": "ihv"}, "alerts": []}


def _rules_api(monkeypatch, rules: list[dict[str, object]], failures: int = 0) -> list[str]:
    """Answer scoped rule reads with fixed rule definitions after optional failures."""
    requests: list[str] = []

    def response(url, parameters, **_kwargs):
        requests.append(url)
        if not url.endswith("/rules"):
            raise AssertionError(f"unexpected Prometheus request: {url}")
        if len(requests) <= failures:
            raise OSError("rule endpoint unavailable")
        return {"status": "success", "data": {"groups": [{"rules": rules}]}}

    monkeypatch.setattr(bridge.prometheus_alert_query, "_request_json", response)
    return requests


@pytest.fixture
def harness(monkeypatch):
    """Run the bridge against fake state, a fixed alert list, and a recording sender."""
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", NAMESPACE)
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.delenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", raising=False)
    monkeypatch.delenv("PROMETHEUS_ALERT_QUERY_URLS", raising=False)
    monkeypatch.delenv("PROMETHEUS_ALERT_RULES_URLS", raising=False)
    monkeypatch.setenv("PROMETHEUS_ALERT_RULES_URL", "http://prometheus.test/rules")
    current: dict[str, object] = {"alerts": [], "store": _FakeStore(_state(**MIGRATED))}
    calls: list[dict[str, object]] = []

    def send(**values):
        """Record each accepted transition in state, as the shared sender does."""
        calls.append(values)
        store = current["store"]
        state = store.load()
        record_status(
            state,
            namespace=values.get("namespace") or NAMESPACE,
            resource_type=values["resource_type"],
            resource_name=values["resource_name"],
            status=values["status"],
            exit_code="",
            reason=values["reason"],
        )
        store.write(state)
        return 0

    monkeypatch.setattr(bridge, "_state_store", lambda: current["store"])
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: list(current["alerts"]))
    monkeypatch.setattr(bridge, "_send_transition", send)
    current["calls"] = calls
    return current


def test_only_critical_alerts_send_immediate_messages(harness) -> None:
    """Send a failing message for a critical series and nothing for a warning series."""
    critical = firing_alert("IHVWorkloadMemoryCritical", severity="critical")
    harness["alerts"] = [critical, firing_alert("IHVWorkloadMemoryWarning")]

    assert bridge.run_bridge() == 0

    assert [(c["resource_name"], c["status"]) for c in harness["calls"]] == [
        ("IHVWorkloadMemoryCritical[pod=influxdb-standby-0]", "failing")
    ]
    assert harness["calls"][0]["details"] == critical
    assert routing.IMMEDIATE_SEVERITY == "critical"


def test_alert_without_a_severity_label_is_not_immediate(harness) -> None:
    """Treat a missing severity label as a digest alert, not an immediate one."""
    alert = firing_alert("IHVWorkloadRestarted")
    del alert["labels"]["severity"]
    harness["alerts"] = [alert]

    assert bridge.run_bridge() == 0
    assert harness["calls"] == []


def test_failure_capture_still_receives_warning_alerts(harness, monkeypatch) -> None:
    """Capture every firing series whatever its severity."""
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    critical = firing_alert("IHVWorkloadMemoryCritical", severity="critical")
    warning = firing_alert("IHVWorkloadMemoryWarning")
    harness["alerts"] = [critical, warning]
    capture = Mock(return_value=(False, False))
    monkeypatch.setattr(bridge, "capture_job_failure_alerts", capture)

    assert bridge.run_bridge() == 0

    assert set(capture.call_args.args[0]) == {
        prometheus_alert_contract.alert_series_key(critical),
        prometheus_alert_contract.alert_series_key(warning),
    }


def test_downgraded_alert_keeps_its_failing_state_while_it_fires(harness) -> None:
    """Do not send a recovery for a delivered alert that fires on as a warning."""
    alert = firing_alert("IHVBatchJobDisappeared")
    name = prometheus_alert_contract.alert_resource_name(alert)
    harness["store"] = _FakeStore(_state(name, **MIGRATED))
    harness["alerts"] = [alert]

    for _ in range(4):
        assert bridge.run_bridge() == 0

    assert harness["calls"] == []
    assert _key(name) in harness["store"].state["resources"]


def test_first_run_clears_warning_states_without_recovery_messages(
    harness, monkeypatch
) -> None:
    """Clear firing, stopped, and confirming warning states once, and keep critical ones."""
    still_firing = firing_alert("IHVWorkloadMemoryWarning")
    still_firing_name = prometheus_alert_contract.alert_resource_name(still_firing)
    stopped = "IHVCronJobRunFailed[cronjob=influxdb-watchdog,runbook=ihv-monitoring]"
    confirming = "IHVPodMemoryUnderutilized[pod=map-postgis-0]"
    retired = "IHVRetiredRule[pod=map-postgis-0]"
    critical = "IHVCronJobLastSuccessStale[cronjob=influxdb-backup,runbook=ihv-monitoring]"
    harness["store"] = _FakeStore(
        _state(
            still_firing_name,
            stopped,
            confirming,
            retired,
            critical,
            prometheus_alert_recovery_candidates={_key(confirming): 2, _key(critical): 2},
        )
    )
    harness["alerts"] = [still_firing]
    _rules_api(
        monkeypatch,
        [
            _rule("IHVWorkloadMemoryWarning", "warning"),
            _rule("IHVCronJobRunFailed", "warning"),
            _rule("IHVPodMemoryUnderutilized", "warning"),
            _rule("IHVCronJobLastSuccessStale", "critical"),
        ],
    )

    assert bridge.run_bridge() == 0

    state = harness["store"].state
    assert set(state["resources"]) == {_key(critical)}
    assert state[routing.ROUTING_STATE_KEY] == {"immediate_severity": "critical"}
    assert [(c["resource_name"], c["status"]) for c in harness["calls"]] == [(critical, "ok")]
    assert "prometheus_alert_recovery_candidates" not in state
    for _ in range(4):
        assert bridge.run_bridge() == 0
    assert len(harness["calls"]) == 1


def test_failed_rule_read_defers_the_migration_and_every_recovery(
    harness, monkeypatch
) -> None:
    """Send no recovery while the bridge cannot learn a stopped series' severity."""
    stopped = "IHVCronJobRunFailed[cronjob=influxdb-watchdog,runbook=ihv-monitoring]"
    harness["store"] = _FakeStore(
        _state(stopped, prometheus_alert_recovery_candidates={_key(stopped): 2})
    )
    requests = _rules_api(monkeypatch, [_rule("IHVCronJobRunFailed", "warning")], failures=1)

    assert bridge.run_bridge() == 0
    assert harness["calls"] == []
    assert _key(stopped) in harness["store"].state["resources"]
    assert routing.ROUTING_STATE_KEY not in harness["store"].state
    assert len(requests) == 1

    assert bridge.run_bridge() == 0
    assert harness["calls"] == []
    assert harness["store"].state["resources"] == {}
    assert harness["store"].state[routing.ROUTING_STATE_KEY] == {
        "immediate_severity": "critical"
    }


def test_empty_rule_read_defers_the_migration_like_a_failed_read(harness, monkeypatch) -> None:
    """Keep a stopped critical record when the rule read returns no rules."""
    critical = "IHVCronJobLastSuccessStale[cronjob=influxdb-backup,runbook=ihv-monitoring]"
    harness["store"] = _FakeStore(_state(critical))
    requests = _rules_api(monkeypatch, [])

    assert bridge.run_bridge() == 0

    assert len(requests) == 1
    assert harness["calls"] == []
    assert _key(critical) in harness["store"].state["resources"]
    assert routing.ROUTING_STATE_KEY not in harness["store"].state


def test_migration_without_stopped_states_needs_no_rule_read(harness, monkeypatch) -> None:
    """Classify a firing series from its own labels and skip the rule read."""
    alert = firing_alert("IHVWorkloadMemoryWarning")
    harness["store"] = _FakeStore(_state(prometheus_alert_contract.alert_resource_name(alert)))
    harness["alerts"] = [alert]
    requests = _rules_api(monkeypatch, [])

    assert bridge.run_bridge() == 0

    assert requests == []
    assert harness["calls"] == []
    assert harness["store"].state["resources"] == {}


def test_query_outage_keeps_the_migration_pending(harness, monkeypatch) -> None:
    """Wait for a complete alert read before a state record is cleared."""
    stopped = "IHVCronJobRunFailed[cronjob=influxdb-watchdog,runbook=ihv-monitoring]"
    harness["store"] = _FakeStore(_state(stopped))
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "5")
    monkeypatch.setattr(
        bridge, "_fetch_alerts", Mock(side_effect=OSError("Prometheus unavailable"))
    )
    requests = _rules_api(monkeypatch, [])

    assert bridge.run_bridge() == 0

    assert requests == []
    assert _key(stopped) in harness["store"].state["resources"]
    assert routing.ROUTING_STATE_KEY not in harness["store"].state
