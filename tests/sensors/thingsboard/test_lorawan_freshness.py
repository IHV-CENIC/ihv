"""Verify the ThingsBoard LoRaWAN freshness query, its scrape, and its alert behavior."""

from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource

ROOT = Path(__file__).parents[3]
NATIVE = ROOT / "sensors/thingsboard/k8s/native"
QUERIES = NATIVE / "00-postgres-monitoring.yaml"
ALERTS = NATIVE / "lorawan-freshness-alerts.yaml"
METRIC = "cnpg_ihv_thingsboard_lorawan_newest_reading_timestamp_seconds"


def _freshness_query() -> dict:
    """Return the one CloudNativePG custom query from the freshness ConfigMap."""

    config = manifest_resource(
        manifest_documents(QUERIES), "ConfigMap", "thingsboard-native-postgres-monitoring"
    )
    (query,) = yaml.safe_load(config["data"]["queries"]).values()
    return query


def test_primary_exports_the_newest_lorawan_reading_and_prometheus_keeps_it():
    """Only the West primary runs the query, and the ServiceMonitor keeps both series."""

    config = manifest_resource(
        manifest_documents(QUERIES), "ConfigMap", "thingsboard-native-postgres-monitoring"
    )
    assert config["metadata"]["labels"]["cnpg.io/reload"] == "true"
    query = _freshness_query()
    assert query["primary"] is True
    assert query["target_databases"] == ["thingsboard"]
    assert "dictionary.key = 'f_cnt'" in query["query"]
    assert [next(iter(metric)) for metric in query["metrics"]] == [
        "newest_reading_timestamp_seconds",
        "devices",
    ]

    cluster = manifest_resource(
        manifest_documents(NATIVE / "00-postgres.yaml"),
        "Cluster",
        "thingsboard-native-postgres",
    )
    # A merge patch replaces the list, so the operator's default queries stay listed.
    assert cluster["spec"]["monitoring"]["customQueriesConfigMap"] == [
        {"name": "cnpg-default-monitoring", "key": "queries"},
        {"name": "thingsboard-native-postgres-monitoring", "key": "queries"},
    ]

    monitor = manifest_resource(
        manifest_documents(ROOT / "sensors/thingsboard/k8s/regional/postgres-monitoring.yaml"),
        "ServiceMonitor",
    )
    (keep,) = monitor["spec"]["endpoints"][0]["metricRelabelings"]
    for name in (METRIC, "cnpg_ihv_thingsboard_lorawan_devices"):
        assert re.fullmatch(keep["regex"], name), name


def test_restore_creates_the_query_before_the_cluster_and_grants_its_tables():
    """A restored cluster finds its query ConfigMap, and the exporter can read the tables.

    pg_restore --no-privileges drops grants, so the script grants the tables after the
    ThingsBoard migration and before the application starts.
    """

    script = (NATIVE / "stage_from_backup.sh").read_text()
    assert script.index('kubectl apply -f "$manifest_dir/00-postgres-monitoring.yaml"') < (
        script.index('kubectl apply -f "$manifest_dir/00-postgres.yaml"')
    )

    read_tables = set(re.findall(r"\b(?:FROM|JOIN)\s+(\S+)", _freshness_query()["query"]))
    (granted,) = re.findall(r"GRANT SELECT ON (.+?) TO cnpg_metrics_exporter;", script)
    assert read_tables == {table.strip() for table in granted.split(",")}
    grant = script.index("TO cnpg_metrics_exporter;")
    assert script.index("Upgrade finished successfully") < grant
    assert grant < script.index('kubectl apply -f "$manifest_dir/04-application.yaml"')


@pytest.mark.parametrize(
    ("name", "values", "alert", "eval_time", "expected"),
    [
        # The newest reading follows the clock, so ThingsBoard stores current data.
        ("fresh", "0+60x60", "IHVThingsBoardLoRaWANStale", "60m", 0),
        # Storage stops at 10 minutes. The age passes 30 minutes at 40 minutes, and the
        # alert fires after five more minutes.
        ("stale pending", "0+60x10 600+0x50", "IHVThingsBoardLoRaWANStale", "45m", 0),
        ("stale firing", "0+60x10 600+0x50", "IHVThingsBoardLoRaWANStale", "47m", 1),
        # The replay catches up, and the alert clears.
        ("recovered", "0+60x10 600+0x40 3060+60x10", "IHVThingsBoardLoRaWANStale", "60m", 0),
        ("missing pending", None, "IHVThingsBoardLoRaWANFreshnessMissing", "9m", 0),
        ("missing firing", None, "IHVThingsBoardLoRaWANFreshnessMissing", "11m", 1),
        ("present", "0+60x60", "IHVThingsBoardLoRaWANFreshnessMissing", "30m", 0),
    ],
)
def test_alerts_fire_on_stale_or_missing_lorawan_data(
    tmp_path, name, values, alert, eval_time, expected
):
    """Replay the exporter series through the actual rules with promtool."""

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for the freshness alert replay"
    rule = manifest_resource(
        manifest_documents(ALERTS), "PrometheusRule", "ihv-thingsboard-lorawan-freshness"
    )
    rules = tmp_path / "rules.yaml"
    rules.write_text(yaml.safe_dump({"groups": rule["spec"]["groups"]}))
    series = (
        []
        if values is None
        else [
            {
                "series": (
                    f'{METRIC}{{namespace="nrp-thingsboard",pod="thingsboard-native-postgres-5"}}'
                ),
                "values": values,
            }
        ]
    )
    replay = tmp_path / "replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "rule_files": [str(rules)],
                "evaluation_interval": "30s",
                "tests": [
                    {
                        "name": name,
                        "interval": "1m",
                        "input_series": series,
                        "promql_expr_test": [
                            {
                                "expr": (
                                    f'count(ALERTS{{alertname="{alert}",alertstate="firing"}})'
                                    " or vector(0)"
                                ),
                                "eval_time": eval_time,
                                "exp_samples": [{"labels": "{}", "value": expected}],
                            }
                        ],
                    }
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
