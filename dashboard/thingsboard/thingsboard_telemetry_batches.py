"""Partition timestamped ThingsBoard telemetry records independently of transport.

Authenticated tenant writes and device-token uploads share this pure owner so their HTTP
transports do not maintain duplicate size validation or slicing policy.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any


def iter_telemetry_batches(
    records: list[dict[str, Any]],
    batch_size: int,
) -> Iterator[list[dict[str, Any]]]:
    """Yield bounded telemetry batches while preserving input order.

    Args:
        records: Timestamped ThingsBoard telemetry records.
        batch_size: Positive maximum records per request.

    Yields:
        Consecutive record batches in input order.

    Raises:
        ValueError: If ``batch_size`` is not positive.
    """

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    for offset in range(0, len(records), batch_size):
        yield records[offset : offset + batch_size]


__all__ = ["iter_telemetry_batches"]
