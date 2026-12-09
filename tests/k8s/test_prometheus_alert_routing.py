"""Route critical alerts to immediate messages and keep warnings for the digest."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from k8s.failure_logging.k8s_failure_alert_state import record_status, resource_key
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_alert_email_bridge as bridge
from tests.support.prometheus_alert_test_support import FakeAlertStateStore, firing_alert


NAMESPACE = "nrp-thingsboard"


def _key(name: str) -> str:
    return resource_key(NAMESPACE, prometheus_alert_contract.ALERT_RESOURCE_TYPE, name)


def _state(*names: str) -> dict[str, object]:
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
    }


@pytest.fixture
def harness(monkeypatch):
    """Run the bridge against fake state, a fixed alert list, and a recording sender."""
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", NAMESPACE)
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.delenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", raising=False)
    monkeypatch.delenv("PROMETHEUS_ALERT_QUERY_URLS", raising=False)
    monkeypatch.delenv("PROMETHEUS_ALERT_RULES_URLS", raising=False)
    monkeypatch.setenv("PROMETHEUS_ALERT_QUERY_URL", "http://prometheus.test/query")
    monkeypatch.setenv("PROMETHEUS_ALERT_RULES_URL", "http://prometheus.test/rules")
    current: dict[str, object] = {"alerts": [], "store": FakeAlertStateStore(_state())}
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

    monkeypatch.setattr(bridge, "_state_store", lambda scope: current["store"])
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda scope: list(current["alerts"]))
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
    assert prometheus_alert_contract.IMMEDIATE_SEVERITY == "critical"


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
    harness["store"] = FakeAlertStateStore(_state(name))
    harness["alerts"] = [alert]

    for _ in range(4):
        assert bridge.run_bridge() == 0

    assert harness["calls"] == []
    assert _key(name) in harness["store"].state["resources"]
