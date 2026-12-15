"""Plan PostgreSQL-authoritative scalar additions to ThingsBoard telemetry."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sensors.reconciliation.payload_scalars import ScalarValue, is_scalar_value
from sensors.reconciliation.sensor_store.frame_identity import FrameIdentity


_RAW_ALIAS_KEYS = frozenset({"data_data_sum", "data_datas_sum", "data_sum"})


def postgres_authoritative_keys(device_report: Mapping[str, Any]) -> list[str]:
    """Return sorted unique keys whose PostgreSQL value count is authoritative.

    Validate every mismatch in report order, including entries for keys already selected.
    """

    mismatches = device_report.get("decoded_payload_mismatches", [])
    if not isinstance(mismatches, list):
        raise ValueError("device payload mismatches must be a list")
    keys: set[str] = set()
    for mismatch in mismatches:
        if not isinstance(mismatch, Mapping):
            raise ValueError("payload mismatch must be an object")
        key = str(mismatch.get("key", ""))
        if key in _RAW_ALIAS_KEYS:
            continue
        postgres = mismatch.get("influx_postgres")
        thingsboard = mismatch.get("thingsboard")
        if not isinstance(postgres, Mapping):
            continue
        postgres_count = int(postgres.get("value_count", 0))
        thingsboard_count = (
            int(thingsboard.get("value_count", 0)) if isinstance(thingsboard, Mapping) else 0
        )
        if postgres_count > thingsboard_count:
            keys.add(key)
    return sorted(keys)


def missing_thingsboard_values(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    postgres_values: Mapping[int, object],
    key: str,
) -> list[dict[str, Any]]:
    """Project one scalar key onto matched ThingsBoard frames already missing that key.

    The caller excludes existing key values during frame selection. Preserve matched sink
    timestamps, skip absent or structured source values, and order records by timestamp.
    Repeated source timestamps retain the caller's last selected value.
    """

    values: dict[int, ScalarValue] = {}
    for thingsboard_frame, postgres_frame in matches:
        value = postgres_values.get(postgres_frame.timestamp_ms)
        if is_scalar_value(value):
            values[thingsboard_frame.timestamp_ms] = value
    return [
        {"ts": timestamp, "values": {key: values[timestamp]}} for timestamp in sorted(values)
    ]


__all__ = ["missing_thingsboard_values", "postgres_authoritative_keys"]
