"""Regression coverage for the Weather.gov collector deployment owner."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from dashboard import kubectl_transport
from dashboard.thingsboard import weather_gov_sync_deployment as sync_deployment


def test_hourly_sync_manifest_mounts_package_sources_and_secret_read_only() -> None:
    """Keep the deployed collector bounded, non-root, and package-complete."""
    manifest_path = Path("dashboard/thingsboard/k8s/weather-gov-observation-sync.yaml")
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
    assert container["image"] == (
        "python:3.14.7-alpine3.24@"
        "sha256:05b2b8b732ecd268fee8727a369f936f022d1321b59befd13c30ede22769dcdc"
    )
    assert container["workingDir"] == "/app"
    assert container["command"] == [
        "python",
        "-m",
        "dashboard.thingsboard.weather_gov_observation_sync",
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
    volume = pod_spec["volumes"][0]
    assert volume["configMap"]["name"] == "ihv-weather-gov-observation-sync"
    assert volume["configMap"]["items"] == [
        {
            "key": "environmental_source_http.py",
            "path": "dashboard/environmental_source_http.py",
        },
        {
            "key": "geographic_distance.py",
            "path": "scripts/geographic_distance.py",
        },
        {
            "key": "json_helpers.py",
            "path": "scripts/json_helpers.py",
        },
        {
            "key": "numeric_values.py",
            "path": "scripts/numeric_values.py",
        },
        {
            "key": "time_helpers.py",
            "path": "scripts/time_helpers.py",
        },
        {
            "key": "weather_gov_observation_sync.py",
            "path": "dashboard/thingsboard/weather_gov_observation_sync.py",
        },
        {
            "key": "weather_gov_observations.py",
            "path": "dashboard/thingsboard/weather_gov_observations.py",
        },
        {
            "key": "weather_gov_observation_pages.py",
            "path": "dashboard/thingsboard/weather_gov_observation_pages.py",
        },
        {
            "key": "weather_gov_station.py",
            "path": "dashboard/thingsboard/weather_gov_station.py",
        },
        {
            "key": "weather_gov_telemetry.py",
            "path": "dashboard/thingsboard/weather_gov_telemetry.py",
        },
        {
            "key": "thingsboard_telemetry_batches.py",
            "path": "dashboard/thingsboard/thingsboard_telemetry_batches.py",
        },
        {
            "key": "thingsboard_transport.py",
            "path": "dashboard/thingsboard/thingsboard_transport.py",
        },
        {
            "key": "thingsboard_device_telemetry.py",
            "path": "dashboard/thingsboard/thingsboard_device_telemetry.py",
        },
    ]


def test_deployment_stages_every_collector_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build the source ConfigMap through the direct Kubernetes owner."""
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

    config_args = calls[0][0]
    assert (
        "--from-file=environmental_source_http.py="
        f"{sync_deployment.ENVIRONMENTAL_SOURCE_HTTP_PATH}"
    ) in config_args
    assert (
        f"--from-file=geographic_distance.py={sync_deployment.GEOGRAPHIC_DISTANCE_SOURCE_PATH}"
    ) in config_args
    assert (
        f"--from-file=json_helpers.py={sync_deployment.JSON_HELPERS_SOURCE_PATH}"
        in config_args
    )
    assert (
        f"--from-file=numeric_values.py={sync_deployment.NUMERIC_VALUES_SOURCE_PATH}"
        in config_args
    )
    assert (
        f"--from-file=time_helpers.py={sync_deployment.TIME_HELPERS_SOURCE_PATH}"
        in config_args
    )
    assert (
        f"--from-file=weather_gov_observation_sync.py={sync_deployment.SYNC_SCRIPT_PATH}"
        in config_args
    )
    assert (
        f"--from-file=weather_gov_observations.py={sync_deployment.OBSERVATION_SOURCE_PATH}"
        in config_args
    )
    assert (
        "--from-file=weather_gov_observation_pages.py="
        f"{sync_deployment.OBSERVATION_PAGE_SOURCE_PATH}"
    ) in config_args
    assert (
        f"--from-file=weather_gov_station.py={sync_deployment.STATION_SOURCE_PATH}"
        in config_args
    )
    assert (
        f"--from-file=weather_gov_telemetry.py={sync_deployment.TELEMETRY_ADAPTER_SOURCE_PATH}"
    ) in config_args
    assert (
        "--from-file=thingsboard_telemetry_batches.py="
        f"{sync_deployment.TELEMETRY_BATCH_SOURCE_PATH}"
    ) in config_args
    assert (
        "--from-file=thingsboard_transport.py="
        f"{sync_deployment.THINGSBOARD_TRANSPORT_SOURCE_PATH}"
    ) in config_args
    assert (
        "--from-file=thingsboard_device_telemetry.py="
        f"{sync_deployment.DEVICE_TELEMETRY_SOURCE_PATH}"
    ) in config_args
    assert applied == ["configmap-manifest", "secret-manifest"]
    assert calls[-1][0] == [
        "apply",
        "-f",
        str(sync_deployment.CRONJOB_MANIFEST_PATH),
    ]


def test_staged_collector_sources_import_as_a_namespace_package(tmp_path: Path) -> None:
    """Prove the ConfigMap file layout supports the manifest's module command."""
    package_dir = tmp_path / "dashboard" / "thingsboard"
    package_dir.mkdir(parents=True)
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    shutil.copy(
        sync_deployment.ENVIRONMENTAL_SOURCE_HTTP_PATH,
        package_dir.parent / sync_deployment.ENVIRONMENTAL_SOURCE_HTTP_PATH.name,
    )
    shutil.copy(
        sync_deployment.GEOGRAPHIC_DISTANCE_SOURCE_PATH,
        scripts_dir / sync_deployment.GEOGRAPHIC_DISTANCE_SOURCE_PATH.name,
    )
    shutil.copy(
        sync_deployment.JSON_HELPERS_SOURCE_PATH,
        scripts_dir / sync_deployment.JSON_HELPERS_SOURCE_PATH.name,
    )
    shutil.copy(
        sync_deployment.NUMERIC_VALUES_SOURCE_PATH,
        scripts_dir / sync_deployment.NUMERIC_VALUES_SOURCE_PATH.name,
    )
    shutil.copy(
        sync_deployment.TIME_HELPERS_SOURCE_PATH,
        scripts_dir / sync_deployment.TIME_HELPERS_SOURCE_PATH.name,
    )
    for source in (
        sync_deployment.SYNC_SCRIPT_PATH,
        sync_deployment.OBSERVATION_SOURCE_PATH,
        sync_deployment.OBSERVATION_PAGE_SOURCE_PATH,
        sync_deployment.STATION_SOURCE_PATH,
        sync_deployment.TELEMETRY_ADAPTER_SOURCE_PATH,
        sync_deployment.TELEMETRY_BATCH_SOURCE_PATH,
        sync_deployment.THINGSBOARD_TRANSPORT_SOURCE_PATH,
        sync_deployment.DEVICE_TELEMETRY_SOURCE_PATH,
    ):
        shutil.copy(source, package_dir / source.name)
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "dashboard.thingsboard.weather_gov_observation_sync",
            "--help",
        ],
        cwd=tmp_path,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    assert "--lookback-days" in result.stdout
    assert "--write-batch-size" in result.stdout
    assert "--write-batch-delay-seconds" in result.stdout
