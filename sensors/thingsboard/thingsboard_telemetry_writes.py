"""Write ThingsBoard device telemetry in batches with one shared retry policy.

Dashboard replay, backfill, and repair workflows use this authenticated transport owner.
It owns the device telemetry path and the default retry policy, splits records with the pure
batching policy, and stops a device write at the first batch that keeps failing. Each caller
keeps its own failure rule.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping, MutableMapping
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError

from sensors.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from sensors.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    session_request as _session_request,
)


def write_device_batch(
    session: _ThingsBoardSession,
    device_id: str,
    batch: list[dict[str, Any]],
    *,
    max_attempts: int = 3,
    retry_delay_seconds: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str | None]:
    """Write one batch to one device with bounded exponential retry for transport failures.

    Args:
        session: Authenticated ThingsBoard session.
        device_id: ThingsBoard device ID.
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

    path = f"/api/plugins/telemetry/DEVICE/{device_id}/timeseries/ANY"
    for attempt in range(1, max_attempts + 1):
        try:
            _session_request(session, path=path, method="POST", payload=batch)
        except OSError as error:
            if isinstance(error, HTTPError):
                error.close()
            if attempt == max_attempts:
                return attempt - 1, f"{type(error).__name__}: {error}"
            sleep(retry_delay_seconds * (2 ** (attempt - 1)))
        else:
            return attempt - 1, None
    raise AssertionError("write retry loop exited unexpectedly")


@dataclass(frozen=True)
class TelemetryBatchWrite:
    """Result of one device telemetry batch.

    Attributes:
        batch: Records sent in the request.
        retries: Attempts after the first request.
        failure: Error summary after the last attempt failed, or None after a write.
    """

    batch: list[dict[str, Any]]
    retries: int
    failure: str | None


def write_device_telemetry(
    session: _ThingsBoardSession,
    device_id: str,
    records: list[dict[str, Any]],
    *,
    batch_size: int,
    max_attempts: int = 3,
    retry_delay_seconds: float = 1.0,
) -> Iterator[TelemetryBatchWrite]:
    """Write one device's records in input order, one batch for each request.

    The iterator gives each batch result before it sends the next batch, so a caller can
    count progress as batches land. It sends no batch after a failed batch.

    Args:
        session: Authenticated ThingsBoard session.
        device_id: ThingsBoard device ID.
        records: Timestamped records to write.
        batch_size: Maximum records in one request.
        max_attempts: Total attempts for each batch, including the first request.
        retry_delay_seconds: Base delay before the second attempt of a batch.

    Yields:
        One result for each batch sent, the last of which can hold a failure.

    Raises:
        ValueError: If the batch size or the retry policy is not valid.
    """

    for batch in iter_telemetry_batches(records, batch_size):
        retries, failure = write_device_batch(
            session,
            device_id,
            batch,
            max_attempts=max_attempts,
            retry_delay_seconds=retry_delay_seconds,
        )
        yield TelemetryBatchWrite(batch, retries, failure)
        if failure is not None:
            return


def write_planned_device_telemetry(
    session: _ThingsBoardSession,
    writes: Mapping[str, list[dict[str, Any]]],
    report: MutableMapping[str, Any],
) -> None:
    """Write planned repair records for each device in 500-record batches.

    The report counts each batch when it lands, so a stopped run still records what it
    wrote. The first batch that keeps failing sets ``write_failure`` and stops the run.

    Args:
        session: Authenticated ThingsBoard session.
        writes: Planned records keyed by ThingsBoard device ID.
        report: Repair report with ``write_retry_count``, ``written_record_count``, and
            ``written_value_count`` counters, updated in place.
    """

    for device_id, records in writes.items():
        for write in write_device_telemetry(session, device_id, records, batch_size=500):
            report["write_retry_count"] += write.retries
            if write.failure is not None:
                report["write_failure"] = write.failure
                return
            report["written_record_count"] += len(write.batch)
            report["written_value_count"] += sum(
                len(record["values"]) for record in write.batch
            )


__all__ = [
    "TelemetryBatchWrite",
    "write_device_batch",
    "write_device_telemetry",
    "write_planned_device_telemetry",
]
