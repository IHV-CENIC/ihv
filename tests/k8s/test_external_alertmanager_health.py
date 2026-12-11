"""Exercise external Alertmanager health through real bounded HTTP requests."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import copy
import shutil
import subprocess
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from k8s.monitoring import external_cluster_monitor as monitor
from tests.support.http_server_support import serving


@contextmanager
def _server(alert_payload):
    """Serve public health and Prometheus responses without a production dependency."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query).get("query", [""])[0]
            requests.append((parsed.path, query))
            if parsed.path == "/healthy":
                body = b"Prometheus Server is Healthy."
            elif parsed.path == "/generic":
                body = b"<html>unrelated application</html>"
            elif parsed.path == "/ready":
                body = b"OK\n"
            elif "alertmanager-main" in query:
                body = (
                    alert_payload.encode()
                    if isinstance(alert_payload, str)
                    else json.dumps(alert_payload).encode()
                )
            else:
                value = "0" if query == monitor.DEFAULT_RULE_FAILURE_QUERY else "15"
                body = json.dumps(_payload(value)).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler)) as server:
        yield f"http://127.0.0.1:{server.server_port}", requests


def _payload(value):
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [{"metric": {}, "value": [1000, value]}],
        },
    }


def _config(tmp_path: Path, base: str, health_path=None):
    return monitor.ClusterMonitorConfig(
        prometheus_health_url=base + "/healthy",
        prometheus_query_url=base + "/query",
        alertmanager_health_url=base + health_path if health_path else None,
        request_timeout_seconds=2,
        rule_evaluation_max_age_seconds=120,
        email_bridge_max_age_seconds=420,
        failure_confirmations=2,
        recovery_confirmations=3,
        state_file=tmp_path / "unused-state.json",
    )


def test_default_uses_readiness_metrics_and_keeps_explicit_http_override(monkeypatch):
    """Use Prometheus readiness by default, and use a health URL only when one is set."""
    monkeypatch.delenv("IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL", raising=False)
    assert monitor.ClusterMonitorConfig.from_environment().alertmanager_health_url is None
    monkeypatch.setenv("IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL", "https://example.test/-/ready")
    assert (
        monitor.ClusterMonitorConfig.from_environment().alertmanager_health_url
        == "https://example.test/-/ready"
    )


def test_generic_http_success_does_not_qualify_alertmanager(tmp_path):
    """Fail Alertmanager health when the health URL answers 200 with a body other than OK."""
    with _server(_payload("1")) as (base, _):
        checks = monitor.collect_checks(_config(tmp_path, base, "/generic"))
    assert not next(c for c in checks if c.name == "alertmanager-health").ok


@pytest.mark.parametrize(
    ("payload", "healthy"),
    [
        (_payload("1"), True),
        (_payload("0"), False),
        (_payload("NaN"), False),
        (_payload("+Inf"), False),
        (_payload(True), False),
        (
            {
                "status": "success",
                "data": {"resultType": "vector", "result": [{"value": [False, "1"]}]},
            },
            False,
        ),
        ("OK", False),
        ("<html>unrelated application</html>", False),
        ({"status": "error", "error": "query failed"}, False),
        ({"status": "success", "data": {"resultType": "vector", "result": []}}, False),
    ],
)
def test_readiness_probe_validates_prometheus_response(tmp_path, payload, healthy):
    """Pass the readiness check only on a valid Prometheus vector whose value is exactly 1."""
    with _server(payload) as (base, requests):
        config = _config(tmp_path, base)
        checks = monitor.collect_checks(config)
    result = next(c for c in checks if c.name == "alertmanager-health")
    assert result.ok is healthy
    assert any(path == "/query" and "alertmanager-main" in query for path, query in requests)
    assert all(c.ok for c in checks if c.name != "alertmanager-health")
    assert not config.state_file.exists()


def test_explicit_readiness_http_success_is_supported(tmp_path):
    """Pass Alertmanager health when a set health URL answers OK."""
    with _server(_payload("1")) as (base, _):
        checks = monitor.collect_checks(_config(tmp_path, base, "/ready"))
    assert all(c.ok for c in checks)


def test_empty_http_override_is_rejected(monkeypatch):
    """Reject an empty Alertmanager health URL setting instead of using the default."""
    monkeypatch.setenv("IHV_EXTERNAL_ALERTMANAGER_HEALTH_URL", "")
    with pytest.raises(ValueError):
        monitor.ClusterMonitorConfig.from_environment()


def test_replica_and_freshness_conditions_with_real_prometheus(tmp_path):
    """Replay healthy, absent, stale, unready and mismatched replica inventories."""
    promtool = shutil.which("promtool")
    assert promtool is not None, "promtool is required for Alertmanager health verification"
    baseline = []
    for ordinal in range(3):
        pod = f"alertmanager-main-{ordinal}"
        for metric in (
            f'up{{namespace="monitoring",service="alertmanager-main",container="alertmanager",pod="{pod}"}}',
            f'kube_pod_status_ready{{namespace="monitoring",condition="true",pod="{pod}"}}',
        ):
            baseline.append({"series": metric, "values": "1+0x5"})
    cases = [("healthy", baseline, 1), ("empty", [], 0)]
    cases.append(("missing process", baseline[1:], 0))
    cases.append(("missing readiness", [x for i, x in enumerate(baseline) if i != 1], 0))
    for index, name in ((0, "process down"), (1, "pod unready")):
        series = copy.deepcopy(baseline)
        series[index]["values"] = "0+0x5"
        cases.append((name, series, 0))
        series = copy.deepcopy(baseline)
        series[index]["values"] = "1 _ _ _ _ _"
        cases.append((name + " stale", series, 0))
    mismatched = copy.deepcopy(baseline)
    mismatched[1]["series"] = mismatched[1]["series"].replace(
        "alertmanager-main-0", "alertmanager-main-3"
    )
    cases.append(("mismatched identities", mismatched, 0))
    extra = [
        {**row, "series": row["series"].replace("alertmanager-main-0", "alertmanager-main-3")}
        for row in baseline[:2]
    ]
    cases.append(("unexpected fourth replica", baseline + extra, 0))
    cases.append(("only two replicas", baseline[2:], 0))
    unrelated = [
        {
            **row,
            "series": row["series"].replace('namespace="monitoring"', 'namespace="unrelated"'),
        }
        for row in baseline
    ]
    cases.append(("unrelated namespace", baseline + unrelated, 1))
    query = monitor._alertmanager_readiness_query(_config(tmp_path, "http://unused.test"))
    replay = tmp_path / "health-replay.yaml"
    replay.write_text(
        yaml.safe_dump(
            {
                "evaluation_interval": "1m",
                "tests": [
                    {
                        "name": name,
                        "interval": "1m",
                        "input_series": series,
                        "promql_expr_test": [
                            {
                                "expr": query,
                                "eval_time": "3m",
                                "exp_samples": [{"labels": "{}", "value": expected}],
                            }
                        ],
                    }
                    for name, series, expected in cases
                ],
            }
        )
    )
    result = subprocess.run(
        [promtool, "test", "rules", str(replay)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
