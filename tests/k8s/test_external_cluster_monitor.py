"""Contracts for the Mac Studio external Prometheus and Alertmanager monitor."""

from __future__ import annotations

from collections import deque
from dataclasses import replace
from pathlib import Path
import socket
from urllib.error import URLError

import pytest

from k8s.failure_logging.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    empty_state,
    record_status,
    write_state,
)
from k8s.monitoring import external_cluster_monitor as monitor

ROOT = Path(__file__).resolve().parents[2]


def _config(tmp_path: Path) -> monitor.ClusterMonitorConfig:
    """Build the monitor configuration with unreachable endpoints and test thresholds."""

    return monitor.ClusterMonitorConfig(
        prometheus_health_url="https://prometheus.example.test/-/healthy",
        prometheus_query_url="https://prometheus.example.test/api/v1/query",
        alertmanager_health_url="https://alertmanager.example.test/-/healthy",
        request_timeout_seconds=10,
        rule_evaluation_max_age_seconds=120,
        email_bridge_max_age_seconds=420,
        failure_confirmations=2,
        recovery_confirmations=3,
        state_file=tmp_path / "state.json",
    )


def test_collect_checks_covers_external_endpoints_rules_and_bridge(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Check the external Prometheus and Alertmanager endpoints, rules, and email bridge."""

    config = _config(tmp_path)
    monkeypatch.setattr(monitor, "_request_text", lambda *_args, **_kwargs: "OK")

    def scalar(_url: str, query: str, **_kwargs: float) -> float:
        if query == monitor.DEFAULT_RULE_EVALUATION_QUERY:
            return 15
        if query == monitor.DEFAULT_RULE_FAILURE_QUERY:
            return 0
        if query == monitor.DEFAULT_EMAIL_BRIDGE_AGE_QUERY:
            return 45
        raise AssertionError(query)

    monkeypatch.setattr(monitor, "_query_scalar", scalar)

    checks = monitor.collect_checks(config)

    assert [check.name for check in checks] == [
        "prometheus-health",
        "alertmanager-health",
        "ihv-rule-evaluation-freshness",
        "ihv-rule-evaluation-failures",
        "prometheus-email-bridge-freshness",
    ]
    assert all(check.ok for check in checks)


def test_email_bridge_freshness_tolerates_short_metric_scrape_gaps() -> None:
    """Read the bridge's last success over five minutes, so one missed scrape still passes."""

    assert monitor.DEFAULT_EMAIL_BRIDGE_AGE_QUERY == (
        "time() - max(max_over_time(kube_cronjob_status_last_successful_time"
        '{namespace="nrp-thingsboard",cronjob="ihv-prometheus-alert-email"}[5m]))'
    )


def test_derived_alertmanager_check_waits_for_sustained_failure(tmp_path: Path) -> None:
    """A brief derived readiness outage stays quiet while independent checks still alert."""
    config = replace(_config(tmp_path), alertmanager_health_url=None)
    failed = monitor.CheckResult("alertmanager-health", False, "unready", {})
    healthy = monitor.CheckResult("alertmanager-health", True, "ready", {})
    prometheus = monitor.CheckResult("prometheus-health", False, "down", {})

    assert monitor._confirmed_transition_checks(config, [failed, prometheus]) == []
    assert monitor._confirmed_transition_checks(config, [failed, prometheus]) == [prometheus]
    for _ in range(4):
        assert monitor._confirmed_transition_checks(config, [failed]) == []
    assert monitor._confirmed_transition_checks(config, [healthy]) == [healthy]
    for _ in range(6):
        assert monitor._confirmed_transition_checks(config, [failed]) == []
    assert monitor._confirmed_transition_checks(config, [failed]) == [failed]


def test_collect_checks_fails_closed_per_independent_observation(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Fail each observation on its own, so one timeout does not hide the others."""

    config = _config(tmp_path)

    def request(url: str, **_kwargs: float) -> str:
        if "alertmanager" in url:
            raise TimeoutError("timed out")
        return "OK"

    values = {
        monitor.DEFAULT_RULE_EVALUATION_QUERY: 121,
        monitor.DEFAULT_RULE_FAILURE_QUERY: 2,
        monitor.DEFAULT_EMAIL_BRIDGE_AGE_QUERY: 421,
    }
    monkeypatch.setattr(monitor, "_request_text", request)
    monkeypatch.setattr(
        monitor,
        "_query_scalar",
        lambda _url, query, **_kwargs: values[query],
    )

    checks = {check.name: check for check in monitor.collect_checks(config)}

    assert checks["prometheus-health"].ok
    assert not checks["alertmanager-health"].ok
    assert not checks["ihv-rule-evaluation-freshness"].ok
    assert not checks["ihv-rule-evaluation-failures"].ok
    assert not checks["prometheus-email-bridge-freshness"].ok


def test_main_withholds_unconfirmed_failure_and_returns_unhealthy(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Return unhealthy for a first failure, and hold the alert until it is confirmed."""

    config = _config(tmp_path)
    checks = [
        monitor.CheckResult("prometheus-health", True, "ok", {}),
        monitor.CheckResult("alertmanager-health", False, "down", {}),
    ]
    sent: list[monitor.CheckResult] = []
    monkeypatch.setenv("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "test-value")
    monkeypatch.setenv("ALERT_EMAIL_SUBJECT_PREFIX", "[test]")
    monkeypatch.setattr(monitor.ClusterMonitorConfig, "from_environment", lambda: config)
    monkeypatch.setattr(monitor, "collect_checks", lambda _config: checks)
    monkeypatch.setattr(
        monitor,
        "_send_check",
        lambda _config, check: sent.append(check) or 0,
    )

    assert monitor.main([]) == 1
    assert sent == [checks[0]]


def _seed_status(config: monitor.ClusterMonitorConfig, name: str, status: str) -> None:
    """Write one prior status into the monitor's state file."""

    state = empty_state()
    record_status(
        state,
        namespace="nrp-cluster",
        resource_type="external-cluster-monitor",
        resource_name=name,
        status=status,
        exit_code="0" if status == STATUS_OK else "1",
        reason="seed",
    )
    write_state(config.state_file, state)


@pytest.mark.parametrize("legacy_socket_timeout", [False, True])
def test_main_groups_query_timeouts_and_keeps_independent_failure(
    tmp_path, monkeypatch, legacy_socket_timeout
):
    """Report one transport failure and the unhealthy value from a readable query."""

    class LegacySocketTimeout(OSError):
        """Represent the distinct socket exception in Studio's Python 3.9."""

    error: type[OSError] = TimeoutError
    if legacy_socket_timeout:
        monkeypatch.setattr(socket, "timeout", LegacySocketTimeout)
        error = LegacySocketTimeout
    config = _config(tmp_path)
    monkeypatch.setattr(monitor.ClusterMonitorConfig, "from_environment", lambda: config)
    monkeypatch.setattr(monitor, "_request_text", lambda *_args, **_kwargs: "OK")

    def scalar(_url, query, **_kwargs):
        if query == monitor.DEFAULT_RULE_EVALUATION_QUERY:
            raise error("timed out")
        if query == monitor.DEFAULT_EMAIL_BRIDGE_AGE_QUERY:
            raise URLError(error("timed out"))
        assert query == monitor.DEFAULT_RULE_FAILURE_QUERY
        return 2

    failures = []
    monkeypatch.setattr(monitor, "_query_scalar", scalar)

    def send(_config, check):
        if not check.ok:
            failures.append(check)
        return 0

    monkeypatch.setattr(monitor, "_send_check", send)
    assert monitor.main([]) == 1
    assert failures == []
    assert monitor.main([]) == 1
    assert {item.name for item in failures} == {
        "prometheus-query-timeout",
        "ihv-rule-evaluation-failures",
    }
    shared = next(item for item in failures if item.name == "prometheus-query-timeout")
    assert shared.details["timed_out_checks"] == [
        "ihv-rule-evaluation-freshness",
        "prometheus-email-bridge-freshness",
    ]


def test_query_recovery_requires_usable_results_and_preserves_metric_state(
    tmp_path, monkeypatch
):
    """A query outage cannot clear a metric failure or confirm query recovery."""
    config = _config(tmp_path)
    _seed_status(config, "prometheus-query-timeout", STATUS_FAILING)
    state = monitor.load_state(config.state_file)
    metric = "prometheus-email-bridge-freshness"
    record_status(
        state,
        namespace="nrp-cluster",
        resource_type="external-cluster-monitor",
        resource_name=metric,
        status=STATUS_FAILING,
        exit_code="1",
        reason="stale",
    )
    write_state(config.state_file, state)
    monkeypatch.setattr(monitor.ClusterMonitorConfig, "from_environment", lambda: config)
    monkeypatch.setattr(monitor, "_request_text", lambda *_args, **_kwargs: "OK")
    observed = deque([TimeoutError("timed out"), ValueError("missing sample")])

    def scalar(_url, query, **_kwargs):
        if query == monitor.DEFAULT_EMAIL_BRIDGE_AGE_QUERY and observed:
            raise observed.popleft()
        return 0

    delivered = []

    def send(_config, check):
        delivered.append((check.name, check.ok))
        return 0

    monkeypatch.setattr(monitor, "_query_scalar", scalar)
    monkeypatch.setattr(monitor, "_send_check", send)
    assert monitor.main([]) == 1
    assert (metric, False) not in delivered
    assert monitor.main([]) == 1
    assert (metric, False) in delivered
    assert ("prometheus-query-timeout", True) not in delivered
    assert (metric, True) not in delivered
    assert monitor.main([]) == 0
    assert monitor.main([]) == 0
    assert (metric, True) not in delivered
    assert ("prometheus-query-timeout", True) not in delivered
    assert monitor.main([]) == 0
    assert (metric, True) in delivered
    assert ("prometheus-query-timeout", True) in delivered


def test_transition_confirmation_debounces_failure_and_recovery(tmp_path: Path) -> None:
    """Confirm a failure twice and a recovery three times before it sends either."""

    config = _config(tmp_path)
    name = "prometheus-email-bridge-freshness"
    healthy = monitor.CheckResult(name, True, "healthy", {})
    failing = monitor.CheckResult(name, False, "stale", {})
    _seed_status(config, name, STATUS_OK)

    assert monitor._confirmed_transition_checks(config, [failing]) == []
    assert monitor._confirmed_transition_checks(config, [failing]) == [failing]

    _seed_status(config, name, STATUS_FAILING)
    assert monitor._confirmed_transition_checks(config, [healthy]) == []
    assert monitor._confirmed_transition_checks(config, [healthy]) == []
    assert monitor._confirmed_transition_checks(config, [healthy]) == [healthy]


def test_transition_confirmation_resets_when_observation_reappears(tmp_path: Path) -> None:
    """Reset the pending count when the observation flips back before confirmation."""

    config = _config(tmp_path)
    name = "prometheus-email-bridge-freshness"
    healthy = monitor.CheckResult(name, True, "healthy", {})
    failing = monitor.CheckResult(name, False, "stale", {})
    _seed_status(config, name, STATUS_OK)

    assert monitor._confirmed_transition_checks(config, [failing]) == []
    assert monitor._confirmed_transition_checks(config, [healthy]) == [healthy]
    assert monitor._confirmed_transition_checks(config, [failing]) == []


def test_launchagent_and_deployer_use_minute_level_external_owner() -> None:
    """Run the monitor every minute from the external host with its own audit token."""

    plist = (ROOT / "k8s/monitoring/com.ihv.external-cluster-monitor.plist").read_text(
        encoding="utf-8"
    )
    runner = (ROOT / "k8s/monitoring/run_external_cluster_monitor.sh").read_text(
        encoding="utf-8"
    )
    deployer = (ROOT / "k8s/monitoring/deploy_external_cluster_monitor.sh").read_text(
        encoding="utf-8"
    )
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    assert "com.ihv.external-cluster-monitor" in plist
    assert "<integer>60</integer>" in plist
    assert "k8s.monitoring.external_cluster_monitor" in runner
    assert "IHV_EXTERNAL_MONITOR_SSH_HOST:-ihv-mac-studio}" in deployer
    assert "ihv-mac-studio.local" not in deployer
    assert "ihv-prometheus-email-smtp" in deployer
    assert "ihv-chirpstack-archive-deadman-token" in deployer
    assert '"FAILURE_ALERT_AUDIT_REQUIRED": "1"' in deployer
    assert '"FAILURE_ALERT_AUDIT_TOKEN"' in deployer
    assert (
        "https://map-ihv-cenic.nrp-nautilus.io/alert-delivery-audit?event=alert_delivery"
        in deployer
    )
    assert '"FAILURE_ALERT_NOTIFICATIONS_ENABLED": "1"' in deployer
    assert '"IHV_EXTERNAL_FAILURE_CONFIRMATIONS": "2"' in deployer
    assert '"IHV_EXTERNAL_RECOVERY_CONFIRMATIONS": "3"' in deployer
    assert '"IHV_EXTERNAL_EMAIL_BRIDGE_MAX_AGE_SECONDS": "420"' in deployer
    assert "ihv-external-cluster-monitor-deploy:" in makefile
