"""Plan PostgreSQL-authoritative scalar additions to ThingsBoard telemetry."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from dashboard.chirpstack.payload_scalars import is_scalar_value, scalar_values_equal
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
    thingsboard_values: Mapping[tuple[int, str], Any],
    keys: Sequence[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Plan missing scalar values at the matched ThingsBoard frame timestamp."""

    records: dict[int, dict[str, Any]] = defaultdict(dict)
    conflicts: list[dict[str, Any]] = []
    for thingsboard_frame, postgres_frame in matches:
        object_payload = postgres_objects.get(postgres_frame.timestamp_ms, {})
        for key in keys:
            object_key = key.removeprefix("data_")
            if object_key not in object_payload:
                continue
            postgres_value = object_payload[object_key]
            if not is_scalar_value(postgres_value):
                continue
            identity = (thingsboard_frame.timestamp_ms, key)
            if identity not in thingsboard_values:
                records[thingsboard_frame.timestamp_ms][key] = postgres_value
                continue
            thingsboard_value = thingsboard_values[identity]
            if not scalar_values_equal(postgres_value, thingsboard_value):
                conflicts.append(
                    {
                        "timestamp_ms": thingsboard_frame.timestamp_ms,
                        "frame_counter": thingsboard_frame.frame_counter,
                        "key": key,
                        "postgres_value": postgres_value,
                        "thingsboard_value": thingsboard_value,
                    }
                )
    return (
        [{"ts": timestamp, "values": records[timestamp]} for timestamp in sorted(records)],
        conflicts,
    )


__all__ = ["missing_thingsboard_values", "postgres_authoritative_keys"]
