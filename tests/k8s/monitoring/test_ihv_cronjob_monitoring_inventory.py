"""CronJob alert coverage, routing, runbooks, and deployment contracts."""

from __future__ import annotations

import re

import pytest
import yaml

from tests.support.cronjob_monitoring_test_support import (
    ROOT,
    _alert_rules,
    _rule,
    cronjob_windows,
    selected_cronjobs,
)
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)


COVERAGE = ROOT / "k8s/monitoring/MONITOR_COVERAGE.md"


RECONCILER = ROOT / "k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh"


# These alerts watch one CronJob each, in place of a window of the shared stale rule.
DEDICATED_ALERTS = (
    "IHVChirpStackArchiveDeadmanStale",
    "IHVChirpStackArchiveBackupStale",
    "IHVChirpStackArchiveEastCopyStale",
    "IHVPrometheusAlertEmailStale",
)
_AGE = re.compile(r"(\d+) (second|minute|hour|day)s")
_UNIT_SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def _coverage_ages() -> dict[str, str]:
    """Return the maximum last-success age cell of each row of the CronJob coverage table."""
    section = COVERAGE.read_text(encoding="utf-8").split("## Kubernetes CronJobs", 1)[1]
    ages = {}
    for line in section.split("\n## ", 1)[0].splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 5 and cells[1].startswith("`"):
            ages[cells[1].strip("`")] = cells[3]
    return ages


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


def test_coverage_table_lists_each_watched_cronjob_with_its_rule_window() -> None:
    """Keep the coverage table and the rule on the same CronJobs and windows.

    A plain age in the table is the success window of the shared stale rule. A dedicated rule
    or ``None`` means that the shared rule has no window. The run-failed rule watches each
    listed CronJob except the failed-Job sweeper, because its next run archives a failed run.
    """
    ages = _coverage_ages()
    windows = cronjob_windows()
    rules = {
        rule.get("record") or rule["alert"]: rule["expr"]
        for rule in _rule()["spec"]["groups"][0]["rules"]
    }
    failed = selected_cronjobs(
        rules["ihv:cronjob_last_failed_start_time_seconds:max"], "owner_name"
    )
    deadline = selected_cronjobs(rules["IHVCronJobRunNearDeadline"], "owner_name")
    dedicated = {
        name for alert in DEDICATED_ALERTS for name in selected_cronjobs(rules[alert])
    }

    assert set(ages) == set(windows) | set(failed) | set(deadline) | dedicated
    for name, age in ages.items():
        plain = _AGE.fullmatch(age)
        window = int(plain[1]) * _UNIT_SECONDS[plain[2]] if plain else None
        assert windows.get(name) == window, (name, age)
    assert sorted(failed) == sorted(set(ages) - {"ihv-failed-job-archive"})
    assert len(deadline) == len(set(deadline))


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
        "influxdb-backup-south-east",
        "thingsboard-mirror-refresh",
    ),
)
def test_regional_backup_alerts_cover_failure_staleness_and_deadline(cronjob: str) -> None:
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
    assert cronjob_windows()[cronjob] == 30 * 3600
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
    assert cronjob_windows()[name] == 30 * 3600


def test_admin_change_watch_alerts_cover_failure_freshness_and_deadline() -> None:
    """Page on a failed admin change watch run, and on two missed 15-minute runs."""

    rules = _rule()["spec"]["groups"][0]["rules"]
    failure = next(
        rule
        for rule in rules
        if rule.get("record") == "ihv:cronjob_last_failed_start_time_seconds:max"
    )
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    name = "ihv-admin-change-watch"
    assert name in failure["expr"]
    assert name in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert cronjob_windows()[name] == 30 * 60


def test_image_parity_alerts_cover_failure_freshness_and_deadline() -> None:
    """Page on a failed weekly image parity run, and on a missed week."""

    rules = _rule()["spec"]["groups"][0]["rules"]
    failure = next(
        rule
        for rule in rules
        if rule.get("record") == "ihv:cronjob_last_failed_start_time_seconds:max"
    )
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    name = "ihv-image-parity"
    assert name in failure["expr"]
    assert name in alerts["IHVCronJobRunNearDeadline"]["expr"]
    assert cronjob_windows()[name] == 8 * 86400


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
    documents = manifest_documents(manifest)
    prometheus_rule = manifest_resource(documents, "PrometheusRule")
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
    env_from = pod_spec_of(fixture)["containers"][0]["envFrom"]
    assert {"secretRef": {"name": "jhub-hub-restart-email", "optional": True}} in env_from
