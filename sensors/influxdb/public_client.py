"""Load anonymous sensor readings into a DataFrame, without any client credential.

:mod:`sensors.influxdb.public_pages` reads and checks each page. This module checks the
selection, keeps the selected sensors, and builds the time-ordered frame.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from sensors.influxdb.public_pages import DEFAULT_URL, measurement_catalog, window_readings
from sensors.influxdb.public_readings import PublicReadingsContract, SENSOR_ALIAS


def public_measurements(*, base_url: str = DEFAULT_URL) -> list[str]:
    """List the public measurement names in sorted order, for the export notebook."""
    return measurement_catalog(base_url)


def load_public_readings(
    measurements: tuple[str, ...],
    *,
    start: str,
    stop: str,
    sensors: tuple[str, ...] = (),
    base_url: str = DEFAULT_URL,
    include_metadata: bool = False,
    include_quality: bool = False,
    include_depth: bool = False,
) -> pd.DataFrame:
    """Fetch all pages in one bounded window, retaining only the public response contract.

    Args:
        measurements: Public measurement aliases from the measurement catalog.
        start: Inclusive timezone-aware timestamp.
        stop: Exclusive timezone-aware timestamp, at most 31 days after start.
        sensors: Optional public sensor aliases to select after each page is read.
        include_metadata: Include approved device identity and inventory location fields.
        include_quality: Require and retain the approved packet-quality fields.
        include_depth: Require and retain each probe reading's installed depth in cm.
        base_url: Anonymous API root. No private credential is used, even if configured.

    Returns:
        Time-ordered readings, with inventory metadata when requested.

    Raises:
        ValueError: The selection or returned public contract is invalid.
    """
    left = datetime.fromisoformat(start)
    right = datetime.fromisoformat(stop)
    if left.tzinfo is None or right.tzinfo is None:
        raise ValueError("Public readings require timezone-aware timestamps.")
    if not timedelta(0) < right - left <= timedelta(days=31):
        raise ValueError("Select a positive public window of at most 31 days.")
    if not measurements or len(set(measurements)) != len(measurements):
        raise ValueError("Select distinct public measurements.")
    if any(not SENSOR_ALIAS.fullmatch(alias) for alias in sensors):
        raise ValueError("Select public sensor aliases, not device identifiers.")
    contract = PublicReadingsContract(
        include_metadata=include_metadata,
        include_quality=include_quality,
        include_depth=include_depth,
    )
    limit = 10000 if include_metadata or include_quality else 50000
    rows = [
        row
        for measurement in measurements
        for row in window_readings(
            measurement, left, right, contract=contract, limit=limit, base_url=base_url
        )
        if not sensors or row["sensor"] in sensors
    ]
    frame = pd.DataFrame.from_records(rows, columns=list(contract.columns))
    frame["time"] = pd.to_datetime(frame["time"], utc=True, format="ISO8601")
    return frame.sort_values(["time", "sensor", "measurement"], ignore_index=True)
