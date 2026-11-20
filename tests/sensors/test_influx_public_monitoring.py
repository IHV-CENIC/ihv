"""Replay sustained throttling alerts using the real Prometheus rule evaluator."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from tests.support.native_image_context import unpack_native_context
from sensors.influxdb.public_api import deploy

ROOT = Path(__file__).resolve().parents[2]


def test_deployed_source_and_network_boundary() -> None:
    """Deploy precisely the tested source and permit no database except the standby."""
    objects = list(
        yaml.safe_load_all((ROOT / "sensors/influxdb/public_api/deployment.yaml").read_text())
    )
    spec = objects[0]["spec"]["template"]["spec"]
    (container,) = spec["containers"]
    assert "volumes" not in spec and "volumeMounts" not in container
    assert "/ihv-influx-public-api@sha256:" in container["image"]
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


def test_deploy_applies_the_bytes_validated_by_the_api(tmp_path, monkeypatch) -> None:
    """Keep an intervening checkout edit outside the validated apply."""
    manifest = tmp_path / "deployment.yaml"
    original = b"image: fixture@sha256:original\n"
    manifest.write_bytes(original)
    monkeypatch.setattr(deploy, "MANIFEST", manifest)
    calls = []

    def run(command, *, input, check):
        assert check
        calls.append((command, input))
        manifest.write_bytes(b"image: fixture@sha256:edited\n")

    monkeypatch.setattr(deploy.subprocess, "run", run)
    deploy.main()
    assert calls == [
        (["kubectl", "apply", "--dry-run=server", "-f", "-"], original),
        (["kubectl", "apply", "-f", "-"], original),
    ]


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


def test_image_context_includes_the_matching_sensor_inventory(tmp_path: Path) -> None:
    """Import the exact inventory from the native API image context."""
    context = unpack_native_context(tmp_path, "influx-public-api")
    program = (
        "import sys,json; sys.path.insert(0,sys.argv[1]); "
        "from sensors.influxdb.public_api.query import device_metadata; "
        "print(json.dumps(device_metadata('24e124126f015410')))"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", program, str(context)],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    metadata = json.loads(result.stdout)
    assert metadata["device_name"] == "EM500-CO2-915M-1"
    assert metadata["latitude"] == 38.461576282
    assert metadata["altitude_asl_m"] == 40.171
