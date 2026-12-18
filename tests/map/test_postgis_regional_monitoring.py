"""Verify Map replica discovery and replay alert behavior with exporter label shapes."""

from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource
from tests.support.prometheus_alert_test_support import promtool_series, replay_alert_rule

ROOT = Path("map/k8s")
# Segments that wait for upload: none, or one more each minute from minute 11.
NO_READY = "0+0x60"
HUNG_READY = "0+0x10 1+1x50"


def test_metrics_discovery_follows_the_writer_and_both_standbys():
    """Keep the writer and both standby metrics targets discoverable with their role labels."""
    documents = manifest_documents(ROOT / "postgis-regional-monitoring.yaml")
    services = [d for d in documents if d["kind"] == "Service"]
    monitor = manifest_resource(documents, "ServiceMonitor")
    roles = {
        "map-postgis-west-recovery-20261002": "writer",
        "map-postgis-east-recovery-20261116": "standby",
        "map-postgis-pacific-recovery-20261116": "standby",
    }
    assert {s["spec"]["selector"]["cnpg.io/cluster"] for s in services} == set(roles)
    for service in services:
        cluster = service["spec"]["selector"]["cnpg.io/cluster"]
        if roles[cluster] == "writer":
            assert service["spec"]["selector"]["cnpg.io/instanceRole"] == "primary"
        assert service["metadata"]["namespace"] == "ihv-cenic"
        assert service["metadata"]["labels"] == {
            **monitor["spec"]["selector"]["matchLabels"],
            "ihv_expected_role": roles[cluster],
        }
        assert service["spec"]["ports"] == [
            {"name": "metrics", "port": 9187, "targetPort": 9187}
        ]
    assert monitor["spec"]["selector"] == {
        "matchLabels": {"app.kubernetes.io/name": "ihv-map-postgres-metrics"}
    }
    assert monitor["spec"]["targetLabels"] == ["ihv_expected_role"]
    assert monitor["spec"]["namespaceSelector"] == {"matchNames": ["ihv-cenic"]}
    assert monitor["spec"]["endpoints"][0]["scrapeTimeout"] == "10s"


@pytest.mark.parametrize(
    ("scenario", "alert"),
    [
        ("healthy", None),
        ("missing_target", "ReplicaUnavailable"),
        ("down_target", "ReplicaUnavailable"),
        ("missing_metric", "ReplicaMetricsMissing"),
        ("missing_wal_metric", "ReplicaMetricsMissing"),
        ("lag", "ReplicaLagHigh"),
        ("lag_recovered", None),
        ("receiver", "WalReceiverStopped"),
        ("writer", "UnexpectedWriter"),
        ("approved_writer", None),
        ("missing_role", "ExpectedRoleInvalid"),
        ("invalid_role", "ExpectedRoleInvalid"),
        ("missing_role_writer", "ExpectedRoleInvalid,UnexpectedWriter"),
        ("expected_writer_readonly", "ExpectedWriterReadOnly"),
        ("two_approved_writers", "MultipleWriters"),
        ("native_and_regional_writer", "MultipleWriters"),
        ("wal", "WalStorageHigh"),
        ("wal_capacity", None),
        ("west_disk", "VolumeSpaceLow"),
        ("replica_disk", "VolumeSpaceLow"),
        ("recovery_disk", "VolumeSpaceLow"),
        ("recovery_wal_disk", "VolumeSpaceLow"),
        ("other_disk", None),
    ],
)
@pytest.mark.parametrize("affected_region", ["west", "east", "pacific"])
def test_alerts_detect_failures_and_recovery(tmp_path, scenario, alert, affected_region):
    """Exercise metric loss, thresholds, role changes, and recovery on actual alert rules."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for alert verification"
    document = yaml.safe_load((ROOT / "postgis-regional-alerts.yaml").read_text())
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": document["spec"]["groups"]}))
    series = {}
    for region in ("west", "east", "pacific"):
        labels = (
            f'namespace="ihv-cenic",service="map-postgis-{region}-metrics",'
            f'pod="map-postgis-{region}-1",ihv_expected_role="standby"'
        )
        for metric, value in [
            ("up", 1),
            ("cnpg_pg_replication_in_recovery", 1),
            ("cnpg_pg_replication_lag", 0),
            ("cnpg_pg_replication_is_wal_receiver_up", 1),
        ]:
            series[f"{metric}{{{labels}}}"] = f"{value}+0x24"
        series[f'cnpg_collector_pg_wal{{{labels},value="size"}}'] = "2147483648+0x24"
    labels = (
        f'namespace="ihv-cenic",service="map-postgis-{affected_region}-metrics",'
        f'pod="map-postgis-{affected_region}-1",ihv_expected_role="standby"'
    )
    updates = {
        "down_target": ("up", "0+0x24"),
        "lag": ("cnpg_pg_replication_lag", "301+0x24"),
        "lag_recovered": ("cnpg_pg_replication_lag", "301+0x16 0+0x8"),
        "receiver": ("cnpg_pg_replication_is_wal_receiver_up", "0+0x24"),
        "writer": ("cnpg_pg_replication_in_recovery", "0+0x24"),
    }
    if scenario in updates:
        metric, values = updates[scenario]
        series[f"{metric}{{{labels}}}"] = values
    if scenario == "missing_target":
        del series[f"up{{{labels}}}"]
    if scenario == "missing_metric":
        del series[f"cnpg_pg_replication_lag{{{labels}}}"]
    if scenario == "missing_wal_metric":
        del series[f'cnpg_collector_pg_wal{{{labels},value="size"}}']
    if scenario in {"wal", "wal_capacity"}:
        value = "size" if scenario == "wal" else "volume_size"
        series[f'cnpg_collector_pg_wal{{{labels},value="{value}"}}'] = "8589934592+0x24"
    if scenario in {
        "approved_writer",
        "missing_role_writer",
        "two_approved_writers",
        "native_and_regional_writer",
    }:
        series[f"cnpg_pg_replication_in_recovery{{{labels}}}"] = "0+0x24"
        series[f"cnpg_pg_replication_is_wal_receiver_up{{{labels}}}"] = "0+0x24"
    if scenario in {
        "approved_writer",
        "expected_writer_readonly",
        "two_approved_writers",
        "native_and_regional_writer",
        "missing_role",
        "invalid_role",
        "missing_role_writer",
    }:
        role = ',ihv_expected_role="writer"'
        if scenario in {"missing_role", "missing_role_writer"}:
            role = ""
        elif scenario == "invalid_role":
            role = ',ihv_expected_role="unknown"'
        series = {
            name.replace(',ihv_expected_role="standby"', role)
            if f'service="map-postgis-{affected_region}-metrics"' in name
            else name: value
            for name, value in series.items()
        }
    if scenario == "two_approved_writers":
        other_region = next(r for r in ("west", "east", "pacific") if r != affected_region)
        updated = {}
        for name, value in series.items():
            if f'service="map-postgis-{other_region}-metrics"' in name:
                name = name.replace(
                    'ihv_expected_role="standby"', 'ihv_expected_role="writer"'
                )
                if name.startswith(
                    (
                        "cnpg_pg_replication_in_recovery{",
                        "cnpg_pg_replication_is_wal_receiver_up{",
                    )
                ):
                    value = "0+0x24"
            updated[name] = value
        series = updated
    if scenario == "native_and_regional_writer":
        series[
            'ihv_map_source_in_recovery{namespace="ihv-cenic",service="map-postgis-source-metrics",pod="map-postgis-0"}'
        ] = "0+0x24"
    if scenario.endswith("_disk"):
        claim = {
            "west_disk": "map-postgis-data",
            "replica_disk": f"map-postgis-{affected_region}-1-wal",
            "recovery_disk": "map-postgis-west-recovery-20261002-1",
            "recovery_wal_disk": "map-postgis-west-recovery-20261002-1-wal",
            "other_disk": "unrelated-database",
        }[scenario]
        for metric, value in [("available", 10), ("capacity", 100)]:
            series[
                f'kubelet_volume_stats_{metric}_bytes{{namespace="ihv-cenic",persistentvolumeclaim="{claim}"}}'
            ] = f"{value}+0x24"
    alerts = alert.split(",") if alert else []
    expression_tests = [
        {
            "expr": 'count(ALERTS{alertstate="firing"}) or vector(0)',
            "eval_time": "10m",
            "exp_samples": [{"labels": "{}", "value": len(alerts)}],
        }
    ]
    for expected_alert in alerts:
        expression_tests.append(
            {
                "expr": (
                    f'count(ALERTS{{alertname="IHVMapPostgres{expected_alert}",'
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
                    {
                        "interval": "30s",
                        "input_series": [
                            {"series": name, "values": values}
                            for name, values in series.items()
                        ],
                        "promql_expr_test": expression_tests,
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("in_recovery", "failed_at", "archived_at", "ready", "eval_time", "fires"),
    [
        pytest.param("0+0x60", "0+0x60", "300+60x60", NO_READY, "30m", False, id="archiving"),
        # A three-minute S3 outage that recovers must not page.
        pytest.param(
            "0+0x60",
            "0+0x5 360 420 480+0x52",
            "300+0x8 540+60x51",
            NO_READY,
            "20m",
            False,
            id="burst-then-recovery",
        ),
        pytest.param(
            "0+0x60", "0+0x5 360+60x54", "300+0x60", NO_READY, "30m", True, id="writer-failing"
        ),
        # A standby keeps the archiver statistics from its time as primary.
        pytest.param(
            "1+0x60",
            "0+0x5 360+0x54",
            "300+0x60",
            NO_READY,
            "30m",
            False,
            id="standby-keeps-an-old-failure",
        ),
        # A hung archive command fails nothing, so only the waiting segments show it.
        pytest.param(
            "0+0x60", "0+0x60", "300+0x60", HUNG_READY, "50m", True, id="hung-archive-command"
        ),
        # A quiet database archives nothing for hours and has no segment that waits.
        pytest.param(
            "0+0x60", "0+0x60", "300+0x60", NO_READY, "50m", False, id="quiet-database"
        ),
        pytest.param(
            "0+0x60",
            "0+0x60",
            "300+60x60",
            "0+0x10 3+0x50",
            "50m",
            False,
            id="backlog-while-archiving",
        ),
        pytest.param(
            "1+0x60", "0+0x60", "300+0x60", HUNG_READY, "50m", False, id="standby-ready-files"
        ),
    ],
)
def test_writer_wal_archive_failure_alerts_before_the_wal_volume_fills(
    tmp_path, in_recovery, failed_at, archived_at, ready, eval_time, fires
):
    """Page while the West writer cannot archive WAL, because WAL then stays on its volume."""
    documents = manifest_documents(ROOT / "postgis-regional-monitoring.yaml")
    monitor = manifest_resource(documents, "ServiceMonitor")
    keep = monitor["spec"]["endpoints"][0]["metricRelabelings"][0]["regex"]
    document = yaml.safe_load((ROOT / "postgis-regional-alerts.yaml").read_text())
    rule = next(
        item
        for group in document["spec"]["groups"]
        for item in group["rules"]
        if item.get("alert") == "IHVMapPostgresWALArchiveFailing"
    )
    assert rule["labels"]["severity"] == "critical"
    writer = {
        "namespace": "ihv-cenic",
        "service": "map-postgis-west-metrics",
        "pod": "map-postgis-west-recovery-20261002-3",
        "ihv_expected_role": "writer",
    }
    # A failing primary behind another metrics service must not page this West writer alert.
    other_service = {**writer, "service": "map-postgis-east-metrics"}
    series = {
        "cnpg_pg_replication_in_recovery": (in_recovery, "0+0x60"),
        "cnpg_pg_stat_archiver_last_failed_time": (failed_at, "360+60x60"),
        "cnpg_pg_stat_archiver_last_archived_time": (archived_at, "300+0x60"),
    }
    inputs = [
        {"series": promtool_series(name, labels), "values": values}
        for name, (own, foreign) in series.items()
        for labels, values in ((writer, own), (other_service, foreign))
    ] + [
        {
            "series": promtool_series(
                "cnpg_collector_pg_wal_archive_status", {**labels, "value": "ready"}
            ),
            "values": values,
        }
        for labels, values in ((writer, ready), (other_service, HUNG_READY))
    ]
    for name in (*series, "cnpg_collector_pg_wal_archive_status"):
        assert re.fullmatch(keep, name), name
    expected = (
        [
            {
                "exp_labels": {
                    **rule["labels"],
                    "namespace": "ihv-cenic",
                    "service": "map-postgis-west-metrics",
                },
                "exp_annotations": rule["annotations"],
            }
        ]
        if fires
        else []
    )
    replay_alert_rule(tmp_path, rule, inputs, expected, eval_time)
