"""Read and validate PurpleAir cloud samples and diagnostic local JSON."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from dashboard.environmental_source_http import get_json as _http_get_json
import dashboard.purpleair.telemetry_values as _telemetry_values
from scripts.json_helpers import (
    required_json_container as _required_json_container,
    required_json_text as _required_json_text,
)
from scripts.time_helpers import parse_aware_rfc3339_utc


DEFAULT_SENSOR_URL = "http://192.168.1.32/json"
DEFAULT_SENSOR_INDEX = 286076
DEFAULT_TIMEOUT_SECONDS = 10
PURPLEAIR_API_URL = "https://api.purpleair.com/v1"
USER_AGENT = "IHV PurpleAir telemetry collector"

API_FIELDS = (
    "name",
    "last_seen",
    "firmware_version",
    "hardware",
    "location_type",
    "confidence",
    "channel_flags",
    "channel_state",
    "rssi",
    "uptime",
    "humidity",
    "temperature",
    "pressure",
    "pm1.0_cf_1_a",
    "pm1.0_cf_1_b",
    "pm2.5_cf_1_a",
    "pm2.5_cf_1_b",
    "pm10.0_cf_1_a",
    "pm10.0_cf_1_b",
    "pm1.0_atm_a",
    "pm1.0_atm_b",
    "pm2.5_atm_a",
    "pm2.5_atm_b",
    "pm10.0_atm_a",
    "pm10.0_atm_b",
)

_JsonFetcher = Callable[[str], object]
_ApiJsonFetcher = Callable[[str, str], object]


def _api_request_headers(api_key: str) -> dict[str, str]:
    """Build the authenticated PurpleAir API request headers.

    Args:
        api_key: PurpleAir read key.

    Returns:
        JSON acceptance, collector identity, and API-key headers.

    Raises:
        ValueError: If ``api_key`` is empty.
    """

    if not api_key:
        raise ValueError("PURPLEAIR_API_KEY is required")
    return {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        "X-API-Key": api_key,
    }


def parse_sensor_timestamp(value: object) -> datetime:
    """Parse the UTC timestamp emitted by supported PurpleAir firmware.

    PurpleAir documents ``DateTime`` as ISO-8601 UTC. Deployed firmware has also emitted the
    same timestamp with slash-separated dates and a lowercase ``z``, so both representations
    are accepted without inventing a collection time.

    Args:
        value: Candidate PurpleAir ``DateTime`` value.

    Returns:
        Parsed timestamp normalized to UTC.

    Raises:
        ValueError: If the value is empty, malformed, or timezone-naive.
    """

    normalized = _required_json_text(
        value,
        "DateTime",
        error_message="PurpleAir payload requires a non-empty DateTime",
    ).replace("/", "-")
    if normalized.endswith(("Z", "z")):
        normalized = f"{normalized[:-1]}+00:00"
    try:
        return parse_aware_rfc3339_utc(normalized)
    except ValueError as error:
        if str(error) == "timestamps must include a timezone":
            raise ValueError("PurpleAir DateTime must include a timezone") from error
        raise


def fetch_local_sample(
    url: str = DEFAULT_SENSOR_URL,
    *,
    fetch_json: _JsonFetcher | None = None,
) -> dict[str, Any]:
    """Fetch one object-shaped sample with a usable sensor ID and source timestamp.

    Args:
        url: PurpleAir device-local JSON endpoint.
        fetch_json: Optional JSON reader used instead of the production HTTP transport.

    Returns:
        Validated local PurpleAir payload.

    Raises:
        ValueError: If identity, timestamp, or response shape is invalid.
        OSError: If the source request cannot be completed.
    """

    payload = (
        fetch_json(url)
        if fetch_json is not None
        else _http_get_json(
            url,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
        )
    )
    payload = _required_json_container(
        payload,
        "response",
        dict,
        error_message="PurpleAir local JSON response is not an object",
    )
    _required_json_text(
        payload.get("SensorId"),
        "SensorId",
        error_message="PurpleAir payload requires a non-empty SensorId",
    )
    parse_sensor_timestamp(payload.get("DateTime"))
    return payload


def api_sensor_url(sensor_index: int = DEFAULT_SENSOR_INDEX) -> str:
    """Build the bounded real-time API URL for the canonical live field set.

    Args:
        sensor_index: PurpleAir sensor index to include in the endpoint path.

    Returns:
        Real-time sensor URL requesting the canonical field set.
    """

    fields = ",".join(API_FIELDS)
    return f"{PURPLEAIR_API_URL}/sensors/{sensor_index}?fields={fields}"


def fetch_api_sample(
    api_key: str,
    *,
    sensor_index: int = DEFAULT_SENSOR_INDEX,
    fetch_json: _ApiJsonFetcher | None = None,
) -> dict[str, Any]:
    """Fetch and validate the exact indexed PurpleAir API sensor record.

    Args:
        api_key: PurpleAir read key.
        sensor_index: Expected PurpleAir sensor index.
        fetch_json: Optional authenticated JSON reader used instead of production transport.

    Returns:
        Validated PurpleAir sensor object.

    Raises:
        ValueError: If credentials, response shape, identity, or source time is invalid.
        OSError: If the source request cannot be completed.
    """

    headers = _api_request_headers(api_key)
    url = api_sensor_url(sensor_index)
    payload = (
        fetch_json(url, api_key)
        if fetch_json is not None
        else _http_get_json(
            url,
            headers=headers,
            timeout_seconds=30,
        )
    )
    payload = _required_json_container(
        payload,
        "response",
        dict,
        error_message="PurpleAir API response is not an object",
    )
    sensor = _required_json_container(
        payload.get("sensor"),
        "sensor",
        dict,
        error_message="PurpleAir API response has no sensor object",
    )
    if sensor.get("sensor_index") != sensor_index:
        raise ValueError("PurpleAir API returned an unexpected sensor index")
    _telemetry_values.required_nonnegative_integer(
        sensor.get("last_seen"),
        error_message="PurpleAir API sensor requires a non-negative integer last_seen",
    )
    return sensor


__all__ = [
    "DEFAULT_SENSOR_URL",
    "DEFAULT_SENSOR_INDEX",
    "DEFAULT_TIMEOUT_SECONDS",
    "API_FIELDS",
    "PURPLEAIR_API_URL",
    "USER_AGENT",
    "api_sensor_url",
    "fetch_api_sample",
    "fetch_local_sample",
    "parse_sensor_timestamp",
]
