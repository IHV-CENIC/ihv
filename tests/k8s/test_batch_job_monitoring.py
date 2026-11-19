"""Replay independent batch failures and deletion without a CronJob owner."""

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "k8s/monitoring/batch-job-alerts.yaml"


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
        ("metrics_lost", [("kube_job_status_active", "", "1 stale _ _ _ _")], None),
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
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": groups}))
    labels = f'namespace="ihv-cenic",job_name="{job_name}"'
    tests = []
    for alert in [r for g in groups for r in g["rules"] if "alert" in r]:
        exp = []
        if alert["alert"] == expected:
            exp = [
                {
                    "exp_labels": {
                        **alert["labels"],
                        "namespace": "ihv-cenic",
                        "job_name": job_name,
                    },
                    "exp_annotations": alert["annotations"],
                }
            ]
        tests.append(
            {
                "eval_time": (
                    "35m"
                    if name == "historical_failure"
                    else "55m"
                    if name == "scrape_gap"
                    else "5m"
                ),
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
                                + labels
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
