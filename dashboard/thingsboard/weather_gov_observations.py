"""Read bounded Weather.gov station observations.

This owner contains the public-source HTTP, observation-window URL, pagination, and
deduplication contracts. Station discovery and telemetry adaptation remain in their direct
owners.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import json
from typing import Any
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


WEATHER_GOV_BASE_URL = "https://api.weather.gov"
WEATHER_GOV_USER_AGENT = "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"
MAX_PAGE_COUNT = 100

JsonFetcher = Callable[[str], object]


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


__all__ = [
    "JsonFetcher",
    "MAX_PAGE_COUNT",
    "WEATHER_GOV_BASE_URL",
    "WEATHER_GOV_USER_AGENT",
    "fetch_station_observations",
    "format_utc_timestamp",
    "get_json",
    "station_observations_url",
]
