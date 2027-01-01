"""Contracts for the Mac Studio external Prometheus and Alertmanager monitor."""

from __future__ import annotations

from collections import deque
from dataclasses import replace
from pathlib import Path
from urllib.error import URLError


from k8s.alerting.state import (
    STATUS_FAILING,
    STATUS_OK,
    empty_state,
    record_status,
    write_state,
)
from k8s.monitoring import external_cluster_monitor as monitor
from tests.support.remote_mac_deploy_support import (
    TOKEN,
    environment_lines,
    remote_argv,
    run_deployer,
    synced_paths,
    write_alert_secrets,
    write_secret,
)

ROOT = Path(__file__).resolve().parents[3]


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


def _gap_scalar(values: dict[str, float]):
    """Answer known queries, and raise the missing-sample error for every other query."""

    def scalar(_url: str, query: str, **_kwargs: float) -> float:
        if query in values:
            return values[query]
        raise ValueError("Prometheus query did not return exactly one scalar sample")

    return scalar


def test_bridge_freshness_is_unobserved_in_a_kube_state_metrics_gap(
    tmp_path: Path, monkeypatch
) -> None:
    """Keep the bridge state while kube-state-metrics is silent, as on January 1, 2027."""

    config = _config(tmp_path)
    monkeypatch.setattr(monitor, "_request_text", lambda *_args, **_kwargs: "OK")
    values = {monitor.DEFAULT_RULE_EVALUATION_QUERY: 15, monitor.DEFAULT_RULE_FAILURE_QUERY: 0}
    monkeypatch.setattr(monitor, "_query_scalar", _gap_scalar(values))

    checks = {check.name: check for check in monitor.collect_checks(config)}

    bridge = checks["prometheus-email-bridge-freshness"]
    assert bridge.ok and bridge.details["unobserved"] is True
    names = [check.name for check in monitor._notification_checks(list(checks.values()))]
    assert "prometheus-email-bridge-freshness" not in names


def test_bridge_freshness_fails_when_only_the_bridge_series_is_missing(
    tmp_path: Path, monkeypatch
) -> None:
    """Fail closed when kube-state-metrics answers but the bridge CronJob has no series."""

    config = _config(tmp_path)
    monkeypatch.setattr(monitor, "_request_text", lambda *_args, **_kwargs: "OK")
    values = {
        monitor.DEFAULT_RULE_EVALUATION_QUERY: 15,
        monitor.DEFAULT_RULE_FAILURE_QUERY: 0,
        monitor.DEFAULT_KUBE_STATE_PRESENCE_QUERY: 40,
    }
    monkeypatch.setattr(monitor, "_query_scalar", _gap_scalar(values))

    checks = {check.name: check for check in monitor.collect_checks(config)}

    bridge = checks["prometheus-email-bridge-freshness"]
    assert not bridge.ok and bridge.details["error_type"] == "ValueError"


def test_alertmanager_readiness_uses_scrapes_alone_in_a_kube_state_metrics_gap(
    tmp_path: Path, monkeypatch
) -> None:
    """Judge fresh process scrapes alone while the readiness series are missing."""

    config = replace(_config(tmp_path), alertmanager_health_url=None)
    full = monitor._alertmanager_readiness_query(config)
    scrapes = monitor._alertmanager_readiness_query(config, readiness=False)
    assert "kube_pod_status_ready" in full and "kube_pod_status_ready" not in scrapes

    monkeypatch.setattr(monitor, "_query_scalar", _gap_scalar({full: 0, scrapes: 1}))
    ok, summary, details = monitor._alertmanager_readiness_check(config)
    assert ok and details["readiness_observed"] is False and "unobserved" in summary

    monkeypatch.setattr(monitor, "_query_scalar", _gap_scalar({full: 0, scrapes: 0}))
    assert not monitor._alertmanager_readiness_check(config)[0]


def test_alertmanager_readiness_fails_when_kube_state_metrics_answers(
    tmp_path: Path, monkeypatch
) -> None:
    """Keep the full readiness check while kube-state-metrics reports the namespace."""

    config = replace(_config(tmp_path), alertmanager_health_url=None)
    full = monitor._alertmanager_readiness_query(config)
    values = {full: 0, monitor.DEFAULT_KUBE_STATE_PRESENCE_QUERY: 40}
    monkeypatch.setattr(monitor, "_query_scalar", _gap_scalar(values))

    ok, _summary, details = monitor._alertmanager_readiness_check(config)
    assert not ok and details["readiness_observed"] is True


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


def test_main_groups_query_timeouts_and_keeps_independent_failure(tmp_path, monkeypatch):
    """Report one transport failure and the unhealthy value from a readable query."""

    error = TimeoutError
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


def test_launchagent_and_runner_use_minute_level_external_owner() -> None:
    """Run the monitor every minute from the external host through a Makefile target."""

    plist = (ROOT / "k8s/monitoring/com.ihv.external-cluster-monitor.plist").read_text(
        encoding="utf-8"
    )
    runner = (ROOT / "k8s/monitoring/run_external_cluster_monitor.sh").read_text(
        encoding="utf-8"
    )
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    assert "com.ihv.external-cluster-monitor" in plist
    assert "<integer>60</integer>" in plist
    assert "k8s.monitoring.external_cluster_monitor" in runner
    assert "ihv-external-cluster-monitor-deploy:" in makefile


def test_deployer_installs_monitor_with_its_own_audit_token(tmp_path: Path) -> None:
    """Send the monitor env with recovery mail on, install the agent, then validate mail."""

    write_alert_secrets(
        tmp_path,
        "nrp-thingsboard/ihv-prometheus-email-smtp",
        "nrp-thingsboard/ihv-chirpstack-archive-deadman-token",
    )

    result, calls = run_deployer(
        "k8s/monitoring/deploy_external_cluster_monitor.sh",
        tmp_path,
        environment={
            "IHV_EXTERNAL_MONITOR_VALIDATE_EMAIL": "true",
            "IHV_EXTERNAL_MONITOR_SSH_BIND_ADDRESS": "192.0.2.7",
        },
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.endswith("monitor deployed on the Mac Studio.\n")
    assert [call.tool for call in calls] == [
        "kubectl",
        "kubectl",
        "ssh",
        "rsync",
        "ssh",
        "ssh",
    ]
    _, _, _, rsync, install, validate = calls
    assert install.argv[-2] == validate.argv[-2] == "ihv@ihv-mac-studio"
    assert "BindAddress=192.0.2.7" in install.argv
    assert "'BindAddress=192.0.2.7'" in rsync.argv[rsync.argv.index("-e") + 1]
    assert synced_paths(rsync)[:3] == [
        "k8s/monitoring/external_cluster_monitor.py",
        "k8s/monitoring/run_external_cluster_monitor.sh",
        "k8s/monitoring/com.ihv.external-cluster-monitor.plist",
    ]
    bundle = "/Users/ihv/.local/share/ihv/external-cluster-monitor/repo"
    assert remote_argv(install) == [
        "/bin/sh",
        f"{bundle}/k8s/failure_logging/install_launchagent.sh",
        "/Users/ihv/.config/ihv/external-cluster-monitor.env",
        f"{bundle}/k8s/monitoring/run_external_cluster_monitor.sh",
        "/Users/ihv/Library/Scripts/ihv/run-external-cluster-monitor.sh",
        f"{bundle}/k8s/monitoring/com.ihv.external-cluster-monitor.plist",
    ]
    assert remote_argv(validate) == [
        "/Users/ihv/Library/Scripts/ihv/run-external-cluster-monitor.sh",
        "--validate-alert-delivery",
    ]
    environment = environment_lines(install.stdin)
    assert environment["SMTP_HOST"] == "smtp_host-value"
    assert environment["FAILURE_ALERT_AUDIT_TOKEN"] == TOKEN
    assert environment["FAILURE_ALERT_AUDIT_REQUIRED"] == "1"
    assert environment["FAILURE_ALERT_AUDIT_URL"] == (
        "https://map-ihv-cenic.nrp-nautilus.io/alert-delivery-audit?event=alert_delivery"
    )
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] == "1"
    assert environment["SEND_RECOVERY_ALERTS"] == "1"
    assert environment["IHV_EXTERNAL_FAILURE_CONFIRMATIONS"] == "2"
    assert environment["IHV_EXTERNAL_RECOVERY_CONFIRMATIONS"] == "3"
    assert environment["IHV_EXTERNAL_EMAIL_BRIDGE_MAX_AGE_SECONDS"] == "420"


def test_deployer_stops_before_remote_changes_when_a_secret_is_incomplete(
    tmp_path: Path,
) -> None:
    """Leave the Mac untouched when the SMTP Secret lacks a required key."""

    write_alert_secrets(
        tmp_path,
        "nrp-thingsboard/ihv-prometheus-email-smtp",
        "nrp-thingsboard/ihv-chirpstack-archive-deadman-token",
    )
    write_secret(tmp_path, "nrp-thingsboard/ihv-prometheus-email-smtp", {"SMTP_HOST": "h"})

    result, calls = run_deployer("k8s/monitoring/deploy_external_cluster_monitor.sh", tmp_path)

    assert result.returncode != 0
    assert "ihv-prometheus-email-smtp is missing required keys: SMTP_PORT" in result.stderr
    assert {call.tool for call in calls} == {"kubectl"}
