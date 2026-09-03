"""Contracts for the Mac Studio external Prometheus and Alertmanager monitor."""

from __future__ import annotations

from pathlib import Path

from scripts.k8s_failure_alert_state import (
    STATUS_FAILING,
    STATUS_OK,
    empty_state,
    record_status,
    write_state,
)
from scripts import external_cluster_monitor as monitor


ROOT = Path(__file__).resolve().parents[1]


def _config(tmp_path: Path) -> monitor.ClusterMonitorConfig:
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
    assert monitor.DEFAULT_EMAIL_BRIDGE_AGE_QUERY == (
        "time() - max(max_over_time(kube_cronjob_status_last_successful_time"
        '{namespace="nrp-thingsboard",cronjob="ihv-prometheus-alert-email"}[5m]))'
    )


def test_collect_checks_fails_closed_per_independent_observation(
    tmp_path: Path,
    monkeypatch,
) -> None:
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


def test_delivery_validation_delegates_the_labeled_pair(monkeypatch) -> None:
    """Retain the external monitor's identity and JSON diagnostics at the shared boundary."""

    captured: dict[str, object] = {}

    def capture_pair(failure, recovery, **details) -> int:
        captured.update(failure=failure, recovery=recovery, details=details)
        return 6

    monkeypatch.setattr(monitor, "_send_delivery_validation_pair", capture_pair)

    assert monitor._validate_delivery() == 6
    failure = captured["failure"]
    recovery = captured["recovery"]
    assert isinstance(failure, monitor.AlertTransition)
    assert isinstance(recovery, monitor.AlertTransition)
    assert (failure.status, recovery.status) == (STATUS_FAILING, STATUS_OK)
    assert failure.resource_type == "external-cluster-monitor"
    assert failure.resource_name == recovery.resource_name == "alert-delivery-validation"
    assert captured["details"] == {
        "failure_details": {
            "name": "alert-delivery-validation",
            "ok": False,
            "summary": "intentional external cluster-monitor failure validation",
            "details": {"synthetic": True},
        },
        "recovery_details": {
            "name": "alert-delivery-validation",
            "ok": True,
            "summary": "intentional external cluster-monitor recovery validation",
            "details": {"synthetic": True},
        },
    }


def test_main_withholds_unconfirmed_failure_and_returns_unhealthy(
    tmp_path: Path,
    monkeypatch,
) -> None:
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


def test_transition_confirmation_debounces_failure_and_recovery(tmp_path: Path) -> None:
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
    config = _config(tmp_path)
    name = "prometheus-email-bridge-freshness"
    healthy = monitor.CheckResult(name, True, "healthy", {})
    failing = monitor.CheckResult(name, False, "stale", {})
    _seed_status(config, name, STATUS_OK)

    assert monitor._confirmed_transition_checks(config, [failing]) == []
    assert monitor._confirmed_transition_checks(config, [healthy]) == [healthy]
    assert monitor._confirmed_transition_checks(config, [failing]) == []


def test_launchagent_and_deployer_use_minute_level_external_owner() -> None:
    plist = (ROOT / "dashboard/monitoring/com.ihv.external-cluster-monitor.plist").read_text(
        encoding="utf-8"
    )
    runner = (ROOT / "dashboard/monitoring/run_external_cluster_monitor.sh").read_text(
        encoding="utf-8"
    )
    deployer = (ROOT / "dashboard/monitoring/deploy_external_cluster_monitor.sh").read_text(
        encoding="utf-8"
    )
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    assert "com.ihv.external-cluster-monitor" in plist
    assert "<integer>60</integer>" in plist
    assert "scripts.external_cluster_monitor" in runner
    assert "ihv-mac-studio.localdomain" in deployer
    assert "ihv-mac-studio.local" in deployer
    assert "ihv-prometheus-email-smtp" in deployer
    assert "ihv-chirpstack-archive-deadman-token" in deployer
    assert '"FAILURE_ALERT_AUDIT_REQUIRED": "1"' in deployer
    assert '"FAILURE_ALERT_AUDIT_TOKEN"' in deployer
    assert "event=alert_delivery" in deployer
    assert '"FAILURE_ALERT_NOTIFICATIONS_ENABLED": "1"' in deployer
    assert '"IHV_EXTERNAL_FAILURE_CONFIRMATIONS": "2"' in deployer
    assert '"IHV_EXTERNAL_RECOVERY_CONFIRMATIONS": "3"' in deployer
    assert '"IHV_EXTERNAL_EMAIL_BRIDGE_MAX_AGE_SECONDS": "420"' in deployer
    assert "ihv-external-cluster-monitor-deploy:" in makefile
