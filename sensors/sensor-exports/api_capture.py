"""Capture the export's readings in 7-day windows, adapted from ECE 514's api_checkpoint.py.

:mod:`sensors.influxdb.public_pages` reads and checks each page. The export also requires the
full inventory field set on each reading.
"""

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from sensors.influxdb.public_pages import window_readings
from sensors.influxdb.public_readings import PublicReadingsContract

CONTRACT = PublicReadingsContract(
    include_metadata=True, include_quality=True, include_depth=True
)
READING_FIELDS = frozenset(CONTRACT.columns)
LIMIT = 10_000
WINDOW = timedelta(days=7)


def capture_window(
    measurement: str, start: datetime, stop: datetime
) -> Iterator[dict[str, Any]]:
    """Yield checked readings from one fixed window, including after empty pages."""
    for row in window_readings(measurement, start, stop, contract=CONTRACT, limit=LIMIT):
        if row.keys() != READING_FIELDS:
            raise ValueError("API response is missing inventory fields.")
        yield row


def capture_readings(
    measurements: list[str], start: datetime, stop: datetime
) -> Iterator[dict[str, Any]]:
    """Capture successive seven-day UTC windows without retaining the full dataset."""
    left = start
    while left < stop:
        right = left + min(WINDOW, stop - left)
        for measurement in measurements:
            yield from capture_window(measurement, left, right)
        left = right
