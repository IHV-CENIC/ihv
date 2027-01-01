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
    # The last element is the kube-state-metrics presence series. It is "1+0x12" while
    # kube-state-metrics reports the CronJob, and None during a scrape gap.
    present = "1+0x12"
    cases = [
        ("active", labels, "0+0x12", True, present),
        ("suspended", labels, "1+0x12", False, present),
        ("missing suspension metric", None, "", True, present),
        ("resume", labels, "1+0x2 0+0x9", True, present),
        (
            "suspension metric disappears",
            labels,
            "1+0x2 stale _ _ _ _ _ _ _ _ _",
            True,
            present,
        ),
        (
            "other namespace",
            labels.replace(namespace, "nrp-thingsboard"),
            "1+0x12",
            True,
            present,
        ),
        ("other schedule", labels.replace(cronjob, "other-cronjob"), "1+0x12", True, present),
        # The recorded age outlives a scrape gap by its 5-minute window, while the suspension
        # and presence series go at once. The gap must not read as a stale success.
        ("kube-state-metrics gap", None, "", False, None),
        (
            "kube-state-metrics gap of a suspended CronJob",
            None,
            "",
            False,
            "1+0x2 stale _ _ _ _ _ _ _ _ _",
        ),
        ("kube-state-metrics returns", labels, "0+0x12", True, "_x3 1+0x9"),
    ]
    tests = []
    for name, suspended_labels, values, expected, presence in cases:
        series = [
            {
                "series": f"ihv:cronjob_last_success_age_seconds:max{{{labels}}}",
                "values": stale_age,
            }
        ]
        if presence is not None:
            series.append({"series": f"kube_cronjob_info{{{labels}}}", "values": presence})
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
    # kube-state-metrics reports the CronJob; freshness rules hold only then.
    present = series("kube_cronjob_info", "1+0x16")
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
                present,
                series("kube_cronjob_status_last_successful_time", "-108001+0x9 600+0x6"),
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
                present,
                series("kube_cronjob_status_last_successful_time", "-108001+0x16"),
                series("kube_cronjob_spec_suspend", "1+0x16"),
            ],
            "alert_rule_test": [check(stale, "6m", False)],
        },
        {
            "name": "never succeeded beyond startup grace",
            "interval": "1m",
            "input_series": [present, series("kube_cronjob_created", "-108001+0x16")],
            "alert_rule_test": [check(stale, "6m", True)],
        },
        {
            "name": "never succeeded within startup grace",
            "interval": "1m",
            "input_series": [present, series("kube_cronjob_created", "0+0x16")],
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


def test_kube_state_metrics_gap_alerts(tmp_path: Path) -> None:
    """Report a gap of 20 minutes in the digest and a gap of 3 hours at once."""
    import shutil
    import subprocess

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for CronJob alert verification"
    names = ("IHVKubeStateMetricsMissing", "IHVKubeStateMetricsMissingLong")
    rules = [rule for rule in _alert_rules() if rule["alert"] in names]
    assert [rule["labels"]["severity"] for rule in rules] == ["warning", "critical"]
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": [{"name": "gap", "rules": rules}]}))

    def firing(name: str, when: str, fires: bool) -> dict[str, object]:
        """Expect the alert to fire or stay quiet at one time."""
        rule = next(rule for rule in rules if rule["alert"] == name)
        expected = [{"exp_labels": rule["labels"], "exp_annotations": rule["annotations"]}]
        return {"eval_time": when, "alertname": name, "exp_alerts": expected if fires else []}

    info = 'kube_cronjob_info{namespace="ihv-cenic",cronjob="ihv-failed-job-archive"}'
    tests = [
        {
            "name": "a gap of 15 minutes, as most gaps of January 1",
            "interval": "1m",
            "input_series": [{"series": info, "values": "1+0x10 _x15 1+0x30"}],
            "alert_rule_test": [
                firing(names[0], "24m", False),
                firing(names[0], "40m", False),
            ],
        },
        {
            "name": "a gap of four hours",
            "interval": "1m",
            "input_series": [{"series": info, "values": "1+0x10 _x240"}],
            "alert_rule_test": [
                firing(names[0], "25m", False),
                firing(names[0], "35m", True),
                firing(names[1], "2h", False),
                firing(names[1], "3h30m", True),
            ],
        },
        {
            "name": "other namespaces do not count",
            "interval": "1m",
            "input_series": [
                {
                    "series": 'kube_cronjob_info{namespace="other",cronjob="x"}',
                    "values": "1+0x60",
                }
            ],
            "alert_rule_test": [firing(names[0], "30m", True)],
        },
    ]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rule_file)], "evaluation_interval": "1m", "tests": tests}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_pacific_mirror_alerts_pause_while_rook_pacific_has_unavailable_groups(
    tmp_path: Path,
) -> None:
    """Pause the Pacific mirror alerts until PG_AVAILABILITY has been clear for two days."""
    import shutil
    import subprocess

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for CronJob alert verification"
    names = {"IHVCronJobRunFailed", "IHVCronJobLastSuccessStale"}
    rules = [
        rule
        for group in _rule()["spec"]["groups"]
        for rule in group["rules"]
        if "record" in rule or rule.get("alert") in names
    ]
    alerts = {rule["alert"]: rule for rule in rules if "alert" in rule}
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": [{"name": "pause", "rules": rules}]}))

    def failing_cronjob(cronjob: str, steps: int) -> list[dict[str, str]]:
        """Build a CronJob created at 0 whose one run failed and that never passed."""
        cron = f'namespace="ihv-cenic",cronjob="{cronjob}"'
        job = f'namespace="ihv-cenic",job_name="{cronjob}-1"'
        owner = f',owner_kind="CronJob",owner_is_controller="true",owner_name="{cronjob}"'
        return [
            {"series": f"kube_cronjob_info{{{cron}}}", "values": f"1+0x{steps}"},
            {"series": f"kube_cronjob_created{{{cron}}}", "values": f"0+0x{steps}"},
            {"series": f"kube_job_owner{{{job}{owner}}}", "values": f"1+0x{steps}"},
            {
                "series": f'kube_job_failed{{{job},condition="true"}}',
                "values": f"1+0x{steps}",
            },
            {"series": f"kube_job_status_start_time{{{job}}}", "values": f"600+0x{steps}"},
        ]

    def check(name: str, when: str, cronjob: str | None) -> dict[str, object]:
        """Expect the alert for one CronJob, or no alert, at one replay time."""
        expected = []
        if cronjob:
            alert = alerts[name]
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

    pacific = "ihv-data-mirror-pacific"
    flag = 'ceph_health_detail{name="PG_AVAILABILITY",namespace="rook-pacific"}'
    stale, failed = "IHVCronJobLastSuccessStale", "IHVCronJobRunFailed"
    tests = [
        {
            # Steps of 10 minutes: the flag is set to 40 h, then clear to 100 h.
            "name": "flagged, then clear for two days",
            "interval": "10m",
            "input_series": [
                *failing_cronjob(pacific, 600),
                {"series": flag, "values": "1+0x240 0+0x360"},
            ],
            "alert_rule_test": [
                check(failed, "1h", None),
                check(stale, "35h", None),
                check(failed, "35h", None),
                check(stale, "80h", None),
                check(failed, "80h", None),
                check(stale, "89h", pacific),
                check(failed, "89h", pacific),
            ],
        },
        {
            "name": "the flag pauses only the Pacific mirror",
            "interval": "10m",
            "input_series": [
                *failing_cronjob(pacific, 30),
                *failing_cronjob("ihv-data-mirror-east", 30),
                {"series": flag, "values": "1+0x30"},
            ],
            "alert_rule_test": [check(failed, "1h", "ihv-data-mirror-east")],
        },
        {
            "name": "no Ceph series, no pause",
            "interval": "10m",
            "input_series": failing_cronjob(pacific, 30),
            "alert_rule_test": [check(failed, "1h", pacific)],
        },
    ]
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rule_file)], "evaluation_interval": "10m", "tests": tests}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stdout + result.stderr
