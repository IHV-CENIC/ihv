"""Contracts for repository-wide Prometheus CronJob and storage monitoring."""

from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "dashboard/monitoring/ihv-cronjob-alerts.yaml"
COVERAGE = ROOT / "dashboard/monitoring/MONITOR_COVERAGE.md"
RECONCILER = ROOT / "dashboard/monitoring/reconcile_thingsboard_influxdb_alerts.sh"

EXPECTED_CRONJOBS = {
    "cephfs-webdav-restart",
    "cvat-import-worker-autoscaler",
    "dagster-webdav-restart",
    "ihv-cephfs-free-space-health",
    "ihv-chirpstack-archive-deadman",
    "ihv-mcp-restart",
    "ihv-prometheus-alert-email",
    "ihv-purpleair-sync",
    "ihv-reference-ingest-nightly",
    "ihv-s3-to-cephfs-nightly",
    "ihv-sort-unsorted-nightly",
    "ihv-weather-gov-observation-sync",
    "influxdb-backup",
    "influxdb-metadata-snapshot",
    "influxdb-restore-drill",
    "ihv-cluster-node-review",
    "influxdb-standby-reconcile",
    "influxdb-watchdog",
    "jhub-hub-restart",
    "jhub-proxy-restart",
    "map-dagster-restart",
    "map-dagster-run-pod-health",
    "map-postgis-restart",
    "map-stac-api-restart",
    "qdrant-restart",
    "thingsboard-native-postgres-backup",
}


def _rule() -> dict[str, object]:
    """Load the checked-in PrometheusRule manifest."""

    payload = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    assert payload["kind"] == "PrometheusRule"
    return payload


def _alert_rules() -> list[dict[str, object]]:
    """Return every alert rule in the manifest, across all groups."""

    return [
        rule
        for group in _rule()["spec"]["groups"]
        for rule in group["rules"]
        if "alert" in rule
    ]


def test_cronjob_rule_is_selected_and_reconciled() -> None:
    """Label the PrometheusRule so the operator selects it, and reconcile it by name."""

    payload = _rule()
    assert payload["metadata"] == {
        "name": "ihv-cronjob-reliability",
        "namespace": "nrp-thingsboard",
        "labels": {
            "app.kubernetes.io/part-of": "ihv-observability",
            "prometheus": "k8s",
            "role": "alert-rules",
        },
    }
    reconciler = RECONCILER.read_text(encoding="utf-8")
    assert "ihv-cronjob-alerts.yaml" in reconciler
    assert "prometheusrule/ihv-cronjob-reliability" in reconciler


def test_every_alert_has_owned_routing_and_runbook_labels() -> None:
    """Give every alert the IHV team, a severity, a runbook, and a namespace."""

    for rule in _alert_rules():
        labels = rule["labels"]
        assert labels["team"] == "ihv"
        assert labels["severity"] in {"warning", "critical"}
        assert labels["runbook"] == "ihv-monitoring"
        assert "namespace" in labels or "namespace" in rule["expr"]
        assert rule["annotations"]["summary"]
        assert rule["annotations"]["description"]


def test_rule_inventory_covers_every_live_ihv_cronjob() -> None:
    """Cover every live IHV CronJob in both the rule manifest and the coverage document."""

    source = MANIFEST.read_text(encoding="utf-8")
    coverage = COVERAGE.read_text(encoding="utf-8")
    for cronjob in EXPECTED_CRONJOBS:
        assert cronjob in source
        assert f"`{cronjob}`" in coverage


def test_bridge_and_deadman_freshness_are_independent_critical_rules() -> None:
    """Alert on a missing bridge or deadman metric as two independent critical rules."""

    alerts = {rule["alert"]: rule for rule in _alert_rules()}
    for name in ("IHVChirpStackArchiveDeadmanStale", "IHVPrometheusAlertEmailStale"):
        assert alerts[name]["labels"]["severity"] == "critical"
        assert "absent(ihv:cronjob_last_success_time_seconds:max" in alerts[name]["expr"]
    assert "> 180" in alerts["IHVChirpStackArchiveDeadmanStale"]["expr"]
    assert "> 420" in alerts["IHVPrometheusAlertEmailStale"]["expr"]


def test_run_failure_deadline_and_cephfs_metrics_close_legacy_blind_spots() -> None:
    """Record last success, success age, and last failure, so a stalled run is visible."""

    alerts = {rule["alert"]: rule for rule in _alert_rules()}
    recording_rules = {
        rule["record"]: rule
        for group in _rule()["spec"]["groups"]
        for rule in group["rules"]
        if "record" in rule
    }
    last_success = recording_rules["ihv:cronjob_last_success_time_seconds:max"]
    assert "max_over_time(" in last_success["expr"]
    assert "kube_cronjob_status_last_successful_time" in last_success["expr"]
    assert "[5m]" in last_success["expr"]
    assert (
        recording_rules["ihv:cronjob_last_success_age_seconds:max"]["expr"].strip()
        == "time() - ihv:cronjob_last_success_time_seconds:max"
    )
    last_failure = recording_rules["ihv:cronjob_last_failed_start_time_seconds:max"]
    assert (
        'kube_job_failed{namespace=~"(ihv-cenic|nrp-thingsboard)", condition="true"}'
        in last_failure["expr"]
    )
    assert "kube_job_status_failed" not in last_failure["expr"]
    assert "kube_job_status_active" not in last_failure["expr"]
    assert "kube_job_complete" not in last_failure["expr"]
    assert "kube_job_status_start_time" in last_failure["expr"]
    assert "kube_job_owner" in last_failure["expr"]
    assert (
        "ihv:cronjob_last_failed_start_time_seconds:max"
        in alerts["IHVCronJobRunFailed"]["expr"]
    )
    assert (
        "max_over_time(ihv:cronjob_last_failed_start_time_seconds:max[5m])"
        in alerts["IHVCronJobRunFailed"]["expr"]
    )
    assert "ihv:cronjob_last_success_time_seconds:max" in alerts["IHVCronJobRunFailed"]["expr"]
    assert (
        "kube_cronjob_status_last_successful_time" not in alerts["IHVCronJobRunFailed"]["expr"]
    )
    assert "unless on (namespace, cronjob)" in alerts["IHVCronJobRunFailed"]["expr"]
    assert alerts["IHVCronJobRunFailed"]["for"] == "2m"
    assert (
        "$labels.job_name" not in alerts["IHVCronJobRunFailed"]["annotations"]["description"]
    )
    assert (
        "kube_job_spec_active_deadline_seconds" in alerts["IHVCronJobRunNearDeadline"]["expr"]
    )
    assert "> 0.8" in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert "max by (namespace, cronjob)" in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert (
        "max by (namespace, job_name, cronjob)"
        not in alerts["IHVCronJobRunNearDeadline"]["expr"]
    )
    assert "ihv-prometheus-alert-email" not in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert (
        "$labels.job_name"
        not in alerts["IHVCronJobRunNearDeadline"]["annotations"]["description"]
    )
    assert "kubelet_volume_stats_available_bytes" in alerts["IHVCephFSFreeSpaceLow"]["expr"]
    assert "< 500000000000" in alerts["IHVCephFSFreeSpaceLow"]["expr"]
    assert (
        "absent(kubelet_volume_stats_available_bytes"
        in alerts["IHVCephFSFreeSpaceMetricsMissing"]["expr"]
    )


def test_existing_thingsboard_rules_use_the_same_runbook_contract() -> None:
    """Keep the ThingsBoard and InfluxDB alerts on the same runbook label."""

    manifest = ROOT / "dashboard/monitoring/thingsboard-influxdb-alerts.yaml"
    documents = [item for item in yaml.safe_load_all(manifest.read_text()) if item]
    prometheus_rule = next(item for item in documents if item["kind"] == "PrometheusRule")
    alerts = [
        rule
        for group in prometheus_rule["spec"]["groups"]
        for rule in group["rules"]
        if "alert" in rule
    ]
    assert alerts
    assert all(rule["labels"]["runbook"] == "ihv-monitoring" for rule in alerts)


def test_failure_logging_fixture_inherits_legacy_notification_suppression() -> None:
    """Let the failure-log fixture pick up the shared restart-email secret when present."""

    fixture = yaml.safe_load(
        (ROOT / "notebooks/k8s/failure-log-validation-restart.job.yaml").read_text(
            encoding="utf-8"
        )
    )
    env_from = fixture["spec"]["template"]["spec"]["containers"][0]["envFrom"]
    assert {"secretRef": {"name": "jhub-hub-restart-email", "optional": True}} in env_from
