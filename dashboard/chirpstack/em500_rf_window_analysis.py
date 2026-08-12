"""Analyze bounded EM500 RF telemetry windows from ThingsBoard.

This module owns frame-counter loss accounting, radio summaries, and safety-limited telemetry
collection. Pilot-specific boundaries and report conclusions belong to their audit owners.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from statistics import median
from typing import Any

from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows


MINIMUM_EVALUATION_HOURS = 24
RF_KEYS = ("f_cnt", "dr", "rssi", "snr")


def _iso_from_ms(value: int) -> str:
    """Return one millisecond Unix timestamp in UTC ISO-8601 form."""

    return (
        datetime.fromtimestamp(value / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
    )


def _numeric_values(rows: list[dict[str, Any]], *, integer: bool) -> list[float | int]:
    """Return numeric telemetry values while rejecting malformed rows."""

    values: list[float | int] = []
    for row in rows:
        raw = row.get("value")
        try:
            values.append(int(raw) if integer else float(raw))
        except (TypeError, ValueError) as error:
            raise ValueError(f"Malformed telemetry value: {raw!r}") from error
    return values


def analyze_frame_counters(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate counter-proven missing uplinks within one retained window.

    Args:
        rows: ThingsBoard frame-counter rows with millisecond timestamps.

    Returns:
        Received and missing counts, loss rate, range metadata, and counter gaps.

    Raises:
        ValueError: If values are malformed or counters reset or repeat.
    """

    ordered = sorted(rows, key=lambda item: item.get("ts", -1))
    counters = _numeric_values(ordered, integer=True)
    gaps: list[dict[str, Any]] = []
    for previous_row, previous, current_row, current in zip(
        ordered, counters, ordered[1:], counters[1:], strict=False
    ):
        delta = int(current) - int(previous)
        if delta < 1:
            raise ValueError("Frame counter did not increase monotonically")
        if delta > 1:
            gaps.append(
                {
                    "after": _iso_from_ms(int(previous_row["ts"])),
                    "before": _iso_from_ms(int(current_row["ts"])),
                    "previous_f_cnt": int(previous),
                    "current_f_cnt": int(current),
                    "missing_uplinks": delta - 1,
                }
            )
    missing = sum(item["missing_uplinks"] for item in gaps)
    counter_span = len(ordered) + missing
    return {
        "received_uplinks": len(ordered),
        "counter_span_uplinks": counter_span,
        "missing_uplinks": missing,
        "loss_rate": missing / counter_span if counter_span else None,
        "first_at": _iso_from_ms(int(ordered[0]["ts"])) if ordered else None,
        "last_at": _iso_from_ms(int(ordered[-1]["ts"])) if ordered else None,
        "first_f_cnt": int(counters[0]) if counters else None,
        "last_f_cnt": int(counters[-1]) if counters else None,
        "gaps": gaps,
    }


def _radio_summary(rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Summarize data rates and link measurements for one window."""

    dr_values = [int(value) for value in _numeric_values(rows.get("dr", []), integer=True)]
    rssi_values = _numeric_values(rows.get("rssi", []), integer=False)
    snr_values = _numeric_values(rows.get("snr", []), integer=False)
    return {
        "data_rate_counts": dict(sorted(Counter(dr_values).items())),
        "median_rssi_dbm": median(rssi_values) if rssi_values else None,
        "median_snr_db": median(snr_values) if snr_values else None,
    }


def collect_rf_window(
    *,
    session: Any,
    current_device_id: str,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Read and analyze one bounded ThingsBoard RF window.

    Args:
        session: Authenticated ThingsBoard session.
        current_device_id: ThingsBoard device identifier.
        start: Inclusive UTC window start.
        end: Exclusive UTC window end.

    Returns:
        Window bounds, counter-loss analysis, and radio summary.

    Raises:
        ValueError: If the query reaches its safety limit or telemetry is malformed.
    """

    rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=RF_KEYS,
        start_ts=int(start.timestamp() * 1000),
        end_ts=int(end.timestamp() * 1000),
        limit=10_000,
    )
    if any(len(values) == 10_000 for values in rows.values()):
        raise ValueError("EM500 RF telemetry query reached its safety limit")
    return {
        "start": start.isoformat().replace("+00:00", "Z"),
        "end": end.isoformat().replace("+00:00", "Z"),
        **analyze_frame_counters(rows.get("f_cnt", [])),
        **_radio_summary(rows),
    }


__all__ = ["MINIMUM_EVALUATION_HOURS", "analyze_frame_counters", "collect_rf_window"]
