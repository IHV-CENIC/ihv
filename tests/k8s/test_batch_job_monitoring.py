"""Replay independent batch failures and deletion without a CronJob owner."""

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "k8s/monitoring/batch-job-alerts.yaml"
WAITING_FOR_FIRST_POD = [
    ("kube_job_status_start_time", "", "90+0x5"),
    ("kube_job_created", "", "80+0x5"),
    ("kube_job_status_active", "", "0+0x5"),
    ("kube_job_info", "", "1+0x5"),
    ("kube_job_spec_parallelism", "", "1+0x5"),
]


# Most cases read the alerts 5 minutes after the first sample.
EVAL_TIMES = {
    "historical_failure": "35m",
    "scrape_gap": "55m",
    "failure_before_six_hours": "5h55m",
    "failure_after_six_hours": "6h5m",
}


def rules():
    """Return the namespace-owned batch rule group."""
    documents = list(yaml.safe_load_all(MANIFEST.read_text()))
    rule = next(d for d in documents if d["kind"] == "PrometheusRule")
    assert rule["metadata"]["labels"]["prometheus"] == "k8s"
    return rule["spec"]["groups"]


@pytest.mark.parametrize(
    ("name", "series", "expected"),
    [
        ("terminal", [("kube_job_failed", 'condition="true"', "1+0x5")], "IHVBatchJobFailed"),
        (
            "failed_attempt_only",
            [("kube_job_status_failed", 'reason="OOMKilled"', "1+0x5")],
            None,
        ),
        (
            "vanished",
            [
                ("kube_job_status_active", "", "1 stale _ _ _ _"),
                ("kube_job_info", "", "1 stale _ _ _ _"),
            ],
            "IHVBatchJobDisappeared",
        ),
        (
            "completed_then_deleted",
            [
                ("kube_job_status_active", "", "1 stale _ _ _ _"),
                ("kube_job_complete", 'condition="true"', "0 1 stale _ _ _"),
            ],
            None,
        ),
        (
            "still_running",
            [("kube_job_status_active", "", "1+0x5"), ("kube_job_info", "", "1+0x5")],
            None,
        ),
        (
            "historical_failure",
            [("kube_job_failed", 'condition="true"', "1+0x40")],
            "IHVBatchJobFailed",
        ),
        (
            "scrape_gap",
            [("kube_job_failed", 'condition="true"', "1+0x9 stale _x9 1+0x45")],
            "IHVBatchJobFailed",
        ),
        (
            "failure_before_six_hours",
            [("kube_job_failed", 'condition="true"', "1+0x400")],
            "IHVBatchJobFailed",
        ),
        (
            "failure_after_six_hours",
            [("kube_job_failed", 'condition="true"', "1+0x400")],
            None,
        ),
        ("metrics_lost", [("kube_job_status_active", "", "1 stale _ _ _ _")], None),
        ("no_first_pod", WAITING_FOR_FIRST_POD, "IHVBatchJobNoPod"),
        (
            "recent_start",
            [("kube_job_status_start_time", "", "240+0x5"), *WAITING_FOR_FIRST_POD[1:]],
            None,
        ),
        (
            "suspended_without_pods",
            [*WAITING_FOR_FIRST_POD, ("kube_job_status_suspended", "", "1+0x5")],
            None,
        ),
        (
            "zero_parallelism_without_pods",
            [*WAITING_FOR_FIRST_POD[:-1], ("kube_job_spec_parallelism", "", "0+0x5")],
            None,
        ),
        (
            "owned_pod_exists_before_active_count_updates",
            [
                *WAITING_FOR_FIRST_POD,
                ("kube_pod_owner", 'owner_kind="Job",owner_is_controller="true"', "1+0x5"),
            ],
            None,
        ),
        (
            "old_pod_failure_awaiting_retry",
            [*WAITING_FOR_FIRST_POD, ("kube_job_status_failed", 'reason="Evicted"', "1+0x5")],
            None,
        ),
        (
            "complete_without_retained_pods",
            [*WAITING_FOR_FIRST_POD, ("kube_job_complete", 'condition="true"', "1+0x5")],
            None,
        ),
        (
            "failed_without_pods",
            [*WAITING_FOR_FIRST_POD, ("kube_job_failed", 'condition="true"', "1+0x5")],
            "IHVBatchJobFailed",
        ),
        (
            "started_job_metrics_lost",
            [
                (metric, extra, f"{values.split('+', 1)[0]} stale _ _ _ _")
                for metric, extra, values in WAITING_FOR_FIRST_POD
            ],
            None,
        ),
        (
            "near_deadline",
            [
                ("kube_job_status_active", "", "1+0x5"),
                ("kube_job_info", "", "1+0x5"),
                ("kube_job_status_start_time", "", "-600+0x5"),
                ("kube_job_spec_active_deadline_seconds", "", "600+0x5"),
            ],
            "IHVBatchJobNearDeadline",
        ),
    ],
)
@pytest.mark.parametrize(
    "job_name", ["video-splat-test", "colmap-sfm-test", "train-3dgs-test", "export-splat-test"]
)
def test_batch_failure_rules_with_prometheus(tmp_path, name, series, expected, job_name):
    """Retain a failure or disappearance without treating retries as terminal."""
    executable = shutil.which("promtool")
    assert executable, "promtool is required for native batch rule verification"
    groups = rules()
    if expected is not None:
        assert any(
            rule.get("alert") == expected for group in groups for rule in group["rules"]
        )
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": groups}))
    labels = f'namespace="ihv-cenic",job_name="{job_name}"'
    tests = []
    for alert in [r for g in groups for r in g["rules"] if "alert" in r]:
        exp = []
        if alert["alert"] == expected:
            alert_labels = alert["labels"]
            if expected == "IHVBatchJobNoPod":
                alert_labels = {**alert_labels, "job_created_unix": "80"}
            exp = [
                {
                    "exp_labels": {
                        **alert_labels,
                        "namespace": "ihv-cenic",
                        "job_name": job_name,
                    },
                    "exp_annotations": alert["annotations"],
                }
            ]
        tests.append(
            {
                "eval_time": EVAL_TIMES.get(name, "5m"),
                "alertname": alert["alert"],
                "exp_alerts": exp,
            }
        )
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rule_file)],
                "evaluation_interval": "1m",
                "tests": [
                    {
                        "name": name,
                        "interval": "1m",
                        "input_series": [
                            {
                                "series": metric
                                + "{"
                                + (
                                    f'namespace="ihv-cenic",owner_name="{job_name}",pod="test"'
                                    if metric == "kube_pod_owner"
                                    else labels
                                )
                                + ("," + extra if extra else "")
                                + "}",
                                "values": values,
                            }
                            for metric, extra, values in series
                        ]
                        + (
                            []
                            if name == "metrics_lost"
                            else [
                                {
                                    "series": (
                                        'kube_job_info{namespace="ihv-cenic",job_name="other"}'
                                    ),
                                    "values": "1+0x40",
                                }
                            ]
                        ),
                        "alert_rule_test": tests,
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        [executable, "test", "rules", str(replay)], text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
