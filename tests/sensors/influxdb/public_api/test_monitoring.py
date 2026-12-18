"""Replay sustained throttling alerts using the real Prometheus rule evaluator."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import yaml

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    manifest_documents,
    manifest_resource,
    pod_spec_of,
)
from tests.support.native_image_context import unpack_native_context
from common.io import kubectl
from sensors.influxdb.public_api import deploy

ROOT = Path(__file__).resolve().parents[4]


def test_deployed_source_and_network_boundary() -> None:
    """Deploy precisely the tested source and permit no database except the standby."""
    objects = manifest_documents(ROOT / "sensors/influxdb/public_api/deployment.yaml")
    spec = pod_spec_of(objects[0])
    (container,) = spec["containers"]
    assert "volumes" not in spec and "volumeMounts" not in container
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-influx-public-api")
    assert spec["automountServiceAccountToken"] is False
    assert spec["containers"][0]["envFrom"] == [
        {"secretRef": {"name": "ihv-influx-public-read"}}
    ]
    network = manifest_resource(objects, "NetworkPolicy")
    assert network["spec"]["egress"][0]["to"] == [
        {"podSelector": {"matchLabels": {"app": "influxdb-standby"}}}
    ]
    ingress = manifest_resource(objects, "Ingress")
    assert ingress["spec"]["rules"][0]["http"]["paths"][0]["path"] == "/anonymous/"


def test_deploy_applies_the_text_validated_by_the_api(tmp_path, monkeypatch, capsys) -> None:
    """Keep an intervening checkout edit outside the validated apply."""
    manifest = tmp_path / "deployment.yaml"
    original = "image: fixture@sha256:original\n"
    manifest.write_text(original)
    monkeypatch.setattr(deploy, "MANIFEST", manifest)
    calls = []

    def run_text_command(command, *, input_text=None, timeout=None):
        calls.append((command, input_text))
        manifest.write_text("image: fixture@sha256:edited\n")
        return subprocess.CompletedProcess(command, 0, "deployment configured\n", "")

    monkeypatch.setattr(kubectl, "run_text_command", run_text_command)
    assert deploy.main() == 0
    assert calls == [
        (["kubectl", "apply", "--dry-run=server", "-f", "-"], original),
        (["kubectl", "apply", "-f", "-"], original),
    ]
    assert capsys.readouterr().out == "deployment configured\n" * 2


def test_deploy_stops_after_a_rejected_dry_run_with_all_error_text(
    tmp_path, monkeypatch, capsys
) -> None:
    """Never apply a manifest that server validation rejected."""
    manifest = tmp_path / "deployment.yaml"
    manifest.write_text("kind: Deployment\n")
    monkeypatch.setattr(deploy, "MANIFEST", manifest)
    calls = []
    errors = 'Error from server: "first" is invalid\nError from server: "second" is invalid\n'

    def run_text_command(command, *, input_text=None, timeout=None):
        calls.append(command)
        return subprocess.CompletedProcess(command, 1, "", errors)

    monkeypatch.setattr(kubectl, "run_text_command", run_text_command)
    assert deploy.main() == 1
    assert calls == [["kubectl", "apply", "--dry-run=server", "-f", "-"]]
    assert capsys.readouterr() == ("", errors)


def test_sustained_throttling_and_recovery(tmp_path: Path) -> None:
    """One burst stays silent, sustained rejections fire, and stopped traffic recovers."""
    executable = shutil.which("promtool")
    assert executable is not None, "promtool is required for PromQL replay"
    rule_set = manifest_resource(
        ROOT / "k8s/monitoring/influx-public-api.yaml", "PrometheusRule"
    )
    spec = rule_set["spec"]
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
