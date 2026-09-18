"""Replay sustained throttling alerts using the real Prometheus rule evaluator."""

from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from sensors.influxdb.public_api.deploy import deployment_objects

ROOT = Path(__file__).resolve().parents[1]


def test_deployed_source_and_network_boundary() -> None:
    """Deploy precisely the tested source and permit no database except the standby."""
    objects = deployment_objects()
    config, deployment = objects[:2]
    assert config["immutable"] is True
    assert (
        config["data"]["server.py"]
        == (ROOT / "sensors/influxdb/public_api/server.py").read_text()
    )
    spec = deployment["spec"]["template"]["spec"]
    assert spec["volumes"][0]["configMap"]["name"] == config["metadata"]["name"]
    assert spec["automountServiceAccountToken"] is False
    assert spec["containers"][0]["envFrom"] == [
        {"secretRef": {"name": "ihv-influx-public-read"}}
    ]
    network = next(obj for obj in objects if obj["kind"] == "NetworkPolicy")
    assert network["spec"]["egress"][0]["to"] == [
        {"podSelector": {"matchLabels": {"app": "influxdb-standby"}}}
    ]
    ingress = next(obj for obj in objects if obj["kind"] == "Ingress")
    assert ingress["spec"]["rules"][0]["http"]["paths"][0]["path"] == "/anonymous/"


def test_sustained_throttling_and_recovery(tmp_path: Path) -> None:
    """One burst stays silent, sustained rejections fire, and stopped traffic recovers."""
    executable = shutil.which("promtool")
    if not executable:
        pytest.skip("promtool is required for PromQL replay")
    docs = list(
        yaml.safe_load_all((ROOT / "k8s/monitoring/influx-public-api.yaml").read_text())
    )
    spec = next(doc["spec"] for doc in docs if doc["kind"] == "PrometheusRule")
    rule = spec["groups"][0]["rules"][0]
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(yaml.safe_dump(spec))
    expected = {"exp_labels": rule["labels"], "exp_annotations": rule["annotations"]}
    metric = 'ihv_influx_public_requests_total{namespace="nrp-thingsboard",status="429"}'

    def checks(minutes: str, alerts: list[dict]) -> dict:
        """Build one expected alert transition for the replay."""
        return {"eval_time": minutes, "alertname": rule["alert"], "exp_alerts": alerts}

    tests = {
        "rule_files": [str(rules_path)],
        "evaluation_interval": "1m",
        "tests": [
            {
                "interval": "1m",
                "input_series": [{"series": metric, "values": "0 100+0x20"}],
                "alert_rule_test": [checks("6m", []), checks("15m", [])],
            },
            {
                "interval": "1m",
                "input_series": [{"series": metric, "values": "0+10x20 200+0x10"}],
                "alert_rule_test": [
                    checks("10m", []),
                    checks("16m", [expected]),
                    checks("30m", []),
                ],
            },
        ],
    }
    test_path = tmp_path / "test.yaml"
    test_path.write_text(yaml.safe_dump(tests))
    result = subprocess.run(
        [executable, "test", "rules", str(test_path)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
