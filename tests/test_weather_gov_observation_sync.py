"""Regression coverage for Weather.gov collector composition."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import sys

import pytest

from dashboard.thingsboard import weather_gov_observations as observations
from dashboard.thingsboard import weather_gov_observation_sync as sync
from dashboard.thingsboard import weather_gov_station as station_policy
from dashboard.thingsboard import weather_gov_telemetry as telemetry
from scripts import time_helpers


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


def test_weather_gov_timestamp_paths_use_the_repository_aware_contract() -> None:
    """Share strict RFC3339 normalization without widening source or CLI policy."""

    assert sync._parse_aware_rfc3339_utc is time_helpers.parse_aware_rfc3339_utc
    assert observations._parse_aware_rfc3339_utc is time_helpers.parse_aware_rfc3339_utc
    assert observations._format_aware_rfc3339 is time_helpers.format_aware_rfc3339
    assert telemetry._rfc3339_timestamp_ms is time_helpers.rfc3339_timestamp_ms
    assert sync._parse_timestamp("2026-07-22T00:00:00-07:00") == datetime(
        2026, 7, 22, 7, tzinfo=timezone.utc
    )
    with pytest.raises(argparse.ArgumentTypeError, match="timestamp must include a timezone"):
        sync._parse_timestamp("2026-07-22T00:00:00")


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
    assert "haversine_distance_km" not in station_policy.__dict__
    assert "fetch_station_observations" not in station_policy.__dict__
    assert "get_json" not in station_policy.__dict__
    assert "fetch_station_observations" not in telemetry.__dict__
    assert "resolve_nearest_station" not in telemetry.__dict__
