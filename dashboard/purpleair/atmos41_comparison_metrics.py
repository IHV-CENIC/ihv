"""Measure aligned PurpleAir/ATMOS 41 comparison series."""

from __future__ import annotations

from datetime import datetime
import math
import statistics
from typing import Any
from zoneinfo import ZoneInfo


LOCAL_TIMEZONE = "America/Los_Angeles"


def metric_summary(
    candidate: dict[int, float],
    reference: dict[int, float],
) -> dict[str, Any]:
    """Summarize candidate-minus-reference error on exactly aligned timestamps.

    Args:
        candidate: Candidate readings keyed by millisecond timestamp.
        reference: Reference readings keyed by millisecond timestamp.

    Returns:
        Stable sample, error, correlation, and timestamp summary fields.

    Raises:
        ValueError: If the series have no exactly aligned timestamps.
    """
    timestamps = sorted(set(candidate) & set(reference))
    if not timestamps:
        raise ValueError("PurpleAir and ATMOS 41 have no aligned comparison samples")
    candidate_values = [candidate[timestamp] for timestamp in timestamps]
    reference_values = [reference[timestamp] for timestamp in timestamps]
    differences = [left - right for left, right in zip(candidate_values, reference_values)]
    correlation = (
        statistics.correlation(candidate_values, reference_values)
        if len(timestamps) > 1
        and len(set(candidate_values)) > 1
        and len(set(reference_values)) > 1
        else None
    )
    return {
        "sampleCount": len(timestamps),
        "meanBias": round(statistics.fmean(differences), 3),
        "meanAbsoluteError": round(statistics.fmean(abs(value) for value in differences), 3),
        "rootMeanSquareError": round(
            math.sqrt(statistics.fmean(value * value for value in differences)),
            3,
        ),
        "maximumAbsoluteError": round(max(abs(value) for value in differences), 3),
        "correlation": round(correlation, 4) if correlation is not None else None,
        "firstTimestamp": timestamps[0],
        "lastTimestamp": timestamps[-1],
    }


def select_local_hours(
    values: dict[int, float],
    *,
    hours: range,
) -> dict[int, float]:
    """Select readings whose Pacific local clock hour is in ``hours``.

    Args:
        values: Readings keyed by millisecond timestamp.
        hours: Accepted local clock hours.

    Returns:
        Source readings whose converted local hour is accepted.
    """
    local = ZoneInfo(LOCAL_TIMEZONE)
    return {
        timestamp: value
        for timestamp, value in values.items()
        if datetime.fromtimestamp(timestamp / 1000, local).hour in hours
    }


def hourly_bias(
    candidate: dict[int, float],
    reference: dict[int, float],
) -> dict[str, float]:
    """Return mean candidate-minus-reference bias grouped by local clock hour.

    Args:
        candidate: Candidate readings keyed by millisecond timestamp.
        reference: Reference readings keyed by millisecond timestamp.

    Returns:
        Stable string-hour keys and mean biases for hours with aligned readings.
    """
    local = ZoneInfo(LOCAL_TIMEZONE)
    by_hour: dict[int, list[float]] = {hour: [] for hour in range(24)}
    for timestamp in sorted(set(candidate) & set(reference)):
        hour = datetime.fromtimestamp(timestamp / 1000, local).hour
        by_hour[hour].append(candidate[timestamp] - reference[timestamp])
    return {
        str(hour): round(statistics.fmean(values), 3)
        for hour, values in by_hour.items()
        if values
    }


__all__ = ["LOCAL_TIMEZONE", "hourly_bias", "metric_summary", "select_local_hours"]
