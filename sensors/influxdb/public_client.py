"""Read sanitized anonymous sensor responses without sending any client credential."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

from sensors.influxdb.public_readings import PublicReadingsContract, SENSOR_ALIAS


DEFAULT_URL = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1"
_RESPONSE_LIMIT = 16 * 1024 * 1024


def _get_json(base_url: str, path: str, params: dict[str, str | int]) -> dict[str, Any]:
    """Read a bounded JSON response with no authorization header or token fallback."""
    url = f"{base_url.rstrip('/')}/{path}"
    if params:
        url += "?" + urlencode(params)
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=60) as response:
        data = response.read(_RESPONSE_LIMIT + 1)
    if len(data) > _RESPONSE_LIMIT:
        raise ValueError("Public response exceeds its size limit.")
    payload = json.loads(data)
    if not isinstance(payload, dict):
        raise ValueError("Invalid public API response.")
    return payload


def public_measurements(*, base_url: str = DEFAULT_URL) -> list[str]:
    """List the public measurement aliases advertised by the sanitized API."""
    names = _get_json(base_url, "measurements", {}).get("measurements")
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("Invalid public measurement catalog.")
    return names


def load_public_readings(
    measurements: tuple[str, ...],
    *,
    start: str,
    stop: str,
    sensors: tuple[str, ...] = (),
    base_url: str = DEFAULT_URL,
    include_metadata: bool = False,
    include_quality: bool = False,
    include_depth: bool = False,
) -> pd.DataFrame:
    """Fetch all pages in one bounded window, retaining only the public response contract.

    Args:
        measurements: Public measurement aliases from the measurement catalog.
        start: Inclusive timezone-aware timestamp.
        stop: Exclusive timezone-aware timestamp, at most 31 days after start.
        sensors: Optional public sensor aliases to select after each page is read.
        include_metadata: Include approved device identity and inventory location fields.
        include_quality: Require and retain the approved packet-quality fields.
        include_depth: Require and retain each probe reading's installed depth in cm.
        base_url: Anonymous API root. No private credential is used, even if configured.

    Returns:
        Time-ordered readings, with inventory metadata when requested.

    Raises:
        ValueError: The selection or returned public contract is invalid.
    """
    left = datetime.fromisoformat(start.replace("Z", "+00:00"))
    right = datetime.fromisoformat(stop.replace("Z", "+00:00"))
    if left.tzinfo is None or right.tzinfo is None:
        raise ValueError("Public readings require timezone-aware timestamps.")
    if not timedelta(0) < right - left <= timedelta(days=31):
        raise ValueError("Select a positive public window of at most 31 days.")
    if not measurements or len(set(measurements)) != len(measurements):
        raise ValueError("Select distinct public measurements.")
    if any(not SENSOR_ALIAS.fullmatch(alias) for alias in sensors):
        raise ValueError("Select public sensor aliases, not device identifiers.")
    rows = []
    contract = PublicReadingsContract(
        include_metadata=include_metadata,
        include_quality=include_quality,
        include_depth=include_depth,
    )
    for measurement in measurements:
        offset = 0
        while True:
            params: dict[str, str | int] = {
                "measurement": measurement,
                "start": left.astimezone(timezone.utc).isoformat(),
                "stop": right.astimezone(timezone.utc).isoformat(),
                "limit": 10000 if include_metadata or include_quality else 50000,
                "offset": offset,
            }
            if include_metadata:
                params["include_metadata"] = "true"
            if include_quality:
                params["include_quality"] = "true"
            if include_depth:
                params["include_depth"] = "true"
            page = _get_json(base_url, "readings", params)
            for row in contract.readings(page, measurement):
                if not sensors or row["sensor"] in sensors:
                    rows.append(row)
            next_offset = page.get("next_offset")
            if next_offset is None:
                break
            if (
                isinstance(next_offset, bool)
                or not isinstance(next_offset, int)
                or not offset < next_offset <= 1000000
            ):
                raise ValueError("Invalid public pagination offset.")
            offset = next_offset
    frame = pd.DataFrame.from_records(rows, columns=list(contract.columns))
    frame["time"] = pd.to_datetime(frame["time"], utc=True, format="ISO8601")
    return frame.sort_values(["time", "sensor", "measurement"], ignore_index=True)
