"""Plan immutable bounded requests for PurpleAir historical telemetry."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode

from dashboard.purpleair.source import PURPLEAIR_API_URL as _PURPLEAIR_API_URL


SENSOR_CREATED_TIMESTAMP = 1751326578
FIRST_LIVE_TIMESTAMP = 1785782303

HISTORICAL_FIELDS = (
    "rssi",
    "uptime",
    "humidity",
    "temperature",
    "pressure",
    "pm1.0_cf_1_a",
    "pm1.0_cf_1_b",
    "pm2.5_cf_1_a",
    "pm2.5_cf_1_b",
    "pm10.0_cf_1_a",
    "pm10.0_cf_1_b",
    "pm1.0_atm_a",
    "pm1.0_atm_b",
    "pm2.5_atm_a",
    "pm2.5_atm_b",
    "pm10.0_atm_a",
    "pm10.0_atm_b",
)


@dataclass(frozen=True)
class HistoryWindow:
    """One non-overlapping historical API request window.

    Attributes:
        average_minutes: PurpleAir aggregation resolution in minutes.
        start_timestamp: Inclusive source timestamp in Unix seconds.
        end_timestamp: Exclusive source timestamp in Unix seconds.
    """

    average_minutes: int
    start_timestamp: int
    end_timestamp: int


def _split_windows(
    *,
    average_minutes: int,
    start_timestamp: int,
    end_timestamp: int,
    chunk_seconds: int,
) -> list[HistoryWindow]:
    """Split one resolution tier into bounded adjacent requests.

    Args:
        average_minutes: Aggregation resolution attached to every window.
        start_timestamp: Inclusive tier start in Unix seconds.
        end_timestamp: Exclusive tier end in Unix seconds.
        chunk_seconds: Maximum duration of one request.

    Returns:
        Adjacent request windows covering the tier exactly.
    """

    windows: list[HistoryWindow] = []
    cursor = start_timestamp
    while cursor < end_timestamp:
        next_cursor = min(cursor + chunk_seconds, end_timestamp)
        windows.append(HistoryWindow(average_minutes, cursor, next_cursor))
        cursor = next_cursor
    return windows


def plan_history_windows(
    *,
    start_timestamp: int = SENSOR_CREATED_TIMESTAMP,
    end_timestamp: int = FIRST_LIVE_TIMESTAMP,
) -> list[HistoryWindow]:
    """Plan daily, hourly, then ten-minute history without gaps or overlap.

    Args:
        start_timestamp: Inclusive beginning of retained sensor history in Unix seconds.
        end_timestamp: Exclusive beginning of the separately retained live series.

    Returns:
        Coarse-to-fine API windows covering the requested interval exactly.

    Raises:
        ValueError: If the interval is negative, empty, or decreasing.
    """

    if start_timestamp < 0 or end_timestamp <= start_timestamp:
        raise ValueError("PurpleAir history requires an increasing non-negative range")
    day_seconds = 24 * 60 * 60
    ten_minute_start = max(start_timestamp, end_timestamp - 60 * day_seconds)
    hourly_start = max(start_timestamp, ten_minute_start - 180 * day_seconds)
    tiers = (
        (1440, start_timestamp, hourly_start, 365 * day_seconds),
        (60, hourly_start, ten_minute_start, 90 * day_seconds),
        (10, ten_minute_start, end_timestamp, 30 * day_seconds),
    )
    windows: list[HistoryWindow] = []
    for average, start, end, chunk in tiers:
        windows.extend(
            _split_windows(
                average_minutes=average,
                start_timestamp=start,
                end_timestamp=end,
                chunk_seconds=chunk,
            )
        )
    return windows


def history_url(sensor_index: int, window: HistoryWindow) -> str:
    """Build one field-bounded historical API URL.

    Args:
        sensor_index: Non-negative PurpleAir sensor index.
        window: Aggregation resolution and source interval to request.

    Returns:
        Historical API URL containing the canonical field contract.

    Raises:
        ValueError: If ``sensor_index`` is negative.
    """

    if sensor_index < 0:
        raise ValueError("PurpleAir history requires a non-negative sensor index")
    query = urlencode(
        {
            "start_timestamp": window.start_timestamp,
            "end_timestamp": window.end_timestamp,
            "average": window.average_minutes,
            "fields": ",".join(HISTORICAL_FIELDS),
        }
    )
    return f"{_PURPLEAIR_API_URL}/sensors/{sensor_index}/history?{query}"


__all__ = [
    "FIRST_LIVE_TIMESTAMP",
    "HISTORICAL_FIELDS",
    "HistoryWindow",
    "SENSOR_CREATED_TIMESTAMP",
    "history_url",
    "plan_history_windows",
]
