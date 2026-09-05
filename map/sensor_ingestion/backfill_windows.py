"""Read, verify, and persist one bounded window of reconciled sensor history.

Every window is atomic: a window is only reused when an independent Influx count agrees with
what Postgres already holds, and a written window is re-counted before it is reported. That
verification is the reason a window is a unit at all, so it lives here rather than inside the
backfill command, which owns argument parsing, connection lifetime, and final reporting.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import sys
import time
from typing import TypeVar
from urllib.error import HTTPError, URLError

from map.sensor_ingestion import backfill_reports
from map.sensor_ingestion.influx_history import count_influx_uplinks, read_influx_window
from map.sensor_ingestion.repository import SensorRepository
from scripts.time_helpers import format_aware_rfc3339

_ResultT = TypeVar("_ResultT")


@dataclass(frozen=True)
class InfluxWindowSource:
    """Read scope shared by every window in one backfill run.

    Attributes:
        base_url: InfluxDB base URL.
        token: Read token used for both the count and the window read.
        org: InfluxDB organization.
        bucket: InfluxDB bucket holding reconciled uplinks.
        device_name: Optional exact Influx device name limiting every query.
        refresh_existing: Reread and merge count-matched windows instead of reusing them.
    """

    base_url: str
    token: str
    org: str
    bucket: str
    device_name: str | None
    refresh_existing: bool


@dataclass(frozen=True)
class WindowOutcome:
    """One verified window's contribution to the run totals and its report row.

    Attributes:
        uplink_count: Verified uplink count for the window.
        payload_count: Uplinks in the window that carry a decoded object payload.
        report: Serialized window report row.
    """

    uplink_count: int
    payload_count: int
    report: dict[str, object]


def backfill_window(
    source: InfluxWindowSource,
    *,
    start: datetime,
    stop: datetime,
    repository: SensorRepository | None,
) -> WindowOutcome:
    """Reuse, or read and persist, one bounded history window.

    A non-empty prior window is reused only when an independent Influx count matches what
    Postgres holds and no metadata refresh was requested. Otherwise the window is reread, and
    a persisted window is re-counted so a partial write cannot be reported as complete.

    Args:
        source: Influx read scope shared by the run.
        start: Inclusive window start.
        stop: Exclusive window end.
        repository: Open repository, or ``None`` for a dry run that never writes.

    Returns:
        The window's verified counts and its serialized report row.

    Raises:
        ValueError: If the count query and the window read disagree, or if the persisted row
            count does not match what was read.
        OSError: If Influx reads fail after the bounded retries.

    Side Effects:
        Writes uplinks to ``repository`` unless the window is reused.
    """

    window_start = format_aware_rfc3339(start)
    window_stop = format_aware_rfc3339(stop)
    source_count: int | None = None
    persisted_before = None
    payload_count = 0
    reused_existing_rows = False
    if repository is not None:
        persisted_before, payload_count = repository.historical_window_stats(
            start, stop, device_name=source.device_name
        )
        # Window writes are atomic. Only a non-empty prior window needs the
        # independent source count before it can be reused safely.
        if persisted_before:
            source_count = with_influx_retry(
                lambda: count_influx_uplinks(
                    base_url=source.base_url,
                    token=source.token,
                    org=source.org,
                    bucket=source.bucket,
                    start=window_start,
                    stop=window_stop,
                    device_name=source.device_name,
                ),
                f"count {window_start} through {window_stop}",
            )
            reused_existing_rows = reuse_existing_window(
                persisted_before,
                source_count,
                refresh_existing=source.refresh_existing,
            )
    if not reused_existing_rows:
        uplinks = with_influx_retry(
            lambda: read_influx_window(
                base_url=source.base_url,
                token=source.token,
                org=source.org,
                bucket=source.bucket,
                start=window_start,
                stop=window_stop,
                device_name=source.device_name,
            ),
            f"read {window_start} through {window_stop}",
        )
        if source_count is not None and len(uplinks) != source_count:
            raise ValueError(
                f"source count mismatch for {window_start}: "
                f"count query returned {source_count}, read returned {len(uplinks)}"
            )
        source_count = len(uplinks)
        if repository is not None:
            repository.write_uplinks(uplinks)
            persisted_window, payload_count = repository.historical_window_stats(
                start, stop, device_name=source.device_name
            )
            if persisted_window != source_count:
                raise ValueError(
                    f"post-write count mismatch for {window_start}: "
                    f"source {source_count}, persisted {persisted_window}"
                )
        else:
            payload_count = sum(bool(item.object) for item in uplinks)
    if source_count is None:
        raise AssertionError("window source count was not resolved")
    return WindowOutcome(
        uplink_count=source_count,
        payload_count=payload_count,
        report=backfill_reports.build_window_report(
            start=window_start,
            stop=window_stop,
            uplink_count=source_count,
            payload_count=payload_count,
            reused_existing_rows=reused_existing_rows,
            refreshed_existing_rows=bool(source.refresh_existing and persisted_before),
        ),
    )


def reuse_existing_window(
    persisted_count: int,
    source_count: int,
    *,
    refresh_existing: bool,
) -> bool:
    """Reuse a count-matched window unless an explicit metadata refresh was requested."""

    return not refresh_existing and persisted_count == source_count


def with_influx_retry(
    operation: Callable[[], _ResultT],
    description: str,
    *,
    attempts: int = 3,
) -> _ResultT:
    """Run one Influx read with bounded exponential backoff.

    Args:
        operation: Deferred Influx read to attempt.
        description: Operator-facing description used in retry diagnostics.
        attempts: Total attempts before the last failure propagates.

    Returns:
        The operation result from the first successful attempt.

    Raises:
        OSError: If every attempt fails.

    Side Effects:
        Prints one retry diagnostic per failed attempt and sleeps between attempts.
    """

    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except (HTTPError, URLError, OSError) as exc:
            if attempt == attempts:
                raise
            delay = 2 ** (attempt - 1)
            print(
                f"Influx {description} failed ({exc}); retrying in {delay}s",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)
    raise AssertionError("retry loop exhausted")


__all__ = [
    "InfluxWindowSource",
    "WindowOutcome",
    "backfill_window",
    "reuse_existing_window",
    "with_influx_retry",
]
