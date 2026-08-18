"""Write ThingsBoard telemetry batches with shared retry policy.

Dashboard replay and correction workflows use this authenticated transport owner after the
pure batching policy has partitioned their timestamped records.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    session_request as _session_request,
)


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
            if isinstance(error, HTTPError):
                error.close()
            if attempt == max_attempts:
                return attempt - 1, f"{type(error).__name__}: {error}"
            sleep(retry_delay_seconds * (2 ** (attempt - 1)))
        else:
            return attempt - 1, None
    raise AssertionError("write retry loop exited unexpectedly")


__all__ = ["write_batch_with_retries"]
