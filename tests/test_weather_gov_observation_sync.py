"""Regression coverage for the Weather.gov reference-station archive."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from dashboard.thingsboard import provision_weather_gov_reference as provision
from dashboard.thingsboard import weather_gov_observation_sync as sync
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession


def test_nearest_station_is_ranked_by_vineyard_distance() -> None:
    """Do not rely on Weather.gov collection order when selecting the station."""

    point_url = (
        f"{sync.WEATHER_GOV_BASE_URL}/points/"
        f"{sync.VINEYARD_LATITUDE:.4f},{sync.VINEYARD_LONGITUDE:.4f}"
    )
    stations_url = "https://api.weather.gov/gridpoints/MTR/74,139/stations"
    payloads = {
        point_url: {"properties": {"observationStations": stations_url}},
        stations_url: {
            "features": [
                {
                    "geometry": {"coordinates": [-123.3, 38.7]},
                    "properties": {
                        "stationIdentifier": "FAR",
                        "name": "Far station",
                    },
                },
                {
                    "geometry": {"coordinates": [-122.81667, 38.5]},
                    "properties": {
                        "stationIdentifier": "KSTS",
                        "name": sync.REFERENCE_STATION_NAME,
                    },
                },
            ]
        },
    }

    station = sync.resolve_nearest_station(fetch_json=payloads.__getitem__)

    assert station.station_id == "KSTS"
    assert station.name == sync.REFERENCE_STATION_NAME
    assert station.distance_km == pytest.approx(8.738, abs=0.001)


def test_observations_paginate_deduplicate_and_keep_finite_temperatures() -> None:
    """Preserve original timestamps and omit null or malformed temperature values."""

    start = datetime(2026, 7, 22, tzinfo=timezone.utc)
    end = datetime(2026, 7, 29, tzinfo=timezone.utc)
    first_url = sync.station_observations_url("KSTS", start=start, end=end)
    second_url = "https://api.weather.gov/stations/KSTS/observations?cursor=next"
    payloads = {
        first_url: {
            "features": [
                {
                    "properties": {
                        "timestamp": "2026-07-22T17:00:00+00:00",
                        "temperature": {"value": 21.0},
                    }
                },
                {
                    "properties": {
                        "timestamp": "2026-07-22T18:00:00+00:00",
                        "temperature": {"value": None},
                    }
                },
            ],
            "pagination": {"next": second_url},
        },
        second_url: {
            "features": [
                {
                    "properties": {
                        "timestamp": "2026-07-22T17:00:00+00:00",
                        "temperature": {"value": 21.5},
                    }
                },
                {
                    "properties": {
                        "timestamp": "2026-07-22T19:00:00+00:00",
                        "temperature": {"value": 23.0},
                    }
                },
            ],
        },
    }

    observations = sync.fetch_station_observations(
        "KSTS",
        start=start,
        end=end,
        fetch_json=payloads.__getitem__,
    )
    records = sync.observation_telemetry_records(observations)

    assert len(observations) == 3
    assert records == [
        {
            "ts": 1784739600000,
            "values": {sync.TEMPERATURE_KEY: 21.5},
        },
        {
            "ts": 1784746800000,
            "values": {sync.TEMPERATURE_KEY: 23.0},
        },
    ]


def test_upload_uses_device_scoped_timestamped_batches() -> None:
    """Archive observations through the least-privilege ThingsBoard HTTP device API."""

    calls: list[tuple[str, object]] = []
    records = [
        {"ts": index, "values": {sync.TEMPERATURE_KEY: float(index)}} for index in range(3)
    ]

    written = sync.upload_telemetry(
        thingsboard_url="http://thingsboard.example",
        access_token="token/with spaces",
        records=records,
        batch_size=2,
        post=lambda url, payload: calls.append((url, payload)),
    )

    assert written == 3
    assert [len(payload) for _, payload in calls] == [2, 1]
    assert {url for url, _ in calls} == {
        "http://thingsboard.example/api/v1/token%2Fwith%20spaces/telemetry"
    }


def test_hourly_sync_manifest_mounts_code_and_secret_read_only() -> None:
    """Keep the deployed collector bounded, non-root, and device-token scoped."""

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
    assert container["args"] == ["--station", "KSTS", "--lookback-days", "8"]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    token_env = next(
        item for item in container["env"] if item["name"] == "THINGSBOARD_DEVICE_TOKEN"
    )
    assert token_env["valueFrom"]["secretKeyRef"] == {
        "name": "ihv-weather-gov-reference",
        "key": "thingsboard-device-token",
    }
    assert pod_spec["volumes"][0]["configMap"]["name"] == ("ihv-weather-gov-observation-sync")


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
