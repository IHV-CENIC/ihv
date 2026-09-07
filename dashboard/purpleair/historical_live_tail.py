"""Restore pre-migration PurpleAir live telemetry from ThingsBoard to InfluxDB.

This owner reconstructs canonical field types from ThingsBoard readback and writes the exact
bounded live tail through the active InfluxDB sink. Historical cache replay remains separate.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from dashboard.purpleair import thingsboard_device as _device_profile
from dashboard.purpleair.influxdb_sink import write_telemetry as _write_influxdb
from dashboard.thingsboard import thingsboard_reference_device as _reference_device
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_snapshot_reads import fetch_timeseries_keys
from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows


RuntimeWriter = Callable[..., int]

_STRING_VALUES = {
    "detectedHardware",
    "firmwareVersion",
    "sensorIndex",
    "sensorName",
    "sensorPlacement",
}
_INTEGER_VALUES = {
    "channelFlags",
    "channelState",
    "confidencePct",
    "sampleAverageMinutes",
    "uptimeSeconds",
}


def live_records_from_timeseries(
    rows_by_key: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Rebuild canonical live records from ThingsBoard readback rows.

    Args:
        rows_by_key: ThingsBoard string-valued telemetry rows grouped by field name.

    Returns:
        Canonically typed records sorted by millisecond timestamp.

    Raises:
        ValueError: If a row timestamp or value is invalid, or sensor identity is missing.
    """

    values_by_timestamp: dict[int, dict[str, int | float | str]] = {}
    for key, rows in rows_by_key.items():
        for row in rows:
            timestamp = row.get("ts")
            raw_value = row.get("value")
            if isinstance(timestamp, bool) or not isinstance(timestamp, int):
                raise ValueError("ThingsBoard PurpleAir row has an invalid timestamp")
            if not isinstance(raw_value, str):
                raise ValueError("ThingsBoard PurpleAir row has a non-string value")
            if key in _STRING_VALUES:
                value: int | float | str = raw_value
            elif key in _INTEGER_VALUES:
                value = int(raw_value)
            else:
                value = float(raw_value)
            values_by_timestamp.setdefault(timestamp, {})[key] = value
    records: list[dict[str, Any]] = [
        {"ts": timestamp, "values": values}
        for timestamp, values in values_by_timestamp.items()
    ]
    records.sort(key=lambda record: record["ts"])
    for record in records:
        if "sensorIndex" not in record["values"]:
            raise ValueError("ThingsBoard PurpleAir live record has no sensorIndex")
    return records


def restore_live_tail_to_influxdb(
    *,
    runtime: dict[str, str],
    thingsboard_config: Path,
    start_timestamp_ms: int,
    end_timestamp_ms: int,
    influxdb_url: str | None = None,
    write_influxdb: RuntimeWriter = _write_influxdb,
) -> dict[str, Any]:
    """Restore exact pre-migration live points from ThingsBoard into InfluxDB.

    Args:
        runtime: Required InfluxDB endpoint credentials.
        thingsboard_config: Authenticated ThingsBoard session configuration.
        start_timestamp_ms: Inclusive readback range start in milliseconds.
        end_timestamp_ms: Exclusive readback range end in milliseconds.
        influxdb_url: Optional direct InfluxDB endpoint override.
        write_influxdb: InfluxDB batch writer.

    Returns:
        Restored count and first/last restored timestamps.

    Raises:
        ValueError: If the range, device, readback, or sink count is invalid.
    """

    if end_timestamp_ms <= start_timestamp_ms:
        raise ValueError("PurpleAir live-tail restore requires an increasing range")
    session = load_authenticated_session(thingsboard_config)
    device = _reference_device.find_device(
        session,
        device_name=_device_profile.DEVICE_PROFILE.name,
    )
    if device is None:
        raise ValueError("PurpleAir ThingsBoard device does not exist")
    current_device_id = _reference_device.device_id(device)
    keys = fetch_timeseries_keys(session, device_id=current_device_id)
    rows = fetch_timeseries_rows(
        session,
        device_id=current_device_id,
        keys=keys,
        start_ts=start_timestamp_ms,
        end_ts=end_timestamp_ms,
        limit=1000,
    )
    records = live_records_from_timeseries(rows)
    if not records:
        raise ValueError("ThingsBoard has no PurpleAir live-tail records to restore")
    written = write_influxdb(
        influxdb_url=influxdb_url or runtime["INFLUXDB_URL"],
        org=runtime["INFLUXDB_ORG"],
        bucket=runtime["INFLUXDB_BUCKET"],
        token=runtime["INFLUXDB_TOKEN"],
        records=records,
    )
    if written != len(records):
        raise ValueError("InfluxDB did not accept every PurpleAir live-tail record")
    return {
        "liveTailRestoredToInfluxdb": written,
        "liveTailFirstTimestampMs": records[0]["ts"],
        "liveTailLastTimestampMs": records[-1]["ts"],
    }


__all__ = ["live_records_from_timeseries", "restore_live_tail_to_influxdb"]
