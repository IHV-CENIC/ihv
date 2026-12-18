"""Read the anonymous sensor API in checked pages, with no third-party package.

The export scripts in ``sensors/sensor-exports/``, the notebook client
:mod:`sensors.influxdb.public_client`, and the reporting snapshot all read this API through
this module. It owns the bounded response read, one retry policy for transient failures, the
measurement catalog, and the checks of each readings page.
:mod:`sensors.influxdb.public_readings` owns the fields of a reading and has no transport
code, because the API server uses it too.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from http.client import HTTPException
import json
import time
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode

from sensors.influxdb.public_readings import PublicReadingsContract
from sensors.transport.http_transport import open_http_response

DEFAULT_URL = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1"
RESPONSE_LIMIT = 16 * 1024 * 1024
# The API accepts offsets up to this value, so a longer window must be split.
MAX_OFFSET = 1_000_000
_ATTEMPTS = 4
_TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})


def request_json(url: str) -> dict[str, Any]:
    """Read one bounded public JSON object, without credentials.

    Retry a 429 or 5xx status and a network failure, including a connection that drops
    during the read. The waits between the 4 attempts are 5, 10, and 15 seconds, or the
    Retry-After seconds of the response when they are longer.

    Args:
        url: Absolute URL, including any query string.

    Returns:
        The decoded JSON object.

    Raises:
        HTTPError: For another status, or for a transient status on the last attempt.
        OSError: For a network failure on the last attempt.
        ValueError: If the body exceeds :data:`RESPONSE_LIMIT` or is not a JSON object.
    """
    for attempt in range(1, _ATTEMPTS + 1):
        delay = 5 * attempt
        try:
            with open_http_response(
                url, method="GET", headers={"Accept": "application/json"}, timeout_seconds=60
            ) as response:
                raw = response.read(RESPONSE_LIMIT + 1)
        except HTTPError as error:
            retry_after = error.headers.get("Retry-After", "")
            error.close()
            if attempt == _ATTEMPTS or error.code not in _TRANSIENT_STATUSES:
                raise
            if retry_after.isascii() and retry_after.isdigit():
                delay = max(delay, int(retry_after))
        except (OSError, HTTPException):
            if attempt == _ATTEMPTS:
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


def _page(
    base_url: str, path: str, params: dict[str, str | int] | None = None
) -> dict[str, Any]:
    """Read one API path, with its query parameters."""
    url = f"{base_url.rstrip('/')}/{path}"
    if params:
        url += "?" + urlencode(params)
    return request_json(url)


def measurement_catalog(base_url: str = DEFAULT_URL) -> list[str]:
    """Return the names in the live measurement catalog, in sorted order.

    Raises:
        ValueError: If the catalog is empty, repeats a name, or holds a value that is not a
            name.
    """
    names = _page(base_url, "measurements").get("measurements")
    if (
        not isinstance(names, list)
        or not names
        or not all(isinstance(name, str) and name for name in names)
        or len(set(names)) != len(names)
    ):
        raise ValueError("Invalid public measurement catalog.")
    return sorted(names)


def window_readings(
    measurement: str,
    start: datetime,
    stop: datetime,
    *,
    contract: PublicReadingsContract,
    limit: int,
    base_url: str = DEFAULT_URL,
) -> Iterator[dict[str, Any]]:
    """Yield the checked readings of one measurement in one window, page by page.

    The API echoes each selection in UTC, so the request sends UTC times. Each page must
    come from the standby, echo the selection, hold at most ``limit`` readings, and give the
    next offset as ``offset + limit`` or as null on the last page. Each reading must pass
    the contract and have a timezone-aware time inside the window. An empty page with a next
    offset continues the read.

    Args:
        measurement: A name from the measurement catalog.
        start: Inclusive timezone-aware start.
        stop: Exclusive timezone-aware stop.
        contract: The optional field groups to request and check.
        limit: Readings per page, 1 to 50,000.
        base_url: The anonymous API root.

    Yields:
        Readings in page order.

    Raises:
        ValueError: If a page or a reading breaks one of the checks.
    """
    left, right = start.astimezone(timezone.utc), stop.astimezone(timezone.utc)
    offset = 0
    while True:
        selection: dict[str, str | int] = {
            "measurement": measurement,
            "start": left.isoformat(),
            "stop": right.isoformat(),
            "limit": limit,
            "offset": offset,
        }
        page = _page(base_url, "readings", {**selection, **contract.query_flags})
        if page.get("source") != "influxdb-standby" or any(
            page.get(key) != value for key, value in selection.items()
        ):
            raise ValueError("API response selection differs from the request.")
        if "next_offset" not in page:
            raise ValueError("API response is missing the pagination cursor.")
        cursor = page["next_offset"]
        if cursor is not None and (
            type(cursor) is not int or cursor != offset + limit or cursor > MAX_OFFSET
        ):
            raise ValueError("Invalid API pagination cursor. Try a shorter export range.")
        rows = page.get("readings")
        if not isinstance(rows, list) or len(rows) > limit:
            raise ValueError("Invalid API reading count.")
        for row in contract.readings(page, measurement):
            raw_time = row["time"]
            if not isinstance(raw_time, str):
                raise ValueError("Invalid API reading timestamp.")
            stamp = datetime.fromisoformat(raw_time)
            if stamp.tzinfo is None or not left <= stamp < right:
                raise ValueError("API reading lies outside its requested window.")
            yield row
        if cursor is None:
            return
        offset = cursor
