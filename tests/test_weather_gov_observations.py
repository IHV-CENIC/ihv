"""Regression coverage for the direct Weather.gov source, station, and telemetry owners."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from dashboard.thingsboard import weather_gov_client as client
from dashboard.thingsboard import weather_gov_observation_pages as observation_pages
from dashboard.thingsboard import weather_gov_observations as observations
from dashboard.thingsboard import weather_gov_station as station_policy
from dashboard.thingsboard import weather_gov_telemetry as telemetry


def test_nearest_station_is_ranked_by_vineyard_distance() -> None:
    """Do not rely on Weather.gov collection order when selecting the station."""

    point_url = (
        f"{client.WEATHER_GOV_BASE_URL}/points/"
        f"{station_policy.VINEYARD_LATITUDE:.4f},{station_policy.VINEYARD_LONGITUDE:.4f}"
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
                        "name": station_policy.REFERENCE_STATION_NAME,
                    },
                },
            ]
        },
    }

    station = station_policy.resolve_nearest_station(fetch_json=payloads.__getitem__)

    assert station.station_id == "KSTS"
    assert station.name == station_policy.REFERENCE_STATION_NAME
    assert station.distance_km == pytest.approx(8.738, abs=0.001)


def test_observations_paginate_deduplicate_and_keep_finite_temperatures() -> None:
    """Preserve original timestamps and omit null or malformed temperature values."""

    start = datetime(2026, 7, 22, tzinfo=timezone.utc)
    end = datetime(2026, 7, 29, tzinfo=timezone.utc)
    first_url = observations.station_observations_url("KSTS", start=start, end=end)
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
                {
                    "properties": {
                        "timestamp": "2026-07-22T18:30:00",
                        "temperature": {"value": 99.0},
                    }
                },
            ],
            "pagination": {"next": second_url},
        },
        second_url: {
            "features": [
                {
                    "properties": {
                        "timestamp": "2026-07-21T23:59:00+00:00",
                        "temperature": {"value": 19.0},
                    }
                },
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

    source_rows = observations.fetch_station_observations(
        "KSTS",
        start=start,
        end=end,
        fetch_json=payloads.__getitem__,
    )
    records = telemetry.observation_telemetry_records(source_rows)

    assert len(source_rows) == 3
    assert records == [
        {
            "ts": 1784739600000,
            "values": {telemetry.TEMPERATURE_KEY: 21.5},
        },
        {
            "ts": 1784746800000,
            "values": {telemetry.TEMPERATURE_KEY: 23.0},
        },
    ]


def test_observation_page_decoder_owns_schema_filtering_and_pagination() -> None:
    """Keep page-shape adaptation in its direct owner without a source-module facade."""

    page = observation_pages.decode_observation_page(
        {
            "features": [
                "malformed",
                {"properties": None},
                {"properties": {"timestamp": ""}},
                {
                    "properties": {
                        "timestamp": "2026-07-22T17:00:00+00:00",
                        "temperature": {"value": 21.0},
                    }
                },
            ],
            "pagination": {"next": "https://api.weather.gov/next"},
        }
    )

    assert page == observation_pages.ObservationPage(
        observations=[
            {
                "timestamp": "2026-07-22T17:00:00+00:00",
                "temperature": {"value": 21.0},
            }
        ],
        next_url="https://api.weather.gov/next",
    )
    assert observation_pages.__all__ == ["ObservationPage", "decode_observation_page"]
    assert "decode_observation_page" not in observations.__dict__


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "response is not an object"),
        ({"features": {}}, "response has no feature list"),
    ],
)
def test_observation_page_decoder_rejects_invalid_shapes(
    payload: object,
    message: str,
) -> None:
    """Preserve explicit errors for unsafe Weather.gov response shapes."""

    with pytest.raises(ValueError, match=message):
        observation_pages.decode_observation_page(payload)


def test_observation_windows_require_timezone_aware_bounds() -> None:
    """Reject ambiguous source windows before issuing a Weather.gov request."""

    with pytest.raises(ValueError, match="timezone-aware"):
        observations.station_observations_url(
            "KSTS",
            start=datetime(2026, 7, 22),
            end=datetime(2026, 7, 23, tzinfo=timezone.utc),
        )

    with pytest.raises(ValueError, match="start must not be after end"):
        observations.fetch_station_observations(
            "KSTS",
            start=datetime(2026, 7, 24, tzinfo=timezone.utc),
            end=datetime(2026, 7, 23, tzinfo=timezone.utc),
            fetch_json=lambda _url: {},
        )


def test_telemetry_adapter_rejects_nonfinite_and_out_of_range_measurements() -> None:
    """Keep invalid public-source measurements out of device telemetry batches."""

    records = telemetry.observation_telemetry_records(
        [
            {
                "timestamp": "2026-07-22T17:00:00+00:00",
                "temperature": {"value": True},
                "relativeHumidity": {"value": 55},
            },
            {
                "timestamp": "2026-07-22T18:00:00+00:00",
                "temperature": {"value": float("nan")},
                "relativeHumidity": {"value": 101},
            },
            {
                "timestamp": "2026-07-22T19:00:00",
                "temperature": {"value": 22.0},
                "relativeHumidity": {"value": 50},
            },
        ]
    )

    assert records == [
        {
            "ts": 1784739600000,
            "values": {telemetry.HUMIDITY_KEY: 55.0},
        }
    ]
