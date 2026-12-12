"""Decode retained Apogee SU-221 packets and plan canonical missing records.

This module owns the pure raw-response parser, duplicate/conflict policy, invalid-row evidence,
and timestamp-preserving record projection. ThingsBoard reads and writes belong to
:mod:`sensors.thingsboard.apogee_uv.replay_execution`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import math
import re
from typing import Any, cast

from sensors.inventory.apogee_uv_contract import UV_FIELD


RAW_KEY = "data_data_sum"
TARGET_KEY = f"data_{UV_FIELD}"
UV_RESPONSE = re.compile(
    r"^[0-9A-Za-z]([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?:\s|$)"
)


def parse_uv_w_m2(raw_response: str) -> float | None:
    """Decode the first SU-221 measurement after its one-character address.

    Args:
        raw_response: Raw retained SDI-12 response.

    Returns:
        Finite irradiance in watts per square meter, or ``None`` for a malformed response.
    """

    match = UV_RESPONSE.match(raw_response)
    if match is None:
        return None
    value = float(match.group(1))
    return value if math.isfinite(value) else None


def _existing_values(existing_rows: Iterable[Mapping[str, Any]]) -> dict[int, float]:
    """Index finite existing values and reject timestamp conflicts.

    Args:
        existing_rows: Existing canonical UV telemetry rows.

    Returns:
        Finite canonical values keyed by timestamp.

    Raises:
        ValueError: If one timestamp has conflicting finite values.
    """

    existing: dict[int, float] = {}
    for row in existing_rows:
        timestamp = row.get("ts")
        try:
            value = float(cast(Any, row.get("value")))
        except (TypeError, ValueError):
            continue
        if not isinstance(timestamp, int) or not math.isfinite(value):
            continue
        previous = existing.setdefault(timestamp, value)
        if previous != value:
            raise ValueError(f"Conflicting existing UV values at {timestamp}")
    return existing


def _raw_measurement(row: Mapping[str, Any]) -> tuple[int, float] | None:
    """Return one validated raw timestamp and decoded value, if present.

    Args:
        row: Retained raw ThingsBoard telemetry row.

    Returns:
        Timestamp and finite irradiance, or ``None`` for an invalid row.
    """

    timestamp = row.get("ts")
    raw_response = row.get("value")
    if not isinstance(timestamp, int) or not isinstance(raw_response, str):
        return None
    value = parse_uv_w_m2(raw_response)
    return (timestamp, value) if value is not None else None


def invalid_raw_samples(
    raw_rows: Iterable[Mapping[str, Any]],
    *,
    limit: int,
) -> list[dict[str, Any]]:
    """Return bounded timestamp/value evidence for malformed raw rows.

    Args:
        raw_rows: Retained raw ThingsBoard telemetry rows.
        limit: Maximum invalid samples to return.

    Returns:
        Invalid timestamp and value pairs in input order.

    Raises:
        ValueError: If ``limit`` is negative.
    """

    if limit < 0:
        raise ValueError("invalid raw sample limit must not be negative")
    if limit == 0:
        return []
    samples: list[dict[str, Any]] = []
    for row in raw_rows:
        if _raw_measurement(row) is None:
            samples.append({"ts": row.get("ts"), "value": row.get("value")})
            if len(samples) == limit:
                break
    return samples


def plan_missing_records(
    raw_rows: Iterable[Mapping[str, Any]],
    existing_rows: Iterable[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], int, int]:
    """Plan timestamp-preserving records while rejecting value conflicts.

    Args:
        raw_rows: Retained raw ThingsBoard telemetry rows.
        existing_rows: Existing canonical UV telemetry rows.

    Returns:
        Missing telemetry records, invalid raw-row count, and already-present count.

    Raises:
        ValueError: If duplicate raw or existing values conflict at one timestamp.
    """

    existing = _existing_values(existing_rows)
    records: list[dict[str, Any]] = []
    invalid = 0
    present = 0
    seen_raw: dict[int, float] = {}
    for row in sorted(raw_rows, key=lambda item: item.get("ts", -1)):
        measurement = _raw_measurement(row)
        if measurement is None:
            invalid += 1
            continue
        timestamp, value = measurement
        previous_raw = seen_raw.setdefault(timestamp, value)
        if previous_raw != value:
            raise ValueError(f"Conflicting raw UV values at {timestamp}")
        if timestamp not in existing:
            records.append({"ts": timestamp, "values": {TARGET_KEY: value}})
            continue
        if existing[timestamp] != value:
            raise ValueError(
                f"Existing UV value conflicts with raw packet at {timestamp}: "
                f"{existing[timestamp]} != {value}"
            )
        present += 1
    return records, invalid, present


__all__ = [
    "RAW_KEY",
    "TARGET_KEY",
    "invalid_raw_samples",
    "parse_uv_w_m2",
    "plan_missing_records",
]
