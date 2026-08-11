"""Regression coverage for Weather.gov device provisioning and sync deployment."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

from dashboard.thingsboard import backfill_ksts_historical as ksts_backfill
from dashboard.thingsboard import provision_weather_gov_reference as provision
from dashboard.thingsboard import thingsboard_reference_device as reference_device
from dashboard.thingsboard import weather_gov_reference_device as device_profile
from dashboard.thingsboard import weather_gov_station as station_policy
from dashboard.thingsboard import weather_gov_sync_deployment as sync_deployment
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession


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

    monkeypatch.setattr(sync_deployment, "_run_kubectl", fake_run)
    monkeypatch.setattr(sync_deployment, "_apply_rendered_manifest", applied.append)

    sync_deployment.deploy_sync(token="device-token", namespace="test-namespace")

    config_args = calls[0][0]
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
    for source in (
        sync_deployment.SYNC_SCRIPT_PATH,
        sync_deployment.OBSERVATION_SOURCE_PATH,
        sync_deployment.OBSERVATION_PAGE_SOURCE_PATH,
        sync_deployment.STATION_SOURCE_PATH,
        sync_deployment.TELEMETRY_ADAPTER_SOURCE_PATH,
        sync_deployment.TELEMETRY_BATCH_SOURCE_PATH,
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


def test_provisioner_cli_composes_device_and_deployment_owners(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep the package command as orchestration without reclaiming owner behavior."""

    station = station_policy.WeatherStation(
        station_id="KSTS",
        name="KSTS reference",
        latitude=38.5,
        longitude=-122.8,
        distance_km=8.7384,
    )
    session = object()
    calls: list[tuple[str, object]] = []
    monkeypatch.setattr(provision.station_policy, "resolve_nearest_station", lambda: station)
    monkeypatch.setattr(provision, "load_authenticated_session", lambda _path: session)
    monkeypatch.setattr(
        reference_device,
        "ensure_device",
        lambda active_session, **kwargs: (
            {"id": {"id": "device-id"}},
            active_session is session and kwargs["profile"] is device_profile.DEVICE_PROFILE,
        ),
    )
    monkeypatch.setattr(
        reference_device,
        "update_server_attributes",
        lambda active_session, **kwargs: calls.append(
            ("attributes", (active_session, kwargs))
        ),
    )
    monkeypatch.setattr(
        reference_device,
        "ensure_device_public",
        lambda active_session, **kwargs: (
            calls.append(("public", (active_session, kwargs))) or True
        ),
    )
    monkeypatch.setattr(
        reference_device,
        "access_token",
        lambda active_session, **kwargs: (
            calls.append(("token", (active_session, kwargs))) or "device-token"
        ),
    )
    monkeypatch.setattr(
        provision.sync_deployment,
        "deploy_sync",
        lambda **kwargs: calls.append(("deploy", kwargs)),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "provision_weather_gov_reference",
            "--config",
            "credentials.yaml",
            "--namespace",
            "test-namespace",
            "--apply",
            "--make-public",
        ],
    )

    assert provision.main() == 0

    report = json.loads(capsys.readouterr().out)
    assert report == {
        "stationId": "KSTS",
        "stationName": "KSTS reference",
        "distanceKm": 8.738,
        "deviceName": device_profile.DEVICE_PROFILE.name,
        "apply": True,
        "deviceId": "device-id",
        "deviceCreated": True,
        "cronJob": "ihv-weather-gov-observation-sync",
        "namespace": "test-namespace",
        "public": True,
        "publicAssignmentCreated": True,
    }
    assert calls[-1] == (
        "deploy",
        {"token": "device-token", "namespace": "test-namespace"},
    )


def test_reference_device_owner_preserves_lifecycle_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise device creation, provenance, credentials, and public assignment directly."""

    calls: list[tuple[str, str, object | None]] = []

    def fake_request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: object | None = None,
    ) -> object:
        calls.append((path, method, payload))
        if path.startswith("/api/tenant/devices?"):
            return None
        if path == "/api/device":
            return {"id": {"id": "device-id"}}
        if path == "/api/device/device-id/credentials":
            return {
                "credentialsType": "ACCESS_TOKEN",
                "credentialsId": "device-token",
            }
        if path == "/api/device/info/device-id":
            return {"customerIsPublic": False}
        return None

    monkeypatch.setattr(reference_device, "session_request", fake_request)
    session = ThingsBoardSession(
        base_url="https://thingsboard.example",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )
    station = station_policy.WeatherStation(
        station_id="KSTS",
        name="KSTS reference",
        latitude=38.5,
        longitude=-122.8,
        distance_km=8.7384,
    )

    device, created = reference_device.ensure_device(
        session,
        profile=device_profile.DEVICE_PROFILE,
    )
    current_device_id = reference_device.device_id(device)
    reference_device.update_server_attributes(
        session,
        current_device_id=current_device_id,
        attributes=device_profile.station_attributes(station),
    )

    assert created is True
    assert current_device_id == "device-id"
    assert (
        reference_device.access_token(session, current_device_id=current_device_id)
        == "device-token"
    )
    assert (
        reference_device.ensure_device_public(
            session,
            current_device_id=current_device_id,
        )
        is True
    )
    attributes = next(
        payload
        for path, method, payload in calls
        if path.endswith("/attributes/SERVER_SCOPE") and method == "POST"
    )
    assert isinstance(attributes, dict)
    assert attributes["weatherGovStationId"] == "KSTS"
    assert attributes["distanceKm"] == 8.738
    assert calls[-1][:2] == ("/api/customer/public/device/device-id", "POST")


def test_reference_device_owner_reuses_an_exact_existing_device(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return an existing exact-name match without issuing a create request."""

    existing = {"id": {"id": "device-id"}}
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
        return existing

    monkeypatch.setattr(reference_device, "session_request", fake_request)
    session = ThingsBoardSession(
        base_url="https://thingsboard.example",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )

    device, created = reference_device.ensure_device(
        session,
        profile=device_profile.DEVICE_PROFILE,
    )

    assert device is existing
    assert created is False
    assert calls == [
        ("/api/tenant/devices?deviceName=NWS%20KSTS%20Reference", "GET"),
    ]


def test_historical_backfill_uses_reference_device_owner_directly(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Keep historical writes on direct archive, device, and telemetry owners."""

    record = {"ts": 1784739600000, "values": {"airTemperature": 21.5}}
    years = [SimpleNamespace(records=[record])]
    report_path = tmp_path / "backfill.json"
    writes: list[tuple[str, object]] = []
    session = ThingsBoardSession(
        base_url="https://thingsboard.example",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )
    monkeypatch.setattr(ksts_backfill, "fetch_archive_range", lambda *_args: years)
    monkeypatch.setattr(ksts_backfill, "archive_report", lambda _years: {"years": 1})
    monkeypatch.setattr(ksts_backfill, "load_authenticated_session", lambda _path: session)
    monkeypatch.setattr(
        reference_device,
        "access_token",
        lambda active_session, **kwargs: (
            writes.append(("token", (active_session, kwargs))) or "device-token"
        ),
    )
    monkeypatch.setattr(
        ksts_backfill,
        "upload_telemetry",
        lambda **kwargs: writes.append(("telemetry", kwargs)) or 1,
    )
    monkeypatch.setattr(
        ksts_backfill,
        "write_json",
        lambda path, report: writes.append(("report", (path, report))),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "backfill_ksts_historical",
            "--start-year",
            "2026",
            "--end-year",
            "2026",
            "--apply",
            "--report",
            str(report_path),
        ],
    )

    assert ksts_backfill.main() == 0

    report = json.loads(capsys.readouterr().out)
    assert report["written"] == 1
    assert writes[1] == (
        "telemetry",
        {
            "thingsboard_url": "https://thingsboard.example",
            "access_token": "device-token",
            "records": [record],
        },
    )
    assert writes[-1][0] == "report"


def test_provisioner_does_not_reexport_direct_owner_contracts() -> None:
    """Prevent the composition root from becoming an aggregate compatibility facade."""

    assert reference_device.__all__ == [
        "ReferenceDeviceProfile",
        "access_token",
        "create_device",
        "device_id",
        "ensure_device",
        "ensure_device_public",
        "find_device",
        "update_server_attributes",
    ]
    assert device_profile.__all__ == ["DEVICE_PROFILE", "station_attributes"]
    for lifecycle_name in (
        "access_token",
        "create_device",
        "device_id",
        "ensure_device",
        "ensure_device_public",
        "find_device",
        "update_station_attributes",
    ):
        assert lifecycle_name not in device_profile.__dict__

    for owner_name in (
        "access_token",
        "create_device",
        "deploy_sync",
        "device_id",
        "ensure_device",
        "ensure_device_public",
        "find_device",
        "update_server_attributes",
    ):
        assert owner_name not in provision.__dict__

    provision_source = Path(provision.__file__).read_text(encoding="utf-8")
    backfill_source = Path("dashboard/thingsboard/backfill_ksts_historical.py").read_text(
        encoding="utf-8"
    )
    assert "thingsboard_reference_device as _reference_device" in provision_source
    assert "weather_gov_reference_device as _device_profile" in provision_source
    assert "weather_gov_sync_deployment as sync_deployment" in provision_source
    assert "thingsboard_reference_device as _reference_device" in backfill_source
    assert "provision_weather_gov_reference import" not in backfill_source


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

    monkeypatch.setattr(reference_device, "session_request", fake_request)
    session = ThingsBoardSession(
        base_url="https://thingsboard.example",
        headers={},
        ssl_context=None,
        auth_mode="test",
        has_refresh_token=False,
    )

    created = reference_device.ensure_device_public(
        session,
        current_device_id="device-id",
    )

    assert created is False
    assert calls == [("/api/device/info/device-id", "GET")]
