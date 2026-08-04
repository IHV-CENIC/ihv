"""Read and validate PurpleAir cloud samples and diagnostic local JSON."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import json
from typing import Any
from urllib.request import Request, urlopen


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

JsonFetcher = Callable[[str], object]
ApiJsonFetcher = Callable[[str, str], object]


def get_json(url: str) -> object:
    """Return one decoded local PurpleAir JSON response."""

    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        method="GET",
    )
    with urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
        body = response.read().decode("utf-8")
    return json.loads(body)


def get_api_json(url: str, api_key: str) -> object:
    """Return one decoded PurpleAir API response using the caller's read key."""

    if not api_key:
        raise ValueError("PURPLEAIR_API_KEY is required")
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "X-API-Key": api_key,
        },
        method="GET",
    )
    with urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    return json.loads(body)


def parse_sensor_timestamp(value: object) -> datetime:
    """Parse the UTC timestamp emitted by supported PurpleAir firmware.

    PurpleAir documents ``DateTime`` as ISO-8601 UTC. Deployed firmware has also emitted the
    same timestamp with slash-separated dates and a lowercase ``z``, so both representations
    are accepted without inventing a collection time.
    """

    if not isinstance(value, str) or not value.strip():
        raise ValueError("PurpleAir payload requires a non-empty DateTime")
    normalized = value.strip().replace("/", "-")
    if normalized.endswith(("Z", "z")):
        normalized = f"{normalized[:-1]}+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError("PurpleAir DateTime must include a timezone")
    return parsed.astimezone(timezone.utc)


def fetch_local_sample(
    url: str = DEFAULT_SENSOR_URL,
    *,
    fetch_json: JsonFetcher = get_json,
) -> dict[str, Any]:
    """Fetch one object-shaped sample with a usable sensor ID and source timestamp."""

    payload = fetch_json(url)
    if not isinstance(payload, dict):
        raise ValueError("PurpleAir local JSON response is not an object")
    sensor_id = payload.get("SensorId")
    if not isinstance(sensor_id, str) or not sensor_id.strip():
        raise ValueError("PurpleAir payload requires a non-empty SensorId")
    parse_sensor_timestamp(payload.get("DateTime"))
    return payload


def api_sensor_url(sensor_index: int = DEFAULT_SENSOR_INDEX) -> str:
    """Build the bounded real-time API URL for the canonical live field set."""

    fields = ",".join(API_FIELDS)
    return f"{PURPLEAIR_API_URL}/sensors/{sensor_index}?fields={fields}"


def fetch_api_sample(
    api_key: str,
    *,
    sensor_index: int = DEFAULT_SENSOR_INDEX,
    fetch_json: ApiJsonFetcher = get_api_json,
) -> dict[str, Any]:
    """Fetch and validate the exact indexed PurpleAir API sensor record."""

    payload = fetch_json(api_sensor_url(sensor_index), api_key)
    if not isinstance(payload, dict):
        raise ValueError("PurpleAir API response is not an object")
    sensor = payload.get("sensor")
    if not isinstance(sensor, dict):
        raise ValueError("PurpleAir API response has no sensor object")
    if sensor.get("sensor_index") != sensor_index:
        raise ValueError("PurpleAir API returned an unexpected sensor index")
    last_seen = sensor.get("last_seen")
    if isinstance(last_seen, bool) or not isinstance(last_seen, int) or last_seen < 0:
        raise ValueError("PurpleAir API sensor requires a non-negative integer last_seen")
    return sensor


__all__ = [
    "DEFAULT_SENSOR_URL",
    "DEFAULT_SENSOR_INDEX",
    "DEFAULT_TIMEOUT_SECONDS",
    "API_FIELDS",
    "ApiJsonFetcher",
    "JsonFetcher",
    "PURPLEAIR_API_URL",
    "USER_AGENT",
    "api_sensor_url",
    "fetch_api_sample",
    "fetch_local_sample",
    "get_api_json",
    "get_json",
    "parse_sensor_timestamp",
]
