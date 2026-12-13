"""Apply Weather.gov request policy for station discovery and observations."""

from __future__ import annotations

from types import MappingProxyType

from sensors.transport.http_transport import get_json as _http_get_json


WEATHER_GOV_BASE_URL = "https://api.weather.gov"
WEATHER_GOV_USER_AGENT = "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"
_WEATHER_GOV_REQUEST_HEADERS = MappingProxyType(
    {
        "Accept": "application/geo+json, application/json",
        "User-Agent": WEATHER_GOV_USER_AGENT,
    }
)
_WEATHER_GOV_TIMEOUT_SECONDS = 30


def fetch_json(url: str) -> object:
    """Read one Weather.gov URL with the shared source request policy.

    Args:
        url: Absolute source URL.

    Returns:
        Decoded JSON value, or ``None`` for an empty response body.

    Raises:
        ValueError: If the response body is invalid JSON.
        OSError: If the request cannot be completed.
    """

    return _http_get_json(
        url,
        headers=_WEATHER_GOV_REQUEST_HEADERS,
        timeout_seconds=_WEATHER_GOV_TIMEOUT_SECONDS,
        allow_empty=True,
    )


__all__ = ["WEATHER_GOV_BASE_URL", "WEATHER_GOV_USER_AGENT", "fetch_json"]
