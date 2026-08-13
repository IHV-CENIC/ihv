"""Resolve and distance-rank Weather.gov stations for the vineyard.

This owner contains station identity, GeoJSON adaptation, and geographic ranking. The
Weather.gov HTTP client and observation pagination remain in
:mod:`dashboard.thingsboard.weather_gov_observations`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import math

from dashboard.environmental_source_http import get_json as _http_get_json
from dashboard.thingsboard.weather_gov_observations import (
    WEATHER_GOV_BASE_URL as _WEATHER_GOV_BASE_URL,
    _WEATHER_GOV_REQUEST_HEADERS,
    _WEATHER_GOV_TIMEOUT_SECONDS,
)


VINEYARD_LATITUDE = 38.455323544
VINEYARD_LONGITUDE = -122.899242712
REFERENCE_STATION_ID = "KSTS"
REFERENCE_STATION_NAME = "Santa Rosa, Santa Rosa Sonoma County Airport"

_JsonFetcher = Callable[[str], object]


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
    fetch_json: _JsonFetcher | None = None,
) -> WeatherStation:
    """Resolve and independently distance-rank Weather.gov stations for a point.

    Args:
        latitude: Comparison-point latitude.
        longitude: Comparison-point longitude.
        fetch_json: Optional JSON reader used instead of production HTTP transport.

    Returns:
        Nearest usable station in the collection returned for the requested point.

    Raises:
        ValueError: If point or station responses are malformed or contain no usable station.
    """

    point_url = f"{_WEATHER_GOV_BASE_URL}/points/{latitude:.4f},{longitude:.4f}"
    point_payload = (
        fetch_json(point_url)
        if fetch_json is not None
        else _http_get_json(
            point_url,
            headers=_WEATHER_GOV_REQUEST_HEADERS,
            timeout_seconds=_WEATHER_GOV_TIMEOUT_SECONDS,
            allow_empty=True,
        )
    )
    if not isinstance(point_payload, dict):
        raise ValueError("Weather.gov point lookup did not return an object")
    properties = point_payload.get("properties")
    if not isinstance(properties, dict):
        raise ValueError("Weather.gov point lookup has no properties")
    station_collection_url = properties.get("observationStations")
    if not isinstance(station_collection_url, str) or not station_collection_url:
        raise ValueError("Weather.gov point lookup has no observation-station URL")
    collection = (
        fetch_json(station_collection_url)
        if fetch_json is not None
        else _http_get_json(
            station_collection_url,
            headers=_WEATHER_GOV_REQUEST_HEADERS,
            timeout_seconds=_WEATHER_GOV_TIMEOUT_SECONDS,
            allow_empty=True,
        )
    )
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


__all__ = [
    "REFERENCE_STATION_ID",
    "REFERENCE_STATION_NAME",
    "VINEYARD_LATITUDE",
    "VINEYARD_LONGITUDE",
    "WeatherStation",
    "haversine_distance_km",
    "resolve_nearest_station",
]
