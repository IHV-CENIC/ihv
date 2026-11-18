"""Regression coverage for the Weather.gov collector deployment owner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from sensors.transport import kubectl_transport
from sensors.thingsboard import weather_gov_sync_deployment as sync_deployment


def test_hourly_sync_manifest_uses_image_and_private_secret() -> None:
    """Keep the deployed collector bounded, non-root, and package-complete."""
    manifest_path = Path("sensors/thingsboard/k8s/weather-gov-observation-sync.yaml")
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

    assert manifest["kind"] == "CronJob"
    assert manifest["metadata"]["name"] == "ihv-weather-gov-observation-sync"
    assert manifest["spec"]["suspend"] is False
    assert manifest["spec"]["schedule"] == "15 * * * *"
    assert manifest["spec"]["concurrencyPolicy"] == "Forbid"
    assert manifest["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 600
    pod_spec = manifest["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert pod_spec["securityContext"]["runAsNonRoot"] is True
    container = pod_spec["containers"][0]
    assert "ihv-environmental-collectors@sha256:" in container["image"]
    assert container["workingDir"] == "/app"
    assert container["command"][:3] == ["python", "/failure-code/failure-logging.pyz", "--"]
    assert container["command"][3:] == [
        "python",
        "-m",
        "sensors.thingsboard.weather_gov_observation_sync",
    ]
    assert container["args"] == [
        "--station",
        "KSTS",
        "--lookback-days",
        "1",
        "--write-batch-size",
        "5",
        "--write-batch-delay-seconds",
        "2",
    ]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    token_env = next(
        item for item in container["env"] if item["name"] == "THINGSBOARD_DEVICE_TOKEN"
    )
    assert token_env["valueFrom"]["secretKeyRef"] == {
        "name": "ihv-weather-gov-reference",
        "key": "thingsboard-device-token",
    }
    assert {v["name"] for v in pod_spec["volumes"]} == {"failure-code", "failure-temporary"}
    assert not any("persistentVolumeClaim" in v for v in pod_spec["volumes"])


def test_deployment_binds_shared_failure_code_before_cronjob(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the application image and bind only the immutable shared failure harness."""
    calls: list[tuple[list[str], str | None]] = []
    applied: list[str] = []

    def fake_run(args: list[str], *, input_text: str | None = None) -> str:
        calls.append((args, input_text))
        if "configmap" in args:
            return "configmap-manifest"
        if "secret" in args:
            return "secret-manifest"
        return ""

    monkeypatch.setattr(kubectl_transport, "run", fake_run)
    monkeypatch.setattr(kubectl_transport, "apply_rendered_manifest", applied.append)

    sync_deployment.deploy_sync(token="device-token", namespace="test-namespace")

    assert all("configmap" not in args for args, _ in calls)
    assert applied[0] == "secret-manifest" and len(applied) == 2
    code, cronjob = list(yaml.safe_load_all(applied[1]))
    assert code["immutable"] is True and "binaryData" in code
    assert (
        code["metadata"]["namespace"] == cronjob["metadata"]["namespace"] == "test-namespace"
    )
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert (
        next(v for v in pod["volumes"] if v["name"] == "failure-code")["configMap"]["name"]
        == code["metadata"]["name"]
    )


def test_pinned_collector_entrypoint_has_native_image_qualification() -> None:
    """Keep the immutable image and module paired with native startup evidence."""
    root = Path(__file__).resolve().parents[2]
    qualification = json.loads(
        (root / "tests/fixtures/weather-gov-image-entrypoints.json").read_text()
    )
    manifest = yaml.safe_load(sync_deployment.CRONJOB_MANIFEST_PATH.read_text())
    container = manifest["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    command = container["command"]
    application = command[command.index("--") + 1 :]
    module = application[application.index("-m") + 1]
    matches = [item for item in qualification["images"] if item["image"] == container["image"]]
    assert len(matches) == 1, "Qualify the exact image before changing its pin."
    qualified = matches[0]
    assert qualified["entrypoint"] == module
    assert qualified["module_imports"][module] is True
    assert qualified["cli_help_exit"] == 0
