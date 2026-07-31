"""Write timestamped telemetry through a ThingsBoard device-scoped access token.

The Weather.gov rolling collector and the historical KSTS backfill share this least-privilege
sink. Pure batch partitioning, tenant authentication, and server-side telemetry mutation
remain with their direct ThingsBoard owners.
"""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

from dashboard.thingsboard.thingsboard_telemetry_batches import (
    iter_telemetry_batches as _iter_telemetry_batches,
)


JsonPoster = Callable[[str, object], object]

_USER_AGENT = "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"


def _post_json(url: str, payload: object) -> object:
    """Post one JSON document using the collector's standard-library transport.

    Args:
        url: Absolute ThingsBoard device telemetry endpoint.
        payload: JSON-compatible telemetry batch.

    Returns:
        Decoded JSON response, or ``None`` for an empty response body.
    """

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/geo+json, application/json",
            "Content-Type": "application/json",
            "User-Agent": _USER_AGENT,
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    return json.loads(body) if body else None


def upload_telemetry(
    *,
    thingsboard_url: str,
    access_token: str,
    records: list[dict[str, Any]],
    post: JsonPoster = _post_json,
    batch_size: int = 500,
) -> int:
    """Upload timestamped records through one device-scoped HTTP token.

    Args:
        thingsboard_url: Base URL of the target ThingsBoard deployment.
        access_token: Dedicated device access token.
        records: Timestamped telemetry records to write.
        post: Injectable JSON POST transport.
        batch_size: Positive maximum records per request.

    Returns:
        Number of records submitted after every batch succeeds.

    Raises:
        ValueError: If the base URL, token, or batch size is invalid.
    """

    if not thingsboard_url.strip():
        raise ValueError("ThingsBoard URL is required")
    if not access_token:
        raise ValueError("ThingsBoard device access token is required")
    endpoint = f"{thingsboard_url.rstrip('/')}/api/v1/{quote(access_token, safe='')}/telemetry"
    written = 0
    for batch in _iter_telemetry_batches(records, batch_size):
        post(endpoint, batch)
        written += len(batch)
    return written


__all__ = ["upload_telemetry"]
