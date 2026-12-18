"""Promtool replays of CronJob suspension, failure, freshness, and recovery."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.support.cronjob_monitoring_test_support import (
    WINDOW_RECORD,
    _alert_rules,
    _rule,
)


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
    # The alert reads the success window, which needs the presence and window records.
    windows = [
        rule
        for rule in _rule()["spec"]["groups"][0]["rules"]
        if rule.get("record") in {"ihv:cronjob_present:group", WINDOW_RECORD}
    ]
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(
        yaml.safe_dump({"groups": [{"name": "freshness", "rules": [*windows, alert]}]})
    )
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
        ("other schedule", labels.replace(cronjob, "other-cronjob"), "1+0x12", True),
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
    ("cronjob", "daily"),
    [
        ("direct-odm-state-backup-s3", True),
        ("direct-odm-state-backup-pacific", True),
        ("direct-odm-state-backup-east", True),
        ("map-dagster-artifacts-east", True),
        ("ihv-alert-audit-backup-west", False),
        ("ihv-alert-audit-backup-central", False),
        ("ihv-alert-audit-backup-east", False),
    ],
)
def test_backup_alert_lifecycle(tmp_path: Path, cronjob: str, daily: bool) -> None:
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
        """Build one synthetic metric series with explicit labels and sample values."""
        return {"series": f"{name}{{{dimensions}}}", "values": values}

    def check(name: str, when: str, firing: bool) -> dict[str, object]:
        """Set the expected alert labels and annotations at one replay time."""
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
    failure_cases = [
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
    ]
    daily_cases = [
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
            {
                "rule_files": [str(rule_file)],
                "evaluation_interval": "1m",
                "tests": [*failure_cases, *daily_cases] if daily else failure_cases,
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr
