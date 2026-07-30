"""Read and normalize bounded Weather.gov station observations.

This owner contains the public-source HTTP, station-selection, pagination, and telemetry-record
adaptation contracts. Command-line composition and ThingsBoard device-token writes remain in
their direct owners.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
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
MAX_PAGE_COUNT = 100

JsonFetcher = Callable[[str], object]


@dataclass(frozen=True)
class WeatherStation:
    """Describe a Weather.gov observation station relative to the vineyard.

    Attributes:
        station_id: Weather.gov station identifier.
        name: Weather.gov display name.
        latitude: WGS84 station latitude.
        longitude: WGS84 station longitude.
        distance_km: Great-circle distance from the requested comparison point.
    """

    station_id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float


def get_json(url: str) -> object:
    """Fetch one Weather.gov JSON document with the project user agent.

    Args:
        url: Absolute Weather.gov endpoint URL.

    Returns:
        Decoded JSON value, or ``None`` for an empty response body.
    """

    request = Request(
        url,
        headers={
            "Accept": "application/geo+json, application/json",
            "User-Agent": WEATHER_GOV_USER_AGENT,
        },
        method="GET",
    )
    with urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    return json.loads(body) if body else None


def haversine_distance_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Return the great-circle distance between two WGS84 points.

    Args:
        latitude_a: First point latitude in decimal degrees.
        longitude_a: First point longitude in decimal degrees.
        latitude_b: Second point latitude in decimal degrees.
        longitude_b: Second point longitude in decimal degrees.

    Returns:
        Great-circle distance in kilometres.
    """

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
    """Normalize one station feature and calculate its point distance.

    Args:
        feature: Candidate GeoJSON feature from the station collection.
        latitude: Comparison-point latitude.
        longitude: Comparison-point longitude.

    Returns:
        Normalized station, or ``None`` when required feature fields are invalid.
    """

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
    """Resolve and independently distance-rank Weather.gov stations for a point.

    Args:
        latitude: Comparison-point latitude.
        longitude: Comparison-point longitude.
        fetch_json: Injectable JSON GET function used by tests and the live source client.

    Returns:
        Nearest usable station in the collection returned for the requested point.

    Raises:
        ValueError: If point or station responses are malformed or contain no usable station.
    """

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


def format_utc_timestamp(value: datetime) -> str:
    """Normalize one aware timestamp to the Weather.gov UTC query form.

    Args:
        value: Timezone-aware timestamp.

    Returns:
        ISO-8601 UTC timestamp ending in ``Z``.

    Raises:
        ValueError: If ``value`` is timezone-naive.
    """

    if value.tzinfo is None:
        raise ValueError("Observation query timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def station_observations_url(
    station_id: str,
    *,
    start: datetime,
    end: datetime,
) -> str:
    """Build one bounded Weather.gov observation-history URL.

    Args:
        station_id: Weather.gov station identifier.
        start: Inclusive timezone-aware window start.
        end: Inclusive timezone-aware window end.

    Returns:
        Absolute observations endpoint URL with a bounded 500-row page request.
    """

    query = urlencode(
        {
            "start": format_utc_timestamp(start),
            "end": format_utc_timestamp(end),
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
    """Fetch and deduplicate paginated recent observations for one station.

    Args:
        station_id: Weather.gov station identifier.
        start: Inclusive timezone-aware observation-window start.
        end: Inclusive timezone-aware observation-window end.
        fetch_json: Injectable JSON GET function.
        max_pages: Positive pagination safety bound.

    Returns:
        Observation property dictionaries ordered by their source timestamp.

    Raises:
        ValueError: If pagination is unsafe or a response has an invalid shape.
    """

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
    """Convert finite Weather.gov temperature and humidity to telemetry records.

    Args:
        observations: Weather.gov observation property dictionaries.

    Returns:
        Timestamped ThingsBoard-compatible records containing only bounded finite fields.
    """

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


__all__ = [
    "HUMIDITY_KEY",
    "MAX_PAGE_COUNT",
    "REFERENCE_STATION_ID",
    "REFERENCE_STATION_NAME",
    "TEMPERATURE_KEY",
    "VINEYARD_LATITUDE",
    "VINEYARD_LONGITUDE",
    "WEATHER_GOV_BASE_URL",
    "WEATHER_GOV_USER_AGENT",
    "WeatherStation",
    "fetch_station_observations",
    "format_utc_timestamp",
    "get_json",
    "haversine_distance_km",
    "observation_telemetry_records",
    "resolve_nearest_station",
    "station_observations_url",
]
