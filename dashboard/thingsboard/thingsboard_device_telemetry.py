"""Write timestamped telemetry through a ThingsBoard device-scoped access token.

The Weather.gov rolling collector and the historical KSTS backfill share this least-privilege
sink. Pure batch partitioning, tenant authentication, and server-side telemetry mutation
remain with their direct ThingsBoard owners.
"""

from __future__ import annotations

from collections.abc import Callable
from time import sleep as _sleep
from typing import Any
from urllib.parse import quote

from dashboard.thingsboard.thingsboard_telemetry_batches import (
    iter_telemetry_batches as _iter_telemetry_batches,
)
from dashboard.thingsboard.thingsboard_transport import api_request as _api_request


JsonRequester = Callable[..., object]

_USER_AGENT = "IHV vineyard weather comparison (https://ihv.ucdavis.edu)"


def upload_telemetry(
    *,
    thingsboard_url: str,
    access_token: str,
    records: list[dict[str, Any]],
    request: JsonRequester = _api_request,
    batch_size: int = 500,
    batch_delay_seconds: float = 0,
) -> int:
    """Upload timestamped records through one device-scoped HTTP token.

    Args:
        thingsboard_url: Base URL of the target ThingsBoard deployment.
        access_token: Dedicated device access token.
        records: Timestamped telemetry records to write.
        request: Injectable shared JSON request transport.
        batch_size: Positive maximum records per request.
        batch_delay_seconds: Nonnegative pause between successful batches.

    Returns:
        Number of records submitted after every batch succeeds.

    Raises:
        ValueError: If the base URL, token, or batch size is invalid.
    """

    if not thingsboard_url.strip():
        raise ValueError("ThingsBoard URL is required")
    if not access_token:
        raise ValueError("ThingsBoard device access token is required")
    if batch_delay_seconds < 0:
        raise ValueError("batch_delay_seconds must be non-negative")
    base_url = thingsboard_url.rstrip("/")
    path = f"/api/v1/{quote(access_token, safe='')}/telemetry"
    written = 0
    for batch in _iter_telemetry_batches(records, batch_size):
        request(
            base_url=base_url,
            path=path,
            method="POST",
            headers={
                "Accept": "application/geo+json, application/json",
                "User-Agent": _USER_AGENT,
            },
            ssl_context=None,
            payload=batch,
            timeout_seconds=30,
        )
        written += len(batch)
        if batch_delay_seconds and written < len(records):
            _sleep(batch_delay_seconds)
    return written


__all__ = ["upload_telemetry"]
