"""Conventions shared by the InfluxDB runtime programs in this image.

The image copies ``dashboard/influxdb/runtime/*.py`` into ``/app`` and starts each
program by path, so these programs import each other but nothing from the wider
repository. This module holds what more than one of them needs: the operator log
line, the whole-second UTC stamp, and the InfluxDB HTTP API client.

Nothing here reads the environment at import time. The bridge Deployment supplies
``INFLUXDB_TOKEN`` and the CronJobs supply ``INFLUX_TOKEN``, so each caller keeps its
own configuration and passes the token it holds.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import urllib.error
import urllib.request
from typing import Any

API_TIMEOUT_S = 60


def log(message: object) -> None:
    """Print one stamped operator line, flushed for container log collection.

    Args:
        message: Text to print after the stamp.
    """

    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}", flush=True)


def utc_second_stamp(value: datetime) -> str:
    """Format one instant as an RFC 3339 UTC stamp at whole-second precision.

    Flux range boundaries and Kubernetes Event timestamps both take this form.

    Args:
        value: Aware instant to convert to UTC.

    Returns:
        The stamp, such as ``2026-09-07T17:15:30Z``.
    """

    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def api(
    host: str,
    path: str,
    token: str | None,
    *,
    method: str = "GET",
    body: Any = None,
) -> Any:
    """Call one InfluxDB HTTP API endpoint and decode its JSON response.

    Args:
        host: Scheme and authority of the InfluxDB server.
        path: Request path, including any query string.
        token: InfluxDB API token, or ``None`` for an unauthenticated endpoint.
        method: HTTP method to send.
        body: Object to send as a JSON request body, or ``None`` for no body.

    Returns:
        The decoded response, or an empty dictionary for an empty response body.

    Raises:
        RuntimeError: If the server returns an HTTP error status. The message
            carries the method, URL, status code, and start of the response body,
            because an InfluxDB error explains itself only in that body.
    """

    headers = {}
    if token is not None:
        headers["Authorization"] = f"Token {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        f"{host}{path}",
        method=method,
        headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with urllib.request.urlopen(request, timeout=API_TIMEOUT_S) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        # HTTPError is itself the response stream. Close it, or its file object
        # survives until garbage collection and raises ResourceWarning there.
        with error:
            detail = error.read()[:300]
        raise RuntimeError(f"{method} {host}{path} -> {error.code} {detail!r}") from None
    return json.loads(raw) if raw else {}
