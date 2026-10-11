"""Contracts for repository-wide Prometheus CronJob and storage monitoring."""

from __future__ import annotations

from pathlib import Path

import yaml
import pytest


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "k8s/monitoring/ihv-cronjob-alerts.yaml"
COVERAGE = ROOT / "k8s/monitoring/MONITOR_COVERAGE.md"
RECONCILER = ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh"

EXPECTED_CRONJOBS = {
    "chirpstack-archive-backup-east",
    "cephfs-webdav-restart",
    "cvat-import-worker-autoscaler",
    "cvat-backend-backup-west",
    "cvat-backend-backup-central",
    "cvat-backend-backup-east",
    "cvat-coordinated-backup-east",
    "cvat-postgres-tls-health",
    "dagster-webdav-restart",
    "direct-odm-state-backup-s3",
    "direct-odm-state-backup-pacific",
    "direct-odm-state-backup-east",
    "ihv-cephfs-free-space-health",
    "ihv-chirpstack-archive-deadman",
    "ihv-chirpstack-archive-backup-deadman",
    "ihv-mcp-restart",
    "ihv-prometheus-alert-email",
    "ihv-purpleair-sync",
    "ihv-reference-ingest-nightly",
    "ihv-s3-to-cephfs-nightly",
    "ihv-sort-unsorted-nightly",
    "ihv-weather-gov-observation-sync",
    "influxdb-backup",
    "influxdb-backup-central",
    "influxdb-metadata-snapshot",
    "influxdb-metadata-snapshot-central",
    "influxdb-restore-drill",
    "influxdb-restore-drill-central",
    "influxdb-snapshot-check-west",
    "influxdb-snapshot-check-central",
    "ihv-cluster-node-review",
    "influxdb-standby-reconcile",
    "influxdb-watchdog",
    "jhub-hub-restart",
    "jhub-proxy-restart",
    "map-dagster-artifacts-east",
    "map-dagster-restart",
    "map-dagster-run-pod-health",
    "map-postgis-restart",
    "map-postgis-tls-health",
    "map-postgis-native-reload-health",
    "map-stac-api-restart",
    "qdrant-restart",
    "regional-s3-artifacts-central",
    "regional-s3-artifacts-east",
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
    for name in (
        "IHVChirpStackArchiveDeadmanStale",
        "IHVChirpStackArchiveBackupStale",
        "IHVPrometheusAlertEmailStale",
    ):
        assert alerts[name]["labels"]["severity"] == "critical"
        assert "absent(ihv:cronjob_last_success_time_seconds:max" in alerts[name]["expr"]
    assert "> 180" in alerts["IHVChirpStackArchiveDeadmanStale"]["expr"]
    assert "> 180" in alerts["IHVChirpStackArchiveBackupStale"]["expr"]
    assert "> 420" in alerts["IHVPrometheusAlertEmailStale"]["expr"]


def test_east_archive_copy_has_independent_freshness_alert() -> None:
    """Keep East copy failure visible even when the Mac and West backup are healthy."""

    alerts = {rule["alert"]: rule for rule in _alert_rules()}
    rule = alerts["IHVChirpStackArchiveEastCopyStale"]
    assert rule["labels"]["cronjob"] == "chirpstack-archive-backup-east"
    assert rule["labels"]["severity"] == "critical"
    assert "> 10800" in rule["expr"]
    assert "absent(ihv:cronjob_last_success_time_seconds:max" in rule["expr"]


@pytest.mark.parametrize(
    "cronjob",
    (
        "regional-s3-artifacts-central",
        "regional-s3-artifacts-east",
        "cvat-backend-backup-west",
        "cvat-backend-backup-central",
        "cvat-backend-backup-east",
        "cvat-coordinated-backup-east",
    ),
)
def test_regional_s3_copy_alerts_cover_failure_staleness_and_deadline(cronjob: str) -> None:
    """Keep each regional copy visible after its daily schedule is enabled."""

    rules = _rule()["spec"]["groups"][0]["rules"]
    last_failure = next(
        rule
        for rule in rules
        if rule.get("record") == "ihv:cronjob_last_failed_start_time_seconds:max"
    )
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    stale = alerts["IHVCronJobLastSuccessStale"]["expr"]
    deadline = alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert cronjob in last_failure["expr"]
    assert stale.count(cronjob) == 3
    assert "kube_cronjob_spec_suspend" in stale
    assert cronjob in deadline


def test_dagster_east_copy_alerts_cover_failure_freshness_and_deadline() -> None:
    """Watch the qualified daily East copy for failures, missing success and long runs."""

    rules = _rule()["spec"]["groups"][0]["rules"]
    failure = next(
        rule
        for rule in rules
        if rule.get("record") == "ihv:cronjob_last_failed_start_time_seconds:max"
    )
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    name = "map-dagster-artifacts-east"
    assert name in failure["expr"]
    assert name in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert alerts["IHVCronJobLastSuccessStale"]["expr"].count(name) == 3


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

    manifest = ROOT / "k8s/monitoring/thingsboard-influxdb-alerts.yaml"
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


@pytest.mark.parametrize(
    "cronjob",
    [
        "influxdb-watchdog",
        "cvat-postgres-tls-health",
        "regional-s3-artifacts-central",
        "regional-s3-artifacts-east",
        "map-dagster-artifacts-east",
    ],
)
def test_suspended_cronjob_freshness_with_real_prometheus(
    tmp_path: Path, cronjob: str
) -> None:
    """Replay suspension, resume, metric loss, and independent namespace schedules."""
    import shutil
    import subprocess

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for CronJob alert verification"
    alert = next(
        rule for rule in _alert_rules() if rule["alert"] == "IHVCronJobLastSuccessStale"
    )
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": [{"name": "freshness", "rules": [alert]}]}))
    namespace = "ihv-cenic"
    labels = f'namespace="{namespace}",cronjob="{cronjob}"'
    daily_copy = cronjob.startswith("regional-s3-") or cronjob == "map-dagster-artifacts-east"
    stale_age = "144000+0x12" if daily_copy else "36000+0x12"
    cases = [
        ("active", labels, "0+0x12", True),
        ("suspended", labels, "1+0x12", False),
        ("missing suspension metric", None, "", True),
        ("resume", labels, "1+0x2 0+0x9", True),
        ("suspension metric disappears", labels, "1+0x2 stale _ _ _ _ _ _ _ _ _", True),
        ("other namespace", labels.replace(namespace, "nrp-thingsboard"), "1+0x12", True),
        ("other schedule", labels.replace(cronjob, "map-postgis-restart"), "1+0x12", True),
    ]
    tests = []
    for name, suspended_labels, values, expected in cases:
        series = [
            {
                "series": f"ihv:cronjob_last_success_age_seconds:max{{{labels}}}",
                "values": stale_age,
            }
        ]
        if suspended_labels is not None:
            series.append(
                {
                    "series": f"kube_cronjob_spec_suspend{{{suspended_labels}}}",
                    "values": values,
                }
            )
        expected_alerts = []
        if expected:
            annotations = {
                key: value.replace("{{ $labels.namespace }}", namespace).replace(
                    "{{ $labels.cronjob }}", cronjob
                )
                for key, value in alert["annotations"].items()
            }
            expected_alerts = [
                {
                    "exp_labels": {
                        **alert["labels"],
                        "namespace": namespace,
                        "cronjob": cronjob,
                    },
                    "exp_annotations": annotations,
                }
            ]
        tests.append(
            {
                "name": name,
                "interval": "1m",
                "input_series": series,
                "alert_rule_test": [
                    {
                        "eval_time": "10m",
                        "alertname": alert["alert"],
                        "exp_alerts": expected_alerts,
                    }
                ],
            }
        )
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rule_file)], "evaluation_interval": "1m", "tests": tests}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    "cronjob",
    [
        "direct-odm-state-backup-s3",
        "direct-odm-state-backup-pacific",
        "direct-odm-state-backup-east",
        "map-dagster-artifacts-east",
    ],
)
def test_daily_backup_alert_lifecycle(tmp_path: Path, cronjob: str) -> None:
    """Replay raw exporter metrics through backup failure, freshness, and recovery."""
    import shutil
    import subprocess

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for backup alert verification"
    names = {"IHVCronJobRunFailed", "IHVCronJobLastSuccessStale", "IHVCronJobRunNearDeadline"}
    rules = [
        rule
        for group in _rule()["spec"]["groups"]
        for rule in group["rules"]
        if "record" in rule or rule.get("alert") in names
    ]
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": [{"name": "backup", "rules": rules}]}))
    labels = f'namespace="ihv-cenic",cronjob="{cronjob}"'
    job = 'namespace="ihv-cenic",job_name="backup-run"'

    def series(name: str, values: str, dimensions: str = labels) -> dict[str, str]:
        return {"series": f"{name}{{{dimensions}}}", "values": values}

    def check(name: str, when: str, firing: bool) -> dict[str, object]:
        alert = alerts[name]
        expected = []
        if firing:
            expected = [
                {
                    "exp_labels": {
                        **alert["labels"],
                        "namespace": "ihv-cenic",
                        "cronjob": cronjob,
                    },
                    "exp_annotations": {
                        key: value.replace("{{ $labels.namespace }}", "ihv-cenic").replace(
                            "{{ $labels.cronjob }}", cronjob
                        )
                        for key, value in alert["annotations"].items()
                    },
                }
            ]
        return {"eval_time": when, "alertname": name, "exp_alerts": expected}

    owner = series(
        "kube_job_owner",
        "1+0x16",
        job + f',owner_kind="CronJob",owner_is_controller="true",owner_name="{cronjob}"',
    )
    failed = "IHVCronJobRunFailed"
    stale = "IHVCronJobLastSuccessStale"
    cases = [
        {
            "name": "terminal failure then later success",
            "interval": "1m",
            "input_series": [
                owner,
                series("kube_job_failed", "1+0x16", job + ',condition="true"'),
                series("kube_job_status_start_time", "60+0x16", job),
                series("kube_cronjob_status_last_successful_time", "0+0x4 300+0x11"),
            ],
            "alert_rule_test": [
                check(failed, "1m", False),
                check(failed, "3m", True),
                check(failed, "7m", False),
            ],
        },
        {
            "name": "first failure without any prior success",
            "interval": "1m",
            "input_series": [
                owner,
                series("kube_job_failed", "1+0x16", job + ',condition="true"'),
                series("kube_job_status_start_time", "0+0x16", job),
            ],
            "alert_rule_test": [check(failed, "3m", True)],
        },
        {
            "name": "stale daily backup then fresh success",
            "interval": "1m",
            "input_series": [
                series("kube_cronjob_status_last_successful_time", "-108001+0x9 600+0x6")
            ],
            "alert_rule_test": [
                check(stale, "4m", False),
                check(stale, "6m", True),
                check(stale, "12m", False),
            ],
        },
        {
            "name": "suspended stale backup",
            "interval": "1m",
            "input_series": [
                series("kube_cronjob_status_last_successful_time", "-108001+0x16"),
                series("kube_cronjob_spec_suspend", "1+0x16"),
            ],
            "alert_rule_test": [check(stale, "6m", False)],
        },
        {
            "name": "never succeeded beyond startup grace",
            "interval": "1m",
            "input_series": [series("kube_cronjob_created", "-108001+0x16")],
            "alert_rule_test": [check(stale, "6m", True)],
        },
        {
            "name": "never succeeded within startup grace",
            "interval": "1m",
            "input_series": [series("kube_cronjob_created", "0+0x16")],
            "alert_rule_test": [check(stale, "6m", False)],
        },
        {
            "name": "near deadline then inactive",
            "interval": "1m",
            "input_series": [
                owner,
                series("kube_job_status_active", "1+0x9 0+0x6", job),
                series("kube_job_status_start_time", "-540+0x16", job),
                series("kube_job_spec_active_deadline_seconds", "600+0x16", job),
            ],
            "alert_rule_test": [
                check("IHVCronJobRunNearDeadline", "2m", True),
                check("IHVCronJobRunNearDeadline", "12m", False),
            ],
        },
    ]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rule_file)], "evaluation_interval": "1m", "tests": cases}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr
