"""Regression coverage for Weather.gov device provisioning ownership."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from dashboard.thingsboard import backfill_ksts_historical as ksts_backfill
from dashboard.thingsboard import provision_weather_gov_reference as provision
from dashboard.thingsboard import thingsboard_reference_device as reference_device
from dashboard.thingsboard import weather_gov_reference_device as device_profile
from dashboard.thingsboard import weather_gov_station as station_policy
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession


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


def test_weather_gov_reference_profile_is_source_specific() -> None:
    """Keep only the KSTS identity and provenance contract in this suite."""
    station = station_policy.WeatherStation(
        station_id="KSTS",
        name="KSTS reference",
        latitude=38.5,
        longitude=-122.8,
        distance_km=8.7384,
    )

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

    assert device_profile.DEVICE_PROFILE.name == "NWS KSTS Reference"
    assert device_profile.DEVICE_PROFILE.device_type == "default"
    attributes = device_profile.station_attributes(station)
    assert attributes["weatherGovStationId"] == "KSTS"
    assert attributes["distanceKm"] == 8.738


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
    original_emit_json_report = ksts_backfill.emit_json_report

    def capture_json_report(report: Any, **kwargs: Any) -> None:
        """Record the shared emission contract before exercising its real output."""

        writes.append(("report", (report, kwargs)))
        original_emit_json_report(report, **kwargs)

    monkeypatch.setattr(ksts_backfill, "emit_json_report", capture_json_report)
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
    emitted_report, emit_options = writes[-1][1]
    assert emitted_report == report
    assert emit_options == {
        "output_path": report_path,
        "create_parents": False,
        "sort_keys": False,
    }


def test_provisioner_does_not_reexport_direct_owner_contracts() -> None:
    """Prevent the composition root from becoming an aggregate compatibility facade."""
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
    assert "gdd_daily_contract import" in backfill_source
    assert "REFERENCE_DEVICE_ID" not in backfill_source
    assert "provision_weather_gov_reference import" not in backfill_source
