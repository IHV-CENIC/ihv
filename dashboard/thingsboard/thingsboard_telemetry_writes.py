"""Write bounded ThingsBoard telemetry batches with shared retry policy.

Dashboard replay and correction workflows use this owner for timestamped telemetry writes so
domain-specific modules do not import transport helpers from one another.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any
from urllib.error import HTTPError, URLError

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession as _ThingsBoardSession,
    session_request as _session_request,
)


def batches(
    records: list[dict[str, Any]],
    batch_size: int,
) -> Iterator[list[dict[str, Any]]]:
    """Yield bounded batches of timestamped write records.

    Args:
        records: Timestamped ThingsBoard write records.
        batch_size: Maximum records per batch.

    Yields:
        Consecutive batches that preserve input order.

    Raises:
        ValueError: If ``batch_size`` is not positive.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    for offset in range(0, len(records), batch_size):
        yield records[offset : offset + batch_size]


def write_batch_with_retries(
    session: _ThingsBoardSession,
    *,
    path: str,
    batch: list[dict[str, Any]],
    max_attempts: int,
    retry_delay_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str | None]:
    """Write one batch with bounded exponential retry for transport failures.

    Args:
        session: Authenticated ThingsBoard session.
        path: Telemetry write API path.
        batch: Timestamped records to write.
        max_attempts: Total allowed attempts, including the initial request.
        retry_delay_seconds: Base delay multiplied exponentially after each failure.
        sleep: Delay callback, replaceable by tests.

    Returns:
        Retry count and an optional terminal error summary.

    Raises:
        ValueError: If the attempt count is not positive or the delay is negative.
    """

    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds must not be negative")

    for attempt in range(1, max_attempts + 1):
        try:
            _session_request(session, path=path, method="POST", payload=batch)
        except (HTTPError, URLError, OSError) as error:
            if attempt == max_attempts:
                return attempt - 1, f"{type(error).__name__}: {error}"
            sleep(retry_delay_seconds * (2 ** (attempt - 1)))
        else:
            return attempt - 1, None
    raise AssertionError("write retry loop exited unexpectedly")


__all__ = ["batches", "write_batch_with_retries"]
