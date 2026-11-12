"""Read sanitized anonymous sensor responses without sending any client credential."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import re
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

from sensors.influxdb.public_quality import QUALITY_VALUES


DEFAULT_URL = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1"
COLUMNS = ("time", "sensor", "measurement", "value")
METADATA_COLUMNS = (
    "device_name",
    "dev_eui",
    "block",
    "label",
    "slope",
    "fix",
    "description",
    "application_name",
    "latitude",
    "longitude",
    "altitude_asl_m",
)
_ALIAS = re.compile(r"sensor-[0-9a-f]{24}")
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
) -> pd.DataFrame:
    """Fetch all pages in one bounded window, retaining only the public response contract.

    Args:
        measurements: Public measurement aliases from the measurement catalog.
        start: Inclusive timezone-aware timestamp.
        stop: Exclusive timezone-aware timestamp, at most 31 days after start.
        sensors: Optional public sensor aliases to select after each page is read.
        include_metadata: Include approved device identity and inventory location fields.
        include_quality: Require and retain the approved packet-quality fields.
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
    if any(not _ALIAS.fullmatch(alias) for alias in sensors):
        raise ValueError("Select public sensor aliases, not device identifiers.")
    rows = []
    selected_columns = COLUMNS + (tuple(QUALITY_VALUES) if include_quality else ())
    schemas = [set(selected_columns)]
    if include_metadata:
        schemas.append(set(selected_columns + METADATA_COLUMNS))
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
            page = _get_json(base_url, "readings", params)
            readings = page.get("readings")
            if not isinstance(readings, list):
                raise ValueError("Invalid public readings response.")
            for row in readings:
                if not isinstance(row, dict) or set(row) not in schemas:
                    raise ValueError("Unexpected fields in public readings response.")
                value = row["value"]
                if (
                    row["measurement"] != measurement
                    or not isinstance(row["sensor"], str)
                    or not _ALIAS.fullmatch(row["sensor"])
                    or isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                ):
                    raise ValueError("Invalid public reading values.")
                for key in METADATA_COLUMNS:
                    item = row.get(key)
                    if item is None:
                        continue
                    if key in {"latitude", "longitude", "altitude_asl_m"}:
                        if (
                            isinstance(item, bool)
                            or not isinstance(item, (int, float))
                            or not math.isfinite(item)
                        ):
                            raise ValueError("Invalid public metadata values.")
                    elif not isinstance(item, str):
                        raise ValueError("Invalid public metadata values.")
                if include_quality:
                    for key, allowed in QUALITY_VALUES.items():
                        item = row[key]
                        if measurement.startswith("matric_"):
                            if not isinstance(item, str) or item not in allowed:
                                raise ValueError("Invalid public quality values.")
                        elif item is not None:
                            raise ValueError("Invalid public quality values.")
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
    columns = (
        COLUMNS
        + (METADATA_COLUMNS if include_metadata else ())
        + (tuple(QUALITY_VALUES) if include_quality else ())
    )
    frame = pd.DataFrame.from_records(rows, columns=list(columns))
    frame["time"] = pd.to_datetime(frame["time"], utc=True, format="ISO8601")
    return frame.sort_values(["time", "sensor", "measurement"], ignore_index=True)
