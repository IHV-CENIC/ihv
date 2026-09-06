"""Contracts for the shared ThingsBoard and InfluxDB Prometheus alerts."""

from pathlib import Path

import yaml


ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "dashboard/monitoring/thingsboard-influxdb-alerts.yaml"
READ_PROXY_CONFIG = ROOT / "dashboard/influxdb/influx-read-proxy.configmap.yaml"


def _documents() -> list[dict[str, object]]:
    """Load the object documents from the monitoring manifest."""

    return [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]


def _rules() -> dict[str, dict[str, object]]:
    """Return every alert and recording rule, keyed by its name."""

    prometheus_rule = next(
        document for document in _documents() if document["kind"] == "PrometheusRule"
    )
    return {
        rule.get("alert", rule.get("record")): rule
        for group in prometheus_rule["spec"]["groups"]
        for rule in group["rules"]
    }


def test_both_influx_replicas_are_scraped_for_live_metrics() -> None:
    """Scrape both the primary and standby InfluxDB replicas for live metrics."""

    standby_service = next(
        document
        for document in _documents()
        if document["kind"] == "Service"
        and document["metadata"]["name"] == "ihv-influxdb-standby-metrics"
    )
    monitors = [document for document in _documents() if document["kind"] == "ServiceMonitor"]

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
        assert endpoint["metricRelabelings"][0]["regex"] == (
            "http_api_requests_total|storage_compactions_queued"
        )


def test_memory_alerts_use_limits_and_exact_warning_and_critical_thresholds() -> None:
    """Measure memory against the container limit at the exact warning threshold."""

    rules = _rules()
    recording = str(
        rules["ihv_nrp_thingsboard:container_memory_limit_utilization:ratio"]["expr"]
    )

    assert "container_memory_working_set_bytes" in recording
    assert "kube_pod_container_resource_limits" in recording
    assert 'resource="memory"' in recording
    assert "thingsboard-native-" in recording
    assert "thingsboard-dind-auto" not in recording
    assert "nrp-thingsboard-influxdb-influxdb2-0" in recording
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

    prometheus_rule = next(
        document for document in _documents() if document["kind"] == "PrometheusRule"
    )
    assert prometheus_rule["metadata"]["labels"] == {
        "app.kubernetes.io/part-of": "ihv-observability",
        "prometheus": "k8s",
        "role": "alert-rules",
    }

    for name, rule in _rules().items():
        if "alert" not in rule:
            continue
            assert rule["labels"] == {
                "namespace": "nrp-thingsboard",
                "runbook": "ihv-monitoring",
                "severity": rule["labels"]["severity"],
                "team": "ihv",
            }, name
        assert rule["labels"]["severity"] in {"warning", "critical"}
        assert {"summary", "description"} <= rule["annotations"].keys(), name
