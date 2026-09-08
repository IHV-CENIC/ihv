"""Plan PostgreSQL-authoritative scalar additions to ThingsBoard telemetry."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from dashboard.chirpstack.payload_scalars import is_scalar_value
from dashboard.chirpstack.sensor_store_frame_identity import FrameIdentity


_RAW_ALIAS_KEYS = frozenset({"data_data_sum", "data_datas_sum", "data_sum"})


def postgres_authoritative_keys(device_report: Mapping[str, Any]) -> list[str]:
    """Return scalar payload keys whose PostgreSQL value count is authoritative."""

    mismatches = device_report.get("decoded_payload_mismatches", [])
    if not isinstance(mismatches, list):
        raise ValueError("device payload mismatches must be a list")
    keys: list[str] = []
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
            keys.append(key)
    return sorted(set(keys))


def missing_thingsboard_values(
    matches: Sequence[tuple[FrameIdentity, FrameIdentity]],
    *,
    postgres_objects: Mapping[int, Mapping[str, Any]],
    keys: Sequence[str],
) -> list[dict[str, Any]]:
    """Project scalars onto matched ThingsBoard frames already selected as missing the keys.

    The caller excludes existing key values during frame selection. Preserve matched sink
    timestamps, skip absent or structured source values, and order records by timestamp.
    """

    records: dict[int, dict[str, Any]] = defaultdict(dict)
    for thingsboard_frame, postgres_frame in matches:
        object_payload = postgres_objects.get(postgres_frame.timestamp_ms, {})
        for key in keys:
            object_key = key.removeprefix("data_")
            if object_key not in object_payload:
                continue
            postgres_value = object_payload[object_key]
            if not is_scalar_value(postgres_value):
                continue
            records[thingsboard_frame.timestamp_ms][key] = postgres_value
    return [{"ts": timestamp, "values": records[timestamp]} for timestamp in sorted(records)]


__all__ = ["missing_thingsboard_values", "postgres_authoritative_keys"]
