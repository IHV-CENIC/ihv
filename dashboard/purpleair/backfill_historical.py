"""Download once and replay tiered PurpleAir history to both telemetry sinks."""

from __future__ import annotations

import argparse
from collections.abc import Callable
import json
from pathlib import Path
import time
from typing import Any
from urllib.error import HTTPError, URLError

from dashboard.purpleair.environment import load_environment_file, load_environment_value
from dashboard.purpleair.historical_source import (
    FIRST_LIVE_TIMESTAMP,
    SENSOR_CREATED_TIMESTAMP,
    cache_summary,
    download_history,
    load_history_cache,
    plan_history_windows,
    write_history_cache,
)
from dashboard.purpleair.influxdb_sink import write_telemetry as _write_influxdb
from dashboard.purpleair.source import DEFAULT_SENSOR_INDEX
from dashboard.purpleair.telemetry import historical_telemetry_record
from dashboard.purpleair import thingsboard_device
from dashboard.thingsboard.thingsboard_api import load_authenticated_session
from dashboard.thingsboard.thingsboard_device_telemetry import (
    upload_telemetry as _write_thingsboard,
)
from dashboard.thingsboard.thingsboard_device_queries import fetch_timeseries_keys
from dashboard.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from dashboard.thingsboard.thingsboard_telemetry_reads import fetch_timeseries_rows


DEFAULT_CACHE_PATH = Path("tmp/purpleair-history-cache.json")
DEFAULT_REPORT_PATH = Path("dashboard/purpleair/reconciliation/historical_backfill.json")
DEFAULT_RUNTIME_ENV_PATH = Path("tmp/purpleair.env")
DEFAULT_API_ENV_PATH = Path(".env")
DEFAULT_THINGSBOARD_CONFIG = Path("dashboard/thingsboard-credentials.secret.yaml")
THINGSBOARD_BATCH_SIZE = 500
INFLUXDB_BATCH_SIZE = 1000
MAX_WRITE_ATTEMPTS = 4
WRITE_RETRY_DELAY_SECONDS = 2.0

RuntimeWriter = Callable[..., int]
Sleeper = Callable[[float], None]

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


def telemetry_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Adapt every cached non-null historical value without filtering channels."""

    records: list[dict[str, Any]] = []
    seen_timestamps: set[int] = set()
    sensor_index = payload["sensorIndex"]
    for request in payload["requests"]:
        average_minutes = request.get("average_minutes")
        rows = request.get("rows")
        if isinstance(average_minutes, bool) or not isinstance(average_minutes, int):
            raise ValueError("PurpleAir history cache has an invalid average")
        if not isinstance(rows, list):
            raise ValueError("PurpleAir history cache request has no rows")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("PurpleAir history cache contains a malformed row")
            record = historical_telemetry_record(
                row,
                sensor_index=sensor_index,
                average_minutes=average_minutes,
            )
            timestamp = record["ts"]
            if timestamp in seen_timestamps:
                raise ValueError("PurpleAir history cache contains a duplicate timestamp")
            seen_timestamps.add(timestamp)
            records.append(record)
    records.sort(key=lambda record: record["ts"])
    return records


def _retry_write(
    operation: Callable[[], int],
    *,
    expected_count: int,
    sleep: Sleeper,
) -> tuple[int, int]:
    """Run one idempotent sink batch with bounded retry accounting."""

    retries = 0
    for attempt in range(MAX_WRITE_ATTEMPTS):
        try:
            written = operation()
            if written != expected_count:
                raise ValueError(
                    f"PurpleAir sink accepted {written} records, expected {expected_count}"
                )
            return written, retries
        except (HTTPError, URLError, OSError, ValueError):
            if attempt + 1 == MAX_WRITE_ATTEMPTS:
                raise
            retries += 1
            sleep(WRITE_RETRY_DELAY_SECONDS * (attempt + 1))
    raise AssertionError("unreachable PurpleAir write retry state")


def live_records_from_timeseries(
    rows_by_key: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Rebuild canonical live records from ThingsBoard readback rows."""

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
    records = [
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
    """Restore exact pre-migration live points from ThingsBoard into InfluxDB."""

    if end_timestamp_ms <= start_timestamp_ms:
        raise ValueError("PurpleAir live-tail restore requires an increasing range")
    session = load_authenticated_session(thingsboard_config)
    device = thingsboard_device.find_device(session)
    if device is None:
        raise ValueError("PurpleAir ThingsBoard device does not exist")
    current_device_id = thingsboard_device.device_id(device)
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


def apply_backfill(
    *,
    cache: dict[str, Any],
    runtime: dict[str, str],
    influxdb_url: str | None = None,
    write_thingsboard: RuntimeWriter = _write_thingsboard,
    write_influxdb: RuntimeWriter = _write_influxdb,
    sleep: Sleeper = time.sleep,
) -> dict[str, Any]:
    """Write every cached record idempotently to ThingsBoard and InfluxDB."""

    required = {
        "THINGSBOARD_URL",
        "THINGSBOARD_DEVICE_TOKEN",
        "INFLUXDB_URL",
        "INFLUXDB_ORG",
        "INFLUXDB_BUCKET",
        "INFLUXDB_TOKEN",
    }
    missing = sorted(name for name in required if not runtime.get(name))
    if missing:
        raise ValueError(f"PurpleAir runtime environment is missing: {', '.join(missing)}")
    records = telemetry_records(cache)
    if not records:
        raise ValueError("PurpleAir history cache contains no telemetry records")

    thingsboard_written = 0
    thingsboard_retries = 0
    for batch in iter_telemetry_batches(records, THINGSBOARD_BATCH_SIZE):
        written, retries = _retry_write(
            lambda batch=batch: write_thingsboard(
                thingsboard_url=runtime["THINGSBOARD_URL"],
                access_token=runtime["THINGSBOARD_DEVICE_TOKEN"],
                records=batch,
                batch_size=len(batch),
            ),
            expected_count=len(batch),
            sleep=sleep,
        )
        thingsboard_written += written
        thingsboard_retries += retries

    influxdb_written = 0
    influxdb_retries = 0
    active_influxdb_url = influxdb_url or runtime["INFLUXDB_URL"]
    for batch in iter_telemetry_batches(records, INFLUXDB_BATCH_SIZE):
        written, retries = _retry_write(
            lambda batch=batch: write_influxdb(
                influxdb_url=active_influxdb_url,
                org=runtime["INFLUXDB_ORG"],
                bucket=runtime["INFLUXDB_BUCKET"],
                token=runtime["INFLUXDB_TOKEN"],
                records=batch,
            ),
            expected_count=len(batch),
            sleep=sleep,
        )
        influxdb_written += written
        influxdb_retries += retries

    return {
        **cache_summary(cache),
        "firstRecordTimestampMs": records[0]["ts"],
        "lastRecordTimestampMs": records[-1]["ts"],
        "thingsboardWritten": thingsboard_written,
        "thingsboardRetries": thingsboard_retries,
        "influxdbWritten": influxdb_written,
        "influxdbRetries": influxdb_retries,
        "channelPolicy": "preserve-all-a-b-values",
    }


def write_report(path: Path, payload: dict[str, Any]) -> None:
    """Atomically persist one credential-free completed replay report."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(f"{json.dumps(payload, indent=2)}\n", encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    """Preview, download, or apply the canonical PurpleAir historical replay."""

    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--download", action="store_true")
    action.add_argument("--apply", action="store_true")
    action.add_argument("--restore-live-tail", action="store_true")
    parser.add_argument("--sensor-index", type=int, default=DEFAULT_SENSOR_INDEX)
    parser.add_argument("--start-timestamp", type=int, default=SENSOR_CREATED_TIMESTAMP)
    parser.add_argument("--end-timestamp", type=int, default=FIRST_LIVE_TIMESTAMP)
    parser.add_argument("--api-env", type=Path, default=DEFAULT_API_ENV_PATH)
    parser.add_argument("--runtime-env", type=Path, default=DEFAULT_RUNTIME_ENV_PATH)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--influxdb-url")
    parser.add_argument("--thingsboard-config", type=Path, default=DEFAULT_THINGSBOARD_CONFIG)
    parser.add_argument(
        "--live-start-timestamp-ms", type=int, default=FIRST_LIVE_TIMESTAMP * 1000
    )
    parser.add_argument("--live-end-timestamp-ms", type=int)
    args = parser.parse_args()

    windows = plan_history_windows(
        start_timestamp=args.start_timestamp,
        end_timestamp=args.end_timestamp,
    )
    if args.download:
        payload = download_history(
            api_key=load_environment_value(args.api_env, "PURPLEAIR_API_KEY"),
            sensor_index=args.sensor_index,
            windows=windows,
        )
        write_history_cache(args.cache, payload)
        print(json.dumps({**cache_summary(payload), "cache": str(args.cache)}, indent=2))
        return 0
    if args.apply:
        payload = load_history_cache(args.cache, sensor_index=args.sensor_index)
        report = apply_backfill(
            cache=payload,
            runtime=load_environment_file(args.runtime_env),
            influxdb_url=args.influxdb_url,
        )
        write_report(args.report, report)
        print(json.dumps({**report, "report": str(args.report)}, indent=2))
        return 0
    if args.restore_live_tail:
        runtime = load_environment_file(args.runtime_env)
        live_report = restore_live_tail_to_influxdb(
            runtime=runtime,
            thingsboard_config=args.thingsboard_config,
            start_timestamp_ms=args.live_start_timestamp_ms,
            end_timestamp_ms=args.live_end_timestamp_ms or int(time.time() * 1000),
            influxdb_url=args.influxdb_url,
        )
        report = json.loads(args.report.read_text(encoding="utf-8"))
        if not isinstance(report, dict):
            raise ValueError("PurpleAir historical backfill report is not an object")
        report.update(live_report)
        write_report(args.report, report)
        print(json.dumps({**live_report, "report": str(args.report)}, indent=2))
        return 0

    print(
        json.dumps(
            {
                "apply": False,
                "download": False,
                "sensorIndex": args.sensor_index,
                "cache": str(args.cache),
                "report": str(args.report),
                "windows": [window.__dict__ for window in windows],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
