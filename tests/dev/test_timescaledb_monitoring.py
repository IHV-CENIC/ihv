"""Replay TimescaleDB alerts against Patroni metrics and role transitions."""

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource

ROOT = Path("sensors/influxdb/runtime")


def test_discovery_uses_existing_patroni_endpoints():
    """Discover all three databases without changing workloads or credentials."""
    docs = manifest_documents(ROOT / "timescaledb-monitoring.yaml")
    services = [d for d in docs if d["kind"] == "Service"]
    monitor = manifest_resource(docs, "ServiceMonitor")["spec"]
    assert {s["spec"]["selector"]["cluster-name"] for s in services} == {
        "thingsboard-timescaledb",
        "thingsboard-timescaledb-east",
        "thingsboard-timescaledb-pacific",
    }
    assert monitor["targetLabels"] == ["ihv_expected_role"]
    assert monitor["namespaceSelector"] == {"matchNames": ["nrp-thingsboard"]}
    for s in services:
        assert (
            s["metadata"]["labels"]["app.kubernetes.io/name"]
            == monitor["selector"]["matchLabels"]["app.kubernetes.io/name"]
        )
        assert s["spec"]["ports"] == [{"name": "metrics", "port": 8008, "targetPort": 8008}]
    assert monitor["endpoints"][0]["path"] == "/metrics"


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("healthy_idle", []),
        ("target_missing", ["Unavailable"]),
        ("pacific_target_missing", ["Unavailable"]),
        ("target_down", ["Unavailable"]),
        ("pacific_target_down", ["Unavailable"]),
        ("metric_missing", ["MetricsMissing"]),
        ("pacific_metric_missing", ["MetricsMissing"]),
        ("paused", ["StreamingStopped"]),
        ("pacific_paused", ["StreamingStopped"]),
        ("receiver_stopped", ["StreamingStopped"]),
        ("lag", ["ReplayLagHigh"]),
        ("pacific_lag", ["ReplayLagHigh"]),
        ("lag_recovered", []),
        ("small_lag", []),
        ("timeline", ["TimelineMismatch"]),
        ("pacific_timeline", ["TimelineMismatch"]),
        ("unexpected_writer", ["RoleMismatch", "MultipleWriters"]),
        ("pacific_unexpected_writer", ["RoleMismatch", "MultipleWriters"]),
        ("writer_readonly", ["RoleMismatch"]),
        ("database_down", ["RoleMismatch"]),
        ("role_missing", ["ExpectedRoleInvalid"]),
        ("pacific_role_missing", ["ExpectedRoleInvalid"]),
        ("role_invalid", ["ExpectedRoleInvalid"]),
        ("approved_switchover", []),
        ("disk", ["VolumeSpaceLow"]),
        ("pacific_disk", ["VolumeSpaceLow"]),
        ("other_disk", []),
        ("missing_volume_stats", ["VolumeMetricsMissing"]),
        ("pacific_missing_volume_stats", ["VolumeMetricsMissing"]),
    ],
)
def test_alerts_detect_failures_without_idle_false_alarms(tmp_path, scenario, expected):
    """Use real PromQL for missing data, lag, recovery, and coordinated role changes."""
    promtool = shutil.which("promtool")
    assert promtool, "promtool is required for alert verification"
    groups = yaml.safe_load((ROOT / "timescaledb-alerts.yaml").read_text())["spec"]["groups"]
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": groups}))
    data = {}
    roles = {"west": "writer", "east": "standby", "pacific": "standby"}
    if scenario == "approved_switchover":
        roles = {"west": "standby", "east": "writer", "pacific": "standby"}
    for region, role in roles.items():
        primary = int(role == "writer")
        data[region] = {
            "up": "1+0x24",
            "patroni_postgres_running": "1+0x24",
            "patroni_primary": f"{primary}+0x24",
            "patroni_postgres_streaming": f"{1 - primary}+0x24",
            "patroni_xlog_location": f"{200000000 if primary else 0}+0x24",
            "patroni_xlog_replayed_location": f"{0 if primary else 200000000}+0x24",
            "patroni_xlog_paused": "0+0x24",
            "patroni_postgres_timeline": "39+0x24",
            # Old replay time is normal when a healthy source is idle.
            "patroni_xlog_replayed_timestamp": "1+0x24",
        }
    mutations = {
        "target_down": ("east", "up", "0+0x24"),
        "pacific_target_down": ("pacific", "up", "0+0x24"),
        "paused": ("east", "patroni_xlog_paused", "1+0x24"),
        "pacific_paused": ("pacific", "patroni_xlog_paused", "1+0x24"),
        "receiver_stopped": ("east", "patroni_postgres_streaming", "0+0x24"),
        "lag": ("east", "patroni_xlog_replayed_location", "100000000+0x24"),
        "pacific_lag": ("pacific", "patroni_xlog_replayed_location", "100000000+0x24"),
        "lag_recovered": (
            "east",
            "patroni_xlog_replayed_location",
            "100000000+0x16 200000000+0x8",
        ),
        "small_lag": ("east", "patroni_xlog_replayed_location", "199000000+0x24"),
        "timeline": ("east", "patroni_postgres_timeline", "38+0x24"),
        "pacific_timeline": ("pacific", "patroni_postgres_timeline", "38+0x24"),
        "unexpected_writer": ("east", "patroni_primary", "1+0x24"),
        "pacific_unexpected_writer": ("pacific", "patroni_primary", "1+0x24"),
        "writer_readonly": ("west", "patroni_primary", "0+0x24"),
        "database_down": ("east", "patroni_postgres_running", "0+0x24"),
    }
    if scenario in mutations:
        region, metric, values = mutations[scenario]
        data[region][metric] = values
    if scenario == "target_missing":
        del data["east"]["up"]
    if scenario == "pacific_target_missing":
        del data["pacific"]["up"]
    if scenario == "metric_missing":
        del data["east"]["patroni_xlog_replayed_location"]
    if scenario == "pacific_metric_missing":
        del data["pacific"]["patroni_xlog_replayed_location"]
    if scenario in {"role_missing", "role_invalid"}:
        roles["east"] = "" if scenario == "role_missing" else "unknown"
    if scenario == "pacific_role_missing":
        roles["pacific"] = ""
    series = []
    for region, metrics in data.items():
        cluster = "thingsboard-timescaledb" + ("" if region == "west" else f"-{region}")
        labels = (
            f'namespace="nrp-thingsboard",service="{cluster}-metrics",'
            f'pod="{cluster}-0",scope="{cluster}"'
        )
        if roles[region]:
            labels += f',ihv_expected_role="{roles[region]}"'
        series.extend(
            {"series": f"{metric}{{{labels}}}", "values": values}
            for metric, values in metrics.items()
        )
    for claim in (
        "pgdata-thingsboard-timescaledb-0",
        "pgdata-thingsboard-timescaledb-east-0",
        "pgdata-thingsboard-timescaledb-pacific-0",
    ):
        for metric, value in [("available", 80), ("capacity", 100)]:
            if (
                scenario in {"missing_volume_stats", "pacific_missing_volume_stats"}
                and claim.endswith(
                    "-pacific-0" if scenario == "pacific_missing_volume_stats" else "-east-0"
                )
                and metric == "capacity"
            ):
                continue
            if scenario == "disk" and claim.endswith("-east-0") and metric == "available":
                value = 10
            if (
                scenario == "pacific_disk"
                and claim.endswith("-pacific-0")
                and metric == "available"
            ):
                value = 10
            series.append(
                {
                    "series": (
                        f'kubelet_volume_stats_{metric}_bytes{{namespace="nrp-thingsboard",'
                        f'persistentvolumeclaim="{claim}"}}'
                    ),
                    "values": f"{value}+0x24",
                }
            )
    if scenario == "other_disk":
        claim = (
            "pgdata-thingsboard-timescaledb-east-0"
            if scenario == "disk"
            else "unrelated-database"
        )
        for metric, value in [("available", 10), ("capacity", 100)]:
            series.append(
                {
                    "series": (
                        f'kubelet_volume_stats_{metric}_bytes{{namespace="nrp-thingsboard",'
                        f'persistentvolumeclaim="{claim}"}}'
                    ),
                    "values": f"{value}+0x24",
                }
            )
    checks = [
        {
            "expr": 'count(ALERTS{alertstate="firing"}) or vector(0)',
            "eval_time": "10m",
            "exp_samples": [{"labels": "{}", "value": len(expected)}],
        }
    ]
    for alert in expected:
        checks.append(
            {
                "expr": (
                    f'count(ALERTS{{alertname="IHVTimescaleDB{alert}",'
                    'alertstate="firing"}) or vector(0)'
                ),
                "eval_time": "10m",
                "exp_samples": [{"labels": "{}", "value": 1}],
            }
        )
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "30s",
                "tests": [
                    {"interval": "30s", "input_series": series, "promql_expr_test": checks}
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr
