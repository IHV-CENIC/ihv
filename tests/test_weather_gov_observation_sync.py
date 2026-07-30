"""Regression coverage for Weather.gov collector composition and deployment."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from dashboard.thingsboard import provision_weather_gov_reference as provision
from dashboard.thingsboard import weather_gov_observations as observations
from dashboard.thingsboard import weather_gov_observation_sync as sync
from dashboard.thingsboard import weather_gov_station as station_policy
from dashboard.thingsboard import weather_gov_telemetry as telemetry
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession


def test_collector_cli_preserves_dry_run_report_contract(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Compose source records into the existing dry-run report without writing."""

    records = [
        {
            "ts": 1784739600000,
            "values": {
                "airTemperature": 21.5,
                "relativeHumidity": 55.0,
            },
        }
    ]
    monkeypatch.setattr(
        sync,
        "_fetch_station_observations",
        lambda *_args, **_kwargs: [{"timestamp": "source-row"}],
    )
    monkeypatch.setattr(sync, "_observation_telemetry_records", lambda _rows: records)
    monkeypatch.setattr(
        sync,
        "_upload_telemetry",
        lambda **_kwargs: pytest.fail("dry-run must not write telemetry"),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "weather_gov_observation_sync",
            "--station",
            "KSTS",
            "--start",
            "2026-07-22T00:00:00Z",
            "--end",
            "2026-07-23T00:00:00Z",
            "--dry-run",
        ],
    )

    assert sync.main() == 0

    report = json.loads(capsys.readouterr().out)
    assert report["stationId"] == "KSTS"
    assert report["telemetryRecords"] == 1
    assert report["fieldCounts"] == {
        "airTemperature": 1,
        "relativeHumidity": 1,
    }
    assert report["written"] == 0
    assert report["dryRun"] is True


def test_hourly_sync_manifest_mounts_package_sources_and_secret_read_only() -> None:
    """Keep the deployed collector bounded, non-root, and package-complete."""

    manifest_path = Path("dashboard/thingsboard/k8s/weather-gov-observation-sync.yaml")
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))

    assert manifest["kind"] == "CronJob"
    assert manifest["metadata"]["name"] == "ihv-weather-gov-observation-sync"
    assert manifest["spec"]["schedule"] == "15 * * * *"
    assert manifest["spec"]["concurrencyPolicy"] == "Forbid"
    pod_spec = manifest["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert pod_spec["securityContext"]["runAsNonRoot"] is True
    container = pod_spec["containers"][0]
    assert container["image"] == "python:3.12.13-alpine3.22"
    assert container["workingDir"] == "/app"
    assert container["command"] == [
        "python",
        "-m",
        "dashboard.thingsboard.weather_gov_observation_sync",
    ]
    assert container["args"] == ["--station", "KSTS", "--lookback-days", "8"]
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
            "key": "weather_gov_observation_sync.py",
            "path": "dashboard/thingsboard/weather_gov_observation_sync.py",
        },
        {
            "key": "weather_gov_observations.py",
            "path": "dashboard/thingsboard/weather_gov_observations.py",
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
            "key": "thingsboard_device_telemetry.py",
            "path": "dashboard/thingsboard/thingsboard_device_telemetry.py",
        },
    ]


def test_provisioner_stages_every_collector_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build the source ConfigMap with the CLI and both direct owners."""

    calls: list[tuple[list[str], str | None]] = []
    applied: list[str] = []

    def fake_run(args: list[str], *, input_text: str | None = None) -> str:
        calls.append((args, input_text))
        if "configmap" in args:
            return "configmap-manifest"
        if "secret" in args:
            return "secret-manifest"
        return ""

    monkeypatch.setattr(provision, "_run_kubectl", fake_run)
    monkeypatch.setattr(provision, "_apply_rendered_manifest", applied.append)

    provision.deploy_sync(token="device-token", namespace="test-namespace")

    config_args = calls[0][0]
    assert f"--from-file=weather_gov_observation_sync.py={provision.SYNC_SCRIPT_PATH}" in (
        config_args
    )
    assert f"--from-file=weather_gov_observations.py={provision.OBSERVATION_SOURCE_PATH}" in (
        config_args
    )
    assert f"--from-file=weather_gov_station.py={provision.STATION_SOURCE_PATH}" in config_args
    assert (
        f"--from-file=weather_gov_telemetry.py={provision.TELEMETRY_ADAPTER_SOURCE_PATH}"
        in config_args
    )
    assert (
        f"--from-file=thingsboard_device_telemetry.py={provision.DEVICE_TELEMETRY_SOURCE_PATH}"
    ) in config_args
    assert applied == ["configmap-manifest", "secret-manifest"]
    assert calls[-1][0] == [
        "apply",
        "-f",
        str(provision.CRONJOB_MANIFEST_PATH),
    ]


def test_staged_collector_sources_import_as_a_namespace_package(tmp_path: Path) -> None:
    """Prove the ConfigMap file layout supports the manifest's module command."""

    package_dir = tmp_path / "dashboard" / "thingsboard"
    package_dir.mkdir(parents=True)
    for source in (
        provision.SYNC_SCRIPT_PATH,
        provision.OBSERVATION_SOURCE_PATH,
        provision.STATION_SOURCE_PATH,
        provision.TELEMETRY_ADAPTER_SOURCE_PATH,
        provision.DEVICE_TELEMETRY_SOURCE_PATH,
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


def test_collector_cli_does_not_reexport_source_or_sink_contracts() -> None:
    """Keep other commands on direct owners instead of rebuilding a CLI facade."""

    for retired_name in (
        "WeatherStation",
        "batches",
        "fetch_station_observations",
        "get_json",
        "haversine_distance_km",
        "observation_telemetry_records",
        "post_json",
        "request_json",
        "resolve_nearest_station",
        "station_observations_url",
        "upload_telemetry",
    ):
        assert retired_name not in sync.__dict__

    provision_source = Path(
        "dashboard/thingsboard/provision_weather_gov_reference.py"
    ).read_text(encoding="utf-8")
    backfill_source = Path("dashboard/thingsboard/backfill_ksts_historical.py").read_text(
        encoding="utf-8"
    )
    assert "from dashboard.thingsboard.weather_gov_station import" in provision_source
    assert "from dashboard.thingsboard.thingsboard_device_telemetry import" in backfill_source
    assert "weather_gov_observation_sync import" not in provision_source
    assert "weather_gov_observation_sync import" not in backfill_source


def test_weather_gov_owners_do_not_reexport_sibling_contracts() -> None:
    """Keep station, source, and telemetry consumers on their direct owners."""

    for name in (
        "WeatherStation",
        "haversine_distance_km",
        "resolve_nearest_station",
        "observation_telemetry_records",
        "TEMPERATURE_KEY",
        "HUMIDITY_KEY",
    ):
        assert name not in observations.__dict__
    assert "fetch_station_observations" not in station_policy.__dict__
    assert "get_json" not in station_policy.__dict__
    assert "fetch_station_observations" not in telemetry.__dict__
    assert "resolve_nearest_station" not in telemetry.__dict__


def test_public_reference_assignment_is_explicit_and_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not repeat the sharing mutation when the NOAA reference is already public."""

    calls: list[tuple[str, str]] = []

    def fake_request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: object | None = None,
    ) -> object:
        assert payload is None
        calls.append((path, method))
        return {"customerIsPublic": True}

    monkeypatch.setattr(provision, "session_request", fake_request)
    session = ThingsBoardSession(
        base_url="https://thingsboard.example",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )

    created = provision.ensure_device_public(
        session,
        current_device_id="device-id",
    )

    assert created is False
    assert calls == [("/api/device/info/device-id", "GET")]
