"""Replay healthy and failed CVAT replica metrics through the maintained alerts."""

import subprocess
from pathlib import Path

import pytest
import yaml


@pytest.mark.parametrize(
    "scenario,alert",
    [
        ("healthy", None),
        ("missing_target", "ReplicaUnavailable"),
        ("missing_metric", "ReplicaMetricsMissing"),
        ("lag", "ReplicaLagHigh"),
        ("receiver", "WalReceiverStopped"),
        ("writer", "UnexpectedWriter"),
        ("exporter", "MetricsFailed"),
    ],
)
def test_replica_alerts_detect_actual_failure_scenarios(tmp_path, scenario, alert):
    """Each replica fault fires only its own alert, and healthy metrics fire none."""
    doc = yaml.safe_load(
        Path("vision/cvat/k8s/cvat-postgres-regional-alerts.yaml").read_text()
    )
    rule_file = tmp_path / "rules.yaml"
    rule_file.write_text(yaml.safe_dump({"groups": doc["spec"]["groups"]}))
    series = {}
    for region in ["east", "pacific"]:
        labels = (
            f'namespace="ihv-cenic",service="cvat-postgres-{region}-metrics",'
            f'pod="cvat-postgres-{region}-1",ihv_expected_role="standby"'
        )
        for metric, value in [
            ("up", 1),
            ("cnpg_last_error", 0),
            ("cnpg_pg_replication_in_recovery", 1),
            ("cnpg_pg_replication_lag", 0),
            ("cnpg_pg_replication_is_wal_receiver_up", 1),
        ]:
            series[f"{metric}{{{labels}}}"] = f"{value}+0x24"
        series[f'cnpg_collector_pg_wal{{{labels},value="size"}}'] = "1024+0x24"
        if region == "east":
            if scenario == "missing_target":
                del series[f"up{{{labels}}}"]
            elif scenario == "missing_metric":
                del series[f"cnpg_pg_replication_lag{{{labels}}}"]
            elif scenario in ["lag", "receiver", "writer", "exporter"]:
                metric, value = {
                    "lag": ("cnpg_pg_replication_lag", 301),
                    "receiver": ("cnpg_pg_replication_is_wal_receiver_up", 0),
                    "writer": ("cnpg_pg_replication_in_recovery", 0),
                    "exporter": ("cnpg_last_error", 1),
                }[scenario]
                series[f"{metric}{{{labels}}}"] = f"{value}+0x24"
    tests = [
        {
            "expr": 'count(ALERTS{alertstate="firing"}) or vector(0)',
            "eval_time": "10m",
            "exp_samples": [{"labels": "{}", "value": 1 if alert else 0}],
        }
    ]
    if alert:
        tests.append(
            {
                "expr": (
                    f'count(ALERTS{{alertname="IHVCvatPostgres{alert}",alertstate="firing"}})'
                ),
                "eval_time": "10m",
                "exp_samples": [{"labels": "{}", "value": 1}],
            }
        )
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rule_file)],
                "evaluation_interval": "30s",
                "tests": [
                    {
                        "interval": "30s",
                        "input_series": [
                            {"series": k, "values": v} for k, v in series.items()
                        ],
                        "promql_expr_test": tests,
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        ["promtool", "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_replica_alerts_have_selector_and_notification_scope_labels():
    """Rules carry labels required for cluster selection and IHV notification scope."""
    doc = yaml.safe_load(
        Path("vision/cvat/k8s/cvat-postgres-regional-alerts.yaml").read_text()
    )
    assert doc["metadata"]["labels"]["prometheus"] == "k8s"
    assert doc["metadata"]["labels"]["role"] == "alert-rules"
    assert all(
        rule["labels"]["team"] == "ihv"
        for group in doc["spec"]["groups"]
        for rule in group["rules"]
    )
