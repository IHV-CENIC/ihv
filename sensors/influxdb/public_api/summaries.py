"""Summarize one public measurement per alias in fixed intervals of a bounded window."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from typing import Iterable, TypedDict

from sensors.influxdb.public_api.query import (
    ResponseLimit,
    SourceReading,
    measurement_window,
    public_identity,
    query_parameters,
    sensor_alias,
    source_flux,
    source_reading,
    source_rows,
    timestamp,
)

MIN_INTERVAL_SECONDS = 60
MAX_INTERVAL_SECONDS = 24 * 60 * 60
MAX_BUCKETS = 10_000
# Bound memory and the response across all aliases. A chart view shows at most 20,000.
MAX_TOTAL_BUCKETS = 100_000


class PublicSummaryBucket(TypedDict):
    """Mergeable statistics of one alias in one interval with at least one reading."""

    start: str
    count: int
    mean: float
    min: float
    max: float
    first_time: str
    last_time: str
    last_value: float


class PublicSummarySeries(TypedDict):
    """The non-empty intervals of one public alias, in time order."""

    sensor: str
    buckets: list[PublicSummaryBucket]


class PublicSummaryResponse(TypedDict):
    """One summarized window with each alias in alias order."""

    source: str
    measurement: str
    start: str
    stop: str
    interval_seconds: int
    series: list[PublicSummarySeries]


@dataclass(frozen=True)
class SummarySelection:
    """Validated summary parameters. Intervals align to the window start."""

    measurement: str
    start: str
    stop: str
    interval_seconds: int

    @classmethod
    def parse(cls, query: str, now: datetime | None = None) -> SummarySelection:
        """Reject extra or duplicate fields, long windows, and too many buckets."""
        params = query_parameters(query, {"measurement", "start", "stop", "interval_seconds"})
        measurement, start, stop = measurement_window(params, now)
        window = stop - start
        text = params.get("interval_seconds", "3600")
        if not re.fullmatch(r"[0-9]{1,6}", text):
            raise ValueError("Select a whole number of seconds")
        interval = int(text)
        if not MIN_INTERVAL_SECONDS <= interval <= MAX_INTERVAL_SECONDS:
            raise ValueError("Select an interval of 60 to 86400 seconds")
        if -(window // -timedelta(seconds=interval)) > MAX_BUCKETS:
            raise ValueError("Select a longer interval or a shorter window")
        return cls(measurement, start.isoformat(), stop.isoformat(), interval)

    def flux(self) -> str:
        """Read the filtered source of the readings endpoint without sorting or paging."""
        return source_flux(self.measurement, self.start, self.stop)


def _nanoseconds(time: str) -> int:
    """Order source timestamps at full precision. Python datetimes stop at microseconds."""
    whole = timestamp(time).replace(microsecond=0)
    rest = time.partition(".")[2]
    digits = rest[: len(rest) - len(rest.lstrip("0123456789"))]
    return int(whole.timestamp()) * 1_000_000_000 + int(digits.ljust(9, "0")[:9])


class _Bucket:
    """Accumulate one interval with a running mean, which cannot overflow."""

    __slots__ = ("count", "mean", "min", "max", "first", "last", "last_value")

    def __init__(self, offset_ns: int, reading: SourceReading) -> None:
        value = reading.value
        self.count, self.mean, self.min, self.max = 1, value, value, value
        self.first = self.last = (offset_ns, reading.time)
        self.last_value = value

    def add(self, offset_ns: int, reading: SourceReading) -> None:
        value = reading.value
        self.count += 1
        # Halve both terms so opposite extreme readings cannot overflow the difference.
        self.mean += (value / 2 - self.mean / 2) / self.count * 2
        self.min, self.max = min(self.min, value), max(self.max, value)
        if offset_ns < self.first[0]:
            self.first = (offset_ns, reading.time)
        # At an equal time the larger value is last, so the result does not depend on row
        # order. The readings endpoint sorts numeric fields the same way.
        if (offset_ns, value) > (self.last[0], self.last_value):
            self.last, self.last_value = (offset_ns, reading.time), value


def summarize(
    lines: Iterable[str], selection: SummarySelection, alias_key: bytes
) -> PublicSummaryResponse:
    """Summarize streamed upstream CSV lines without holding the readings."""
    start = timestamp(selection.start)
    start_ns = _nanoseconds(selection.start)
    span_ns = _nanoseconds(selection.stop) - start_ns
    interval_ns = selection.interval_seconds * 1_000_000_000
    buckets: dict[str, dict[int, _Bucket]] = {}
    total = 0
    for row in source_rows(lines):
        reading = source_reading(row, selection.measurement)
        if reading is None:
            continue
        offset = _nanoseconds(reading.time) - start_ns
        if not 0 <= offset < span_ns:
            raise ValueError("Upstream reading outside the selected window")
        device = public_identity(reading.device, selection.measurement)
        series = buckets.setdefault(sensor_alias(device, alias_key), {})
        index = offset // interval_ns
        bucket = series.get(index)
        if bucket is None:
            total += 1
            if total > MAX_TOTAL_BUCKETS:
                raise ResponseLimit("The summary has too many intervals")
            series[index] = _Bucket(offset, reading)
        else:
            bucket.add(offset, reading)
    return {
        "source": "influxdb-standby",
        "measurement": selection.measurement,
        "start": selection.start,
        "stop": selection.stop,
        "interval_seconds": selection.interval_seconds,
        "series": [
            {
                "sensor": sensor,
                "buckets": [
                    {
                        "start": (
                            start + timedelta(seconds=index * selection.interval_seconds)
                        ).isoformat(),
                        "count": bucket.count,
                        "mean": bucket.mean,
                        "min": bucket.min,
                        "max": bucket.max,
                        "first_time": bucket.first[1],
                        "last_time": bucket.last[1],
                        "last_value": bucket.last_value,
                    }
                    for index, bucket in sorted(series.items())
                ],
            }
            for sensor, series in sorted(buckets.items())
        ],
    }
