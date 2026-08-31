"""Read bounded Weather.gov station observations.

This owner contains the public-source HTTP, observation-window URL, pagination, and
deduplication contracts. Station discovery and telemetry adaptation remain in their direct
owners.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any
from urllib.parse import quote, urlencode

from dashboard.environmental_source_http import get_json as _http_get_json
from dashboard.thingsboard.weather_gov_observation_pages import (
    decode_observation_page as _decode_observation_page,
)
from scripts.time_helpers import format_aware_rfc3339 as _format_aware_rfc3339
from scripts.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc


WEATHER_GOV_BASE_URL = "https://api.weather.gov"
WEATHER_GOV_USER_AGENT = "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"
_WEATHER_GOV_REQUEST_HEADERS = MappingProxyType(
    {
        "Accept": "application/geo+json, application/json",
        "User-Agent": WEATHER_GOV_USER_AGENT,
    }
)
_WEATHER_GOV_TIMEOUT_SECONDS = 30
MAX_PAGE_COUNT = 100

_JsonFetcher = Callable[[str], object]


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
    return _format_aware_rfc3339(value.astimezone(timezone.utc))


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
    fetch_json: _JsonFetcher | None = None,
    max_pages: int = MAX_PAGE_COUNT,
) -> list[dict[str, Any]]:
    """Fetch and deduplicate paginated recent observations for one station.

    Args:
        station_id: Weather.gov station identifier.
        start: Inclusive timezone-aware observation-window start.
        end: Inclusive timezone-aware observation-window end.
        fetch_json: Optional JSON reader used instead of production HTTP transport.
        max_pages: Positive pagination safety bound.

    Returns:
        Observation property dictionaries ordered by their source timestamp.

    Raises:
        ValueError: If pagination is unsafe or a response has an invalid shape.
    """

    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("Observation query timestamps must be timezone-aware")
    start_utc = start.astimezone(timezone.utc)
    end_utc = end.astimezone(timezone.utc)
    if start_utc > end_utc:
        raise ValueError("Observation query start must not be after end")
    url: str | None = station_observations_url(station_id, start=start, end=end)
    seen_urls: set[str] = set()
    observations_by_timestamp: dict[str, dict[str, Any]] = {}
    while url is not None and len(seen_urls) < max_pages:
        if url in seen_urls:
            raise ValueError("Weather.gov observation pagination repeated a URL")
        seen_urls.add(url)
        payload = (
            fetch_json(url)
            if fetch_json is not None
            else _http_get_json(
                url,
                headers=_WEATHER_GOV_REQUEST_HEADERS,
                timeout_seconds=_WEATHER_GOV_TIMEOUT_SECONDS,
                allow_empty=True,
            )
        )
        page = _decode_observation_page(payload)
        for properties in page.observations:
            timestamp = properties["timestamp"]
            try:
                observed_at = _parse_aware_rfc3339_utc(timestamp)
            except ValueError:
                continue
            if start_utc <= observed_at <= end_utc:
                observations_by_timestamp[timestamp] = properties
        url = page.next_url
    if url is not None:
        raise ValueError(f"Weather.gov observations exceeded {max_pages} pages")
    return [
        observations_by_timestamp[timestamp] for timestamp in sorted(observations_by_timestamp)
    ]


__all__ = [
    "MAX_PAGE_COUNT",
    "WEATHER_GOV_BASE_URL",
    "WEATHER_GOV_USER_AGENT",
    "fetch_station_observations",
    "format_utc_timestamp",
    "station_observations_url",
]
