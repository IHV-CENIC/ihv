"""Capture bounded anonymous API pages, adapted from ECE 514's api_checkpoint.py."""

from collections.abc import Iterator
from datetime import datetime, timedelta
import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sensors.influxdb.public_readings import PublicReadingsContract

API = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1"
CONTRACT = PublicReadingsContract(include_metadata=True, include_quality=True)
READING_FIELDS = frozenset(CONTRACT.columns)
LIMIT = 10_000
MAX_OFFSET = 1_000_000
RESPONSE_LIMIT = 16 * 1024 * 1024
WINDOW = timedelta(days=7)


def request_page(path: str, params: dict[str, str | int] | None = None) -> dict[str, Any]:
    """Read a bounded catalog or readings response from the sensor API."""
    url = f"{API}/{path}"
    if params is not None:
        url += "?" + urlencode(params)
    return request_json(url)


def request_json(url: str) -> dict[str, Any]:
    """Read bounded public JSON without credentials and retry transient failures."""
    request = Request(url, headers={"Accept": "application/json"})
    for attempt in range(1, 5):
        delay = 5 * attempt
        try:
            with urlopen(request, timeout=60) as response:
                raw = response.read(RESPONSE_LIMIT + 1)
        except HTTPError as error:
            retry_after = error.headers.get("Retry-After", "")
            error.close()
            if attempt == 4 or error.code not in {429, 500, 502, 503, 504}:
                raise
            if retry_after.isascii() and retry_after.isdigit():
                delay = max(delay, int(retry_after))
        except (URLError, TimeoutError):
            if attempt == 4:
                raise
        else:
            if len(raw) > RESPONSE_LIMIT:
                raise ValueError("API response exceeds 16 MiB.")
            page = json.loads(raw)
            if not isinstance(page, dict):
                raise ValueError("Expected an API response object.")
            return page
        time.sleep(delay)
    raise RuntimeError("API request did not complete.")


def list_measurements() -> list[str]:
    """Return the live public measurement catalog."""
    names = request_page("measurements").get("measurements")
    if (
        not isinstance(names, list)
        or not names
        or not all(isinstance(name, str) and name for name in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("Invalid public measurement catalog.")
    return sorted(names)


def capture_window(
    measurement: str, start: datetime, stop: datetime
) -> Iterator[dict[str, Any]]:
    """Yield checked readings from one fixed window, including after empty pages."""
    offset = 0
    while True:
        selection: dict[str, str | int] = {
            "measurement": measurement,
            "start": start.isoformat(),
            "stop": stop.isoformat(),
            "limit": LIMIT,
            "offset": offset,
        }
        page = request_page(
            "readings",
            {**selection, "include_metadata": "true", "include_quality": "true"},
        )
        if page.get("source") != "influxdb-standby" or any(
            page.get(key) != value for key, value in selection.items()
        ):
            raise ValueError("API response selection differs from the request.")
        if "next_offset" not in page:
            raise ValueError("API response is missing the pagination cursor.")
        cursor = page["next_offset"]
        if cursor is not None and (
            type(cursor) is not int or cursor != offset + LIMIT or cursor > MAX_OFFSET
        ):
            raise ValueError("Invalid API pagination cursor. Try a shorter export range.")
        rows = page.get("readings")
        if not isinstance(rows, list) or len(rows) > LIMIT:
            raise ValueError("Invalid API reading count.")
        for row in CONTRACT.readings(page, measurement):
            if row.keys() != READING_FIELDS:
                raise ValueError("API response is missing inventory fields.")
            raw_time = row["time"]
            if not isinstance(raw_time, str):
                raise ValueError("Invalid API reading timestamp.")
            stamp = datetime.fromisoformat(raw_time)
            if stamp.tzinfo is None or not start <= stamp < stop:
                raise ValueError("API reading lies outside its requested window.")
            yield row
        if cursor is None:
            return
        offset = cursor


def capture_readings(
    measurements: list[str], start: datetime, stop: datetime
) -> Iterator[dict[str, Any]]:
    """Capture successive seven-day UTC windows without retaining the full dataset."""
    left = start
    while left < stop:
        right = left + min(WINDOW, stop - left)
        for measurement in measurements:
            yield from capture_window(measurement, left, right)
        left = right
