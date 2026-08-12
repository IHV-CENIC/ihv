"""Verify exact PurpleAir historical value parity in ThingsBoard and InfluxDB."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dashboard.purpleair import thingsboard_device as _device_profile
from dashboard.purpleair.backfill_historical import (
    DEFAULT_CACHE_PATH,
    DEFAULT_REPORT_PATH,
    DEFAULT_RUNTIME_ENV_PATH,
    DEFAULT_THINGSBOARD_CONFIG,
    write_report,
)
from dashboard.purpleair.environment import load_environment_file
from dashboard.purpleair.historical_live_tail import live_records_from_timeseries
from dashboard.purpleair.historical_replay import telemetry_records
from dashboard.purpleair.historical_source import load_history_cache
from dashboard.purpleair.source import DEFAULT_SENSOR_INDEX
from dashboard.thingsboard import thingsboard_reference_device as _reference_device
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows


def _record_index(records: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Index canonical record values by unique millisecond timestamp."""

    indexed = {record["ts"]: record["values"] for record in records}
    if len(indexed) != len(records):
        raise ValueError("PurpleAir verification records contain duplicate timestamps")
    return indexed


def verify_thingsboard(
    *,
    expected_records: list[dict[str, Any]],
    config_path: Path,
) -> int:
    """Require every cached value to match its ThingsBoard readback exactly.

    Args:
        expected_records: Canonical historical telemetry records.
        config_path: Authenticated ThingsBoard configuration path.

    Returns:
        Number of exactly matching timestamped records.

    Raises:
        ValueError: If the device is absent or any value differs from the expected record.
    """

    expected = _record_index(expected_records)
    session = load_authenticated_session(config_path)
    device = _reference_device.find_device(
        session,
        device_name=_device_profile.DEVICE_PROFILE.name,
    )
    if device is None:
        raise ValueError("PurpleAir ThingsBoard device does not exist")
    keys = sorted({key for values in expected.values() for key in values})
    rows = fetch_timeseries_rows(
        session,
        device_id=_reference_device.device_id(device),
        keys=keys,
        start_ts=min(expected),
        # ThingsBoard treats endTs as an exclusive upper bound.
        end_ts=max(expected) + 1,
        limit=len(expected_records) + 1,
    )
    actual = _record_index(live_records_from_timeseries(rows))
    if actual != expected:
        raise ValueError(
            "ThingsBoard PurpleAir history does not exactly match the cached replay"
        )
    return len(actual)


def _utc_timestamp(timestamp_ms: int) -> str:
    """Render a millisecond timestamp as an Influx-compatible UTC instant."""

    return (
        datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _flux_query(
    *,
    influxdb_url: str,
    org: str,
    token: str,
    query: str,
) -> str:
    """Execute one admin-authorized Flux verification query."""

    endpoint = f"{influxdb_url.rstrip('/')}/api/v2/query?{urlencode({'org': org})}"
    request = Request(
        endpoint,
        data=query.encode("utf-8"),
        headers={
            "Accept": "application/csv",
            "Authorization": f"Token {token}",
            "Content-Type": "application/vnd.flux",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=120) as response:
            return response.read().decode("utf-8")
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise ValueError(f"InfluxDB PurpleAir verification query failed: {detail}") from error


def _csv_records(payload: str) -> list[dict[str, str]]:
    """Parse repeated-header annotated Flux CSV tables into row dictionaries."""

    header: list[str] | None = None
    records: list[dict[str, str]] = []
    for row in csv.reader(io.StringIO(payload)):
        if not row or row[0].startswith("#"):
            continue
        if "result" in row and "table" in row:
            header = row
            continue
        if header is None or len(row) != len(header):
            raise ValueError("InfluxDB PurpleAir verification returned malformed CSV")
        records.append(dict(zip(header, row, strict=True)))
    return records


def _convert_influx_value(raw_value: str, expected_value: object) -> int | float | str:
    """Convert one CSV cell using the canonical expected field type."""

    if isinstance(expected_value, str):
        return raw_value
    if isinstance(expected_value, int):
        return int(raw_value)
    if isinstance(expected_value, float):
        return float(raw_value)
    raise ValueError("PurpleAir expected record contains an unsupported value type")


def verify_influxdb(
    *,
    expected_records: list[dict[str, Any]],
    sensor_index: int,
    influxdb_url: str,
    org: str,
    bucket: str,
    token: str,
) -> int:
    """Require every cached value to match a wide InfluxDB readback exactly."""

    expected = _record_index(expected_records)
    start = min(expected)
    stop = max(expected) + 1
    query = f'''
from(bucket: "{bucket}")
  |> range(start: {_utc_timestamp(start)}, stop: {_utc_timestamp(stop)})
  |> filter(fn: (r) => r._measurement == "purpleair")
  |> filter(fn: (r) => r.sensor_index == "{sensor_index}")
  |> keep(columns: ["_time", "_field", "_value", "sensor_index"])
  |> sort(columns: ["_time", "_field"])
'''.strip()
    payload = _flux_query(
        influxdb_url=influxdb_url,
        org=org,
        token=token,
        query=query,
    )
    actual: dict[int, dict[str, Any]] = {}
    for row in _csv_records(payload):
        timestamp = int(
            datetime.fromisoformat(row["_time"].replace("Z", "+00:00")).timestamp() * 1000
        )
        expected_values = expected.get(timestamp)
        if expected_values is None:
            raise ValueError("InfluxDB returned an unexpected PurpleAir timestamp")
        field = row["_field"]
        expected_value = expected_values.get(field)
        if expected_value is None:
            raise ValueError(f"InfluxDB returned unexpected PurpleAir field {field}")
        values = actual.setdefault(
            timestamp,
            {"sensorIndex": row["sensor_index"]},
        )
        if field in values:
            raise ValueError(f"InfluxDB returned duplicate PurpleAir field {field}")
        values[field] = _convert_influx_value(row["_value"], expected_value)
    if actual != expected:
        raise ValueError("InfluxDB PurpleAir history does not exactly match the cached replay")
    return len(actual)


def main() -> int:
    """Verify both sinks and append durable exact-parity evidence to the report."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensor-index", type=int, default=DEFAULT_SENSOR_INDEX)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--runtime-env", type=Path, default=DEFAULT_RUNTIME_ENV_PATH)
    parser.add_argument("--thingsboard-config", type=Path, default=DEFAULT_THINGSBOARD_CONFIG)
    parser.add_argument("--influxdb-url", required=True)
    parser.add_argument("--influxdb-token-env", default="INFLUXDB_ADMIN_TOKEN")
    args = parser.parse_args()

    cache = load_history_cache(args.cache, sensor_index=args.sensor_index)
    expected_records = telemetry_records(cache)
    runtime = load_environment_file(args.runtime_env)
    token = os.environ.get(args.influxdb_token_env, "")
    if not token:
        raise ValueError(f"{args.influxdb_token_env} is required for InfluxDB verification")
    thingsboard_count = verify_thingsboard(
        expected_records=expected_records,
        config_path=args.thingsboard_config,
    )
    influxdb_count = verify_influxdb(
        expected_records=expected_records,
        sensor_index=args.sensor_index,
        influxdb_url=args.influxdb_url,
        org=runtime["INFLUXDB_ORG"],
        bucket=runtime["INFLUXDB_BUCKET"],
        token=token,
    )
    report = json.loads(args.report.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError("PurpleAir historical backfill report is not an object")
    verification = {
        "thingsboardExactVerifiedRows": thingsboard_count,
        "influxdbExactVerifiedRows": influxdb_count,
        "exactValueParity": True,
    }
    report.update(verification)
    write_report(args.report, report)
    print(json.dumps({**verification, "report": str(args.report)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
