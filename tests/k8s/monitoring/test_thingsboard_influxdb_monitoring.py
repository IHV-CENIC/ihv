"""Contracts for the shared ThingsBoard and InfluxDB Prometheus alerts."""

from pathlib import Path
import re

import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource


ROOT = Path(__file__).parents[3]
MANIFEST = ROOT / "k8s/monitoring/thingsboard-influxdb-alerts.yaml"
READ_PROXY_CONFIG = ROOT / "sensors/influxdb/influx-read-proxy.configmap.yaml"


def _rules() -> dict[str, dict[str, object]]:
    """Return every alert and recording rule, keyed by its name."""

    prometheus_rule = manifest_resource(MANIFEST, "PrometheusRule")
    return {
        rule.get("alert", rule.get("record")): rule
        for group in prometheus_rule["spec"]["groups"]
        for rule in group["rules"]
    }


def test_both_influx_replicas_are_scraped_for_live_metrics() -> None:
    """Scrape both the primary and standby InfluxDB replicas for live metrics."""

    standby_service = manifest_resource(MANIFEST, "Service", "ihv-influxdb-standby-metrics")
    monitors = [
        document
        for document in manifest_documents(MANIFEST)
        if document["kind"] == "ServiceMonitor"
    ]

    assert standby_service["spec"]["selector"] == {"app": "influxdb-standby"}
    assert standby_service["spec"]["ports"] == [
        {"name": "http", "port": 80, "targetPort": 8086, "protocol": "TCP"}
    ]
    assert {monitor["metadata"]["name"] for monitor in monitors} == {
        "ihv-influxdb-primary",
        "ihv-influxdb-standby",
    }
    assert {monitor["spec"]["endpoints"][0]["path"] for monitor in monitors} == {"/metrics"}
    assert {monitor["spec"]["endpoints"][0]["port"] for monitor in monitors} == {"http"}
    for monitor in monitors:
        assert monitor["metadata"]["labels"]["prometheus"] == "k8s"
        endpoint = monitor["spec"]["endpoints"][0]
        assert endpoint["interval"] == "30s"
        assert endpoint["scrapeTimeout"] == "10s"
        pattern = endpoint["metricRelabelings"][0]["regex"]
        for name in ("http_api_requests_total", "storage_compactions_queued"):
            assert re.fullmatch(pattern, name)
        if monitor["metadata"]["name"] == "ihv-influxdb-standby":
            for name in (
                "go_goroutines",
                "go_threads",
                "go_info",
                "go_memstats_heap_alloc_bytes",
                "go_memstats_heap_inuse_bytes",
                "go_gc_duration_seconds_sum",
                "go_gc_duration_seconds_count",
                "http_api_request_duration_seconds_sum",
                "http_api_request_duration_seconds_count",
            ):
                assert re.fullmatch(pattern, name), name
            assert not re.fullmatch(pattern, "http_api_request_duration_seconds_bucket")
            assert not re.fullmatch(pattern, "unreviewed_sensor_value")


def test_memory_alerts_use_limits_and_exact_warning_and_critical_thresholds() -> None:
    """Measure memory against the container limit at the exact warning threshold."""

    rules = _rules()
    recording = str(
        rules["ihv_nrp_thingsboard:container_memory_limit_utilization:ratio"]["expr"]
    )

    assert "container_memory_working_set_bytes" in recording
    assert "kube_pod_container_resource_limits" in recording
    assert 'resource="memory"' in recording
    assert 'namespace=~"ihv-cenic|nrp-thingsboard"' in recording
    assert "ihv:pod_memory_eligible:bytes" in recording
    assert "pod=~" not in recording
    assert rules["IHVWorkloadMemoryWarning"]["for"] == "5m"
    assert ">= 0.70" in str(rules["IHVWorkloadMemoryWarning"]["expr"])
    assert "< 0.85" in str(rules["IHVWorkloadMemoryWarning"]["expr"])
    assert rules["IHVWorkloadMemoryCritical"]["for"] == "2m"
    assert ">= 0.85" in str(rules["IHVWorkloadMemoryCritical"]["expr"])


def test_read_proxy_uses_one_worker_with_its_fractional_cpu_limit() -> None:
    """Do not multiply idle Nginx memory by a high-core node's CPU topology."""
    config_map = yaml.safe_load(READ_PROXY_CONFIG.read_text())
    nginx_config = config_map["data"]["nginx.conf"]

    assert "worker_processes 1;" in nginx_config
    assert "worker_processes auto;" not in nginx_config


def test_lifecycle_alerts_detect_oom_eviction_and_any_restart() -> None:
    """Alert on an OOM kill, an eviction, and any container restart in ten minutes."""

    rules = _rules()

    assert 'reason="OOMKilled"' in str(rules["IHVWorkloadOOMKilled"]["expr"])
    assert 'reason="Evicted"' in str(rules["IHVWorkloadEvicted"]["expr"])
    restart_expression = str(rules["IHVWorkloadRestarted"]["expr"])
    for alert_name in ("IHVWorkloadOOMKilled", "IHVWorkloadEvicted"):
        assert "thingsboard-dind-auto" not in str(rules[alert_name]["expr"])
    assert "thingsboard-dind-auto" not in restart_expression
    assert "kube_pod_container_status_restarts_total" in restart_expression
    assert "increase(" in restart_expression
    assert "[10m]" in restart_expression


def test_influx_alerts_cover_query_errors_compaction_backlog_and_scrape_loss() -> None:
    """Alert on query errors, a compaction backlog, and a missing or down scrape."""

    rules = _rules()
    query_recording = str(rules["ihv_nrp_thingsboard:influxdb_query_5xx:increase5m"]["expr"])
    compaction_recording = str(
        rules["ihv_nrp_thingsboard:influxdb_compactions_queued:sum"]["expr"]
    )

    assert "http_api_requests_total" in query_recording
    assert 'path="/api/v2/query"' in query_recording
    assert 'status="5XX"' in query_recording
    assert "0 * max by (namespace, pod, service)" in query_recording
    assert "storage_compactions_queued" in compaction_recording
    assert "absent(up{" in str(rules["IHVInfluxDBMetricsMissing"]["expr"])
    assert "up{" in str(rules["IHVInfluxDBMetricsScrapeDown"]["expr"])
    assert "ihv-influxdb-standby-metrics" in str(rules["IHVInfluxDBMetricsScrapeDown"]["expr"])
    assert ">= 3" in str(rules["IHVInfluxDBQueryErrorsCritical"]["expr"])
    assert ">= 20" in str(rules["IHVInfluxDBCompactionQueueCritical"]["expr"])


def test_every_alert_has_routing_labels_and_operator_context() -> None:
    """Give the PrometheusRule its selector labels so the operator picks it up."""

    prometheus_rule = manifest_resource(MANIFEST, "PrometheusRule")
    assert prometheus_rule["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "ihv-observability",
        "prometheus": "k8s",
        "role": "alert-rules",
    }

    for name, rule in _rules().items():
        if "alert" not in rule:
            continue
        expected = {
            "runbook": "ihv-monitoring",
            "severity": rule["labels"]["severity"],
            "team": "ihv",
        }
        # These two resource alerts inherit each result's owned namespace.
        if name not in {"IHVWorkloadMemoryWarning", "IHVWorkloadMemoryCritical"}:
            expected["namespace"] = "nrp-thingsboard"
        assert expected.items() <= rule["labels"].items(), name
        assert rule["labels"]["severity"] in {"warning", "critical"}
        assert {"summary", "description"} <= rule["annotations"].keys(), name


def test_cache_backed_memory_warning_with_real_prometheus(tmp_path: Path) -> None:
    """Replay cache growth and preserve pressure and missing-metric alerts.

    Kafka and CNPG use one paired estimate. It clears the warning for both, and the
    critical alert only for CNPG. Spilo TimescaleDB standbys keep the full working set.
    """
    import shutil
    import subprocess

    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required to execute the PromQL regression cases"
    rules = manifest_resource(MANIFEST, "PrometheusRule")
    rule_file = tmp_path / "rules.yaml"
    resource_rules = yaml.safe_load(
        (ROOT / "k8s/monitoring/pod-resource-alerts.yaml").read_text()
    )
    rule_file.write_text(
        yaml.safe_dump({"groups": resource_rules["spec"]["groups"] + rules["spec"]["groups"]})
    )
    database = "thingsboard-timescaledb-0"
    broker = "thingsboard-native-kafka-1"
    # CNPG instance Pods run the bootstrap-controller init container. Spilo Pods do not.
    replica = "thingsboard-native-postgres-1"
    standby = "thingsboard-timescaledb-east-0"
    cases = [
        ("database cache", database, "postgres", [(0, "a", 6132244480, 4249366528)], 0, 0),
        ("database pressure", database, "postgres", [(0, "a", 6500000000, 100000000)], 1, 0),
        ("missing database cache", database, "postgres", [(0, "a", 6500000000, None)], 1, 0),
        (
            "critical database cache",
            database,
            "postgres",
            [(0, "a", 7800000000, 5000000000)],
            0,
            1,
        ),
        ("Kafka cache", broker, "kafka", [(0, "a", 2500000000, 900000000)], 0, 0),
        ("Kafka pressure", broker, "kafka", [(0, "a", 2500000000, 100000000)], 1, 0),
        ("Kafka cache absent", broker, "kafka", [(0, "a", 2500000000, None)], 1, 0),
        (
            "Kafka other cgroup cache",
            broker,
            "kafka",
            [(0, "a", 2500000000, None), (1, "a", None, 900000000)],
            1,
            0,
        ),
        (
            "Kafka cache exceeds working set",
            broker,
            "kafka",
            [(0, "a", 2500000000, 2600000000)],
            1,
            0,
        ),
        (
            "Kafka overlapping cgroups",
            broker,
            "kafka",
            [(0, "a", 2500000000, 900000000), (1, "a", 2400000000, 900000000)],
            1,
            0,
        ),
        (
            "Kafka same cgroup with two valid sources",
            broker,
            "kafka",
            [(0, "a", 2500000000, 900000000), (0, "b", 2400000000, 900000000)],
            0,
            0,
        ),
        (
            "Kafka preserves pressure from one source",
            broker,
            "kafka",
            [(0, "a", 2500000000, 100000000), (0, "b", 2400000000, 900000000)],
            1,
            0,
        ),
        (
            "Kafka requires cache from every working-set source",
            broker,
            "kafka",
            [(0, "a", 2500000000, None), (0, "b", 2400000000, 900000000)],
            1,
            0,
        ),
        (
            "Kafka rejects stale cache",
            broker,
            "kafka",
            [(0, "a", 2500000000, "900000000" + " _" * 12)],
            1,
            0,
        ),
        ("critical Kafka cache", broker, "kafka", [(0, "a", 2900000000, 950000000)], 0, 1),
        ("CNPG cache", replica, "postgres", [(0, "a", 6500000000, 4000000000)], 0, 0),
        ("CNPG pressure", replica, "postgres", [(0, "a", 6500000000, 100000000)], 1, 0),
        # December 15: 91.6% of the limit, nearly all of it active file cache.
        (
            "critical CNPG cache",
            replica,
            "postgres",
            [(0, "a", 7870000000, 7330000000)],
            0,
            0,
        ),
        (
            "critical CNPG pressure",
            replica,
            "postgres",
            [(0, "a", 7870000000, 100000000)],
            0,
            1,
        ),
        ("critical CNPG no cache", replica, "postgres", [(0, "a", 7870000000, None)], 0, 1),
        # The estimate clears an alert only below the warning threshold, so no band is silent.
        (
            "critical CNPG estimate in the warning band",
            replica,
            "postgres",
            [(0, "a", 7870000000, 1500000000)],
            0,
            1,
        ),
        (
            "Spilo standby cache",
            standby,
            "postgres",
            [(0, "a", 6500000000, 4000000000)],
            1,
            0,
        ),
        (
            "critical Spilo standby cache",
            standby,
            "postgres",
            [(0, "a", 7870000000, 7330000000)],
            0,
            1,
        ),
    ]
    tests = []
    for name, pod, container, samples, warning, critical in cases:
        labels = f'namespace="nrp-thingsboard",pod="{pod}",container="{container}"'
        request, limit = (3, 3) if container == "kafka" else (4, 8)
        series = [
            {
                "series": (
                    f"kube_pod_container_resource_limits{{{labels},"
                    'resource="memory",unit="byte"}'
                ),
                "values": f"{limit * 2**30}+0x12",
            },
            {
                "series": (
                    'kube_pod_status_phase{namespace="nrp-thingsboard",'
                    f'pod="{pod}",phase="Running"}}'
                ),
                "values": "1+0x12",
            },
            {
                "series": (
                    f'kube_pod_container_resource_requests{{{labels},resource="memory"}}'
                ),
                "values": f"{request * 2**30}+0x12",
            },
        ]
        if pod == replica:
            series.append(
                {
                    "series": (
                        'kube_pod_init_container_info{namespace="nrp-thingsboard",'
                        f'pod="{pod}",container="bootstrap-controller"}}'
                    ),
                    "values": "1+0x12",
                }
            )
        for cgroup, source, working_set, active_file in samples:
            cgroup_labels = f'{labels},image="{container}",id="/{cgroup}",job="{source}"'
            for metric, value in (
                ("container_memory_working_set_bytes", working_set),
                ("container_memory_total_active_file_bytes", active_file),
            ):
                if value is not None:
                    series.append(
                        {
                            "series": f"{metric}{{{cgroup_labels}}}",
                            "values": f"{value}+0x12" if isinstance(value, int) else value,
                        }
                    )
        tests.append(
            {
                "name": name,
                "interval": "30s",
                "input_series": series,
                "promql_expr_test": [
                    {
                        "expr": (
                            f'count(ALERTS{{alertname="{alert}",alertstate="firing"}})'
                            " or vector(0)"
                        ),
                        "eval_time": "6m",
                        "exp_samples": [{"labels": "{}", "value": expected}],
                    }
                    for alert, expected in (
                        ("IHVWorkloadMemoryWarning", warning),
                        ("IHVWorkloadMemoryCritical", critical),
                    )
                ],
            }
        )
    test_file = tmp_path / "test.yaml"
    test_file.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rule_file)], "evaluation_interval": "30s", "tests": tests}
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(test_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_oom_alert_expires_by_termination_time(tmp_path: Path) -> None:
    """A retained OOM reason expires while a recent kill still triggers the alert."""
    import shutil
    import subprocess

    promtool = shutil.which("promtool")
    assert promtool is not None
    rule = _rules()["IHVWorkloadOOMKilled"]
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(yaml.safe_dump({"groups": [{"name": "oom", "rules": [rule]}]}))
    labels = (
        'namespace="nrp-thingsboard",pod="nrp-thingsboard-influxdb-influxdb2-0",'
        'container="influxdb2",uid="current"'
    )
    reason = f'kube_pod_container_status_last_terminated_reason{{{labels},reason="OOMKilled"}}'
    timestamp = f"kube_pod_container_status_last_terminated_timestamp{{{labels}}}"
    tests = []
    for name, reason_values, timestamp_values, eval_time, fires in [
        ("recent", "1+0x600", "17101+0x600", "5h", True),
        ("expired", "1+0x600", "17099+0x600", "5h", False),
        ("old reason remains visible", "1+0x600", "3600+0x600", "5h", False),
        ("different termination", "0+0x600", "17970+0x600", "5h", False),
        (
            "old OOM followed by ordinary exit",
            "1+0x598 0+0x20",
            "3600+0x598 17970+0x20",
            "5h",
            False,
        ),
        (
            "recent OOM followed by ordinary exit",
            "1+0x598 0+0x20",
            "17400+0x598 17970+0x20",
            "5h",
            True,
        ),
        (
            "recent OOM expires after ordinary exit",
            "1+0x598 0+0x20",
            "17400+0x598 17970+0x20",
            "5h6m",
            False,
        ),
    ]:
        expected = []
        if fires:
            expected = [
                {
                    "exp_labels": {
                        "namespace": "nrp-thingsboard",
                        "pod": "nrp-thingsboard-influxdb-influxdb2-0",
                        "container": "influxdb2",
                        "uid": "current",
                        "reason": "OOMKilled",
                        "runbook": "ihv-monitoring",
                        "severity": "critical",
                        "team": "ihv",
                    },
                    "exp_annotations": {
                        "summary": "IHV workload was OOM-killed",
                        "description": (
                            "nrp-thingsboard-influxdb-influxdb2-0/influxdb2 "
                            "reported OOMKilled during the last 15 minutes."
                        ),
                    },
                }
            ]
        tests.append(
            {
                "name": name,
                "interval": "30s",
                "input_series": [
                    {"series": reason, "values": reason_values},
                    {"series": timestamp, "values": timestamp_values},
                ],
                "alert_rule_test": [
                    {
                        "eval_time": eval_time,
                        "alertname": "IHVWorkloadOOMKilled",
                        "exp_alerts": expected,
                    }
                ],
            }
        )
    replay = tmp_path / "replay.yaml"
    replay.write_text(yaml.safe_dump({"rule_files": [str(rules_path)], "tests": tests}))
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_standby_probe_warning_with_real_prometheus(tmp_path: Path) -> None:
    """Repeated standby liveness failures warn while unrelated probes stay separate."""
    import shutil
    import subprocess

    executable = shutil.which("promtool")
    assert executable is not None, "promtool is required for PromQL replay"
    rule = _rules()["IHVInfluxStandbyProbeFailures"]
    assert rule["labels"]["runbook"] == "ihv-monitoring"
    rules_path = tmp_path / "probe-rules.yaml"
    rules_path.write_text(yaml.safe_dump({"groups": [{"name": "probes", "rules": [rule]}]}))
    expected = {"exp_labels": rule["labels"], "exp_annotations": rule["annotations"]}
    scenarios = [
        ("nrp-thingsboard", "influxdb-standby-0", "Liveness", "0 1 2 3 3+0x10", [expected]),
        ("nrp-thingsboard", "influxdb-standby-0", "Liveness", "0 1 1 1 1+0x10", []),
        ("nrp-thingsboard", "other-pod", "Liveness", "0+1x14", []),
        ("other-namespace", "influxdb-standby-0", "Liveness", "0+1x14", []),
        ("nrp-thingsboard", "influxdb-standby-0", "Readiness", "0+1x14", []),
    ]
    tests = []
    for namespace, pod, kind, values, alerts in scenarios:
        series = (
            f'prober_probe_total{{namespace="{namespace}",pod="{pod}",'
            f'probe_type="{kind}",result="failed"}}'
        )
        tests.append(
            {
                "interval": "1m",
                "input_series": [{"series": series, "values": values}],
                "alert_rule_test": [
                    {"eval_time": "3m", "alertname": rule["alert"], "exp_alerts": alerts},
                    {
                        "eval_time": "12m",
                        "alertname": rule["alert"],
                        "exp_alerts": [],
                    },
                ],
            }
        )
    path = tmp_path / "probe-tests.yaml"
    path.write_text(
        yaml.safe_dump(
            {"rule_files": [str(rules_path)], "evaluation_interval": "1m", "tests": tests}
        )
    )
    result = subprocess.run(
        [executable, "test", "rules", str(path)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
