"""Archive Weather.gov station temperatures in a ThingsBoard reference device.

The Weather.gov observations endpoint retains only a rolling recent window. This module
copies those observations at their original timestamps so ThingsBoard can preserve a
continuous comparison series after the public API ages them out.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


WEATHER_GOV_BASE_URL = "https://api.weather.gov"
WEATHER_GOV_USER_AGENT = "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"
VINEYARD_LATITUDE = 38.455323544
VINEYARD_LONGITUDE = -122.899242712
REFERENCE_STATION_ID = "KSTS"
REFERENCE_STATION_NAME = "Santa Rosa, Santa Rosa Sonoma County Airport"
TEMPERATURE_KEY = "airTemperature"
HUMIDITY_KEY = "relativeHumidity"
DEFAULT_LOOKBACK_DAYS = 8
MAX_PAGE_COUNT = 100

JsonFetcher = Callable[[str], object]
JsonPoster = Callable[[str, object], object]


@dataclass(frozen=True)
class WeatherStation:
    """Weather.gov observation station resolved for one comparison point."""

    station_id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float


def request_json(
    url: str,
    *,
    method: str = "GET",
    payload: object | None = None,
    user_agent: str = WEATHER_GOV_USER_AGENT,
) -> object:
    """Issue one JSON HTTP request using only the Python standard library."""

    data = None
    headers = {
        "Accept": "application/geo+json, application/json",
        "User-Agent": user_agent,
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method=method)
    with urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    return json.loads(body) if body else None


def get_json(url: str) -> object:
    """Fetch one Weather.gov JSON document."""

    return request_json(url)


def post_json(url: str, payload: object) -> object:
    """Post one JSON document."""

    return request_json(url, method="POST", payload=payload)


def haversine_distance_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Return great-circle distance between two WGS84 points in kilometres."""

    latitude_delta = math.radians(latitude_b - latitude_a)
    longitude_delta = math.radians(longitude_b - longitude_a)
    latitude_a_rad = math.radians(latitude_a)
    latitude_b_rad = math.radians(latitude_b)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_a_rad)
        * math.cos(latitude_b_rad)
        * math.sin(longitude_delta / 2) ** 2
    )
    return 2 * 6371.0088 * math.asin(math.sqrt(haversine))


def _station_from_feature(
    feature: object,
    *,
    latitude: float,
    longitude: float,
) -> WeatherStation | None:
    """Normalize one station collection feature."""

    if not isinstance(feature, dict):
        return None
    properties = feature.get("properties")
    geometry = feature.get("geometry")
    if not isinstance(properties, dict) or not isinstance(geometry, dict):
        return None
    coordinates = geometry.get("coordinates")
    station_id = properties.get("stationIdentifier")
    name = properties.get("name")
    if (
        not isinstance(coordinates, list)
        or len(coordinates) < 2
        or not isinstance(station_id, str)
        or not station_id
        or not isinstance(name, str)
        or not name
    ):
        return None
    try:
        station_longitude = float(coordinates[0])
        station_latitude = float(coordinates[1])
    except (TypeError, ValueError):
        return None
    if not math.isfinite(station_latitude) or not math.isfinite(station_longitude):
        return None
    return WeatherStation(
        station_id=station_id,
        name=name,
        latitude=station_latitude,
        longitude=station_longitude,
        distance_km=haversine_distance_km(
            latitude,
            longitude,
            station_latitude,
            station_longitude,
        ),
    )


def resolve_nearest_station(
    *,
    latitude: float = VINEYARD_LATITUDE,
    longitude: float = VINEYARD_LONGITUDE,
    fetch_json: JsonFetcher = get_json,
) -> WeatherStation:
    """Resolve and independently distance-rank Weather.gov stations for a point."""

    point_url = f"{WEATHER_GOV_BASE_URL}/points/{latitude:.4f},{longitude:.4f}"
    point_payload = fetch_json(point_url)
    if not isinstance(point_payload, dict):
        raise ValueError("Weather.gov point lookup did not return an object")
    properties = point_payload.get("properties")
    if not isinstance(properties, dict):
        raise ValueError("Weather.gov point lookup has no properties")
    station_collection_url = properties.get("observationStations")
    if not isinstance(station_collection_url, str) or not station_collection_url:
        raise ValueError("Weather.gov point lookup has no observation-station URL")
    collection = fetch_json(station_collection_url)
    if not isinstance(collection, dict):
        raise ValueError("Weather.gov station lookup did not return an object")
    stations = [
        station
        for feature in collection.get("features", [])
        if (
            station := _station_from_feature(
                feature,
                latitude=latitude,
                longitude=longitude,
            )
        )
        is not None
    ]
    if not stations:
        raise ValueError("Weather.gov returned no usable observation stations")
    return min(stations, key=lambda station: station.distance_km)


def _isoformat_utc(value: datetime) -> str:
    """Normalize one aware timestamp to the Weather.gov UTC query form."""

    if value.tzinfo is None:
        raise ValueError("Observation query timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def station_observations_url(
    station_id: str,
    *,
    start: datetime,
    end: datetime,
) -> str:
    """Build one bounded Weather.gov observation-history URL."""

    query = urlencode(
        {
            "start": _isoformat_utc(start),
            "end": _isoformat_utc(end),
            "limit": 500,
        }
    )
    return f"{WEATHER_GOV_BASE_URL}/stations/{quote(station_id, safe='')}/observations?{query}"


def fetch_station_observations(
    station_id: str,
    *,
    start: datetime,
    end: datetime,
    fetch_json: JsonFetcher = get_json,
    max_pages: int = MAX_PAGE_COUNT,
) -> list[dict[str, Any]]:
    """Fetch and deduplicate the paginated recent observations for one station."""

    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    url: str | None = station_observations_url(station_id, start=start, end=end)
    seen_urls: set[str] = set()
    observations_by_timestamp: dict[str, dict[str, Any]] = {}
    while url is not None and len(seen_urls) < max_pages:
        if url in seen_urls:
            raise ValueError("Weather.gov observation pagination repeated a URL")
        seen_urls.add(url)
        payload = fetch_json(url)
        if not isinstance(payload, dict):
            raise ValueError("Weather.gov observations response is not an object")
        features = payload.get("features", [])
        if not isinstance(features, list):
            raise ValueError("Weather.gov observations response has no feature list")
        for feature in features:
            if not isinstance(feature, dict):
                continue
            properties = feature.get("properties")
            if not isinstance(properties, dict):
                continue
            timestamp = properties.get("timestamp")
            if isinstance(timestamp, str) and timestamp:
                observations_by_timestamp[timestamp] = properties
        pagination = payload.get("pagination")
        next_url = pagination.get("next") if isinstance(pagination, dict) else None
        url = next_url if isinstance(next_url, str) and next_url else None
    if url is not None:
        raise ValueError(f"Weather.gov observations exceeded {max_pages} pages")
    return [
        observations_by_timestamp[timestamp] for timestamp in sorted(observations_by_timestamp)
    ]


def observation_telemetry_records(
    observations: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Convert finite Weather.gov temperature and humidity to ThingsBoard records."""

    records: list[dict[str, Any]] = []
    for observation in observations:
        timestamp = observation.get("timestamp")
        if not isinstance(timestamp, str):
            continue
        try:
            observed_at = datetime.fromisoformat(timestamp)
        except ValueError:
            continue
        if observed_at.tzinfo is None:
            continue
        values: dict[str, float] = {}
        temperature = observation.get("temperature")
        if isinstance(temperature, dict):
            temperature_value = temperature.get("value")
            if (
                not isinstance(temperature_value, bool)
                and isinstance(temperature_value, (int, float))
                and math.isfinite(float(temperature_value))
                and -80 <= float(temperature_value) <= 60
            ):
                values[TEMPERATURE_KEY] = float(temperature_value)
        humidity = observation.get("relativeHumidity")
        if isinstance(humidity, dict):
            humidity_value = humidity.get("value")
            if (
                not isinstance(humidity_value, bool)
                and isinstance(humidity_value, (int, float))
                and math.isfinite(float(humidity_value))
                and 0 <= float(humidity_value) <= 100
            ):
                values[HUMIDITY_KEY] = float(humidity_value)
        if not values:
            continue
        records.append(
            {
                "ts": int(observed_at.timestamp() * 1000),
                "values": values,
            }
        )
    return records


def batches(records: list[dict[str, Any]], batch_size: int) -> Iterator[list[dict[str, Any]]]:
    """Yield bounded ThingsBoard telemetry upload batches."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    for offset in range(0, len(records), batch_size):
        yield records[offset : offset + batch_size]


def upload_telemetry(
    *,
    thingsboard_url: str,
    access_token: str,
    records: list[dict[str, Any]],
    post: JsonPoster = post_json,
    batch_size: int = 500,
) -> int:
    """Upload timestamped station temperatures through one device-scoped token."""

    if not thingsboard_url.strip():
        raise ValueError("ThingsBoard URL is required")
    if not access_token:
        raise ValueError("ThingsBoard device access token is required")
    endpoint = f"{thingsboard_url.rstrip('/')}/api/v1/{quote(access_token, safe='')}/telemetry"
    written = 0
    for batch in batches(records, batch_size):
        post(endpoint, batch)
        written += len(batch)
    return written


def _parse_timestamp(value: str) -> datetime:
    """Parse one ISO timestamp accepted by the CLI."""

    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def main() -> int:
    """Fetch a recent station window and optionally archive it in ThingsBoard."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--station", default=REFERENCE_STATION_ID)
    parser.add_argument("--start", type=_parse_timestamp)
    parser.add_argument("--end", type=_parse_timestamp)
    parser.add_argument("--lookback-days", type=int, default=DEFAULT_LOOKBACK_DAYS)
    parser.add_argument(
        "--thingsboard-url",
        default=os.environ.get("THINGSBOARD_URL", ""),
    )
    parser.add_argument(
        "--access-token",
        default=os.environ.get("THINGSBOARD_DEVICE_TOKEN", ""),
        help="ThingsBoard device token; prefer THINGSBOARD_DEVICE_TOKEN",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.lookback_days < 1:
        parser.error("--lookback-days must be positive")

    end = args.end or datetime.now(timezone.utc)
    start = args.start or end - timedelta(days=args.lookback_days)
    observations = fetch_station_observations(args.station, start=start, end=end)
    records = observation_telemetry_records(observations)
    field_counts = {
        key: sum(key in record["values"] for record in records)
        for key in (TEMPERATURE_KEY, HUMIDITY_KEY)
    }
    written = 0
    if not args.dry_run:
        written = upload_telemetry(
            thingsboard_url=args.thingsboard_url,
            access_token=args.access_token,
            records=records,
        )
    report = {
        "stationId": args.station,
        "requestedStart": _isoformat_utc(start),
        "requestedEnd": _isoformat_utc(end),
        "observations": len(observations),
        "telemetryRecords": len(records),
        "fieldCounts": field_counts,
        "oldestObservation": (
            datetime.fromtimestamp(records[0]["ts"] / 1000, tz=timezone.utc).isoformat()
            if records
            else None
        ),
        "newestObservation": (
            datetime.fromtimestamp(records[-1]["ts"] / 1000, tz=timezone.utc).isoformat()
            if records
            else None
        ),
        "written": written,
        "dryRun": args.dry_run,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
