"""Backfill missing ATMOS 41 Gen2 telemetry from retained Dragino raw packets.

The normalizer began producing the full R0! field set after the station had
already accumulated ``data_data_sum`` history. This command replays only the
derived fields that are absent at each source timestamp. It is idempotent and
preserves existing current and historical telemetry.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    load_authenticated_session,
    session_request,
)
from scripts.json_helpers import write_json


DEVICE_ID = "a4302a80-afca-11f0-b774-495d95d2e440"
RAW_KEY = "data_data_sum"
BACKFILL_KEYS = (
    "atmos41Precipitation",
    "Strikes",
    "StrikeDistance",
    "gustWindSpeed",
    "vaporPressure",
    "atmosphericPressure",
    "relativeHumidityFraction",
    "relativeHumidity",
    "humiditySensorTemperature",
    "xOrientation",
    "yOrientation",
    "northWindSpeed",
    "eastWindSpeed",
)
SIGNED_NUMBER = re.compile(r"[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def parse_atmos41_r0(raw_response: str) -> dict[str, float] | None:
    """Decode the backfill-only Gen2 fields from one signed R0! response."""

    tokens = SIGNED_NUMBER.findall(raw_response)
    if len(tokens) < 17:
        return None
    values = [float(token) for token in tokens]
    if not all(math.isfinite(value) for value in values):
        return None

    relative_humidity_fraction = values[10]
    return {
        "atmos41Precipitation": values[1],
        "Strikes": values[2],
        "StrikeDistance": values[3],
        "gustWindSpeed": values[6],
        "vaporPressure": values[8],
        "atmosphericPressure": values[9],
        "relativeHumidityFraction": relative_humidity_fraction,
        "relativeHumidity": math.floor(relative_humidity_fraction * 10000 + 0.5) / 100,
        "humiditySensorTemperature": values[11],
        "xOrientation": values[12],
        "yOrientation": values[13],
        "northWindSpeed": values[15],
        "eastWindSpeed": values[16],
    }


def chunk_ranges(start_ts: int, end_ts: int, chunk_ms: int) -> Iterator[tuple[int, int]]:
    """Yield inclusive, non-overlapping time ranges covering one requested interval."""

    if start_ts > end_ts:
        return
    cursor = start_ts
    while cursor <= end_ts:
        chunk_end = min(cursor + chunk_ms - 1, end_ts)
        yield cursor, chunk_end
        cursor = chunk_end + 1


def timeseries_path(*, keys: Iterable[str], start_ts: int, end_ts: int, limit: int) -> str:
    """Build a bounded raw-timeseries range request."""

    query = urlencode(
        {
            "keys": ",".join(keys),
            "startTs": start_ts,
            "endTs": end_ts,
            "limit": limit,
            "agg": "NONE",
            "orderBy": "ASC",
        }
    )
    return f"/api/plugins/telemetry/DEVICE/{DEVICE_ID}/values/timeseries?{query}"


def fetch_timeseries(
    session: ThingsBoardSession,
    *,
    keys: Iterable[str],
    start_ts: int,
    end_ts: int,
    limit: int,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch one bounded range and reject malformed tenant responses."""

    payload = session_request(
        session,
        path=timeseries_path(
            keys=keys,
            start_ts=start_ts,
            end_ts=end_ts,
            limit=limit,
        ),
        method="GET",
    )
    if not isinstance(payload, dict):
        raise ValueError("ThingsBoard timeseries response is not an object")
    result: dict[str, list[dict[str, Any]]] = {}
    for key, rows in payload.items():
        if not isinstance(key, str) or not isinstance(rows, list):
            continue
        result[key] = [row for row in rows if isinstance(row, dict)]
    return result


def existing_timestamps(payload: Mapping[str, list[dict[str, Any]]]) -> dict[str, set[int]]:
    """Index already-persisted target values by telemetry key and exact timestamp."""

    timestamps = {key: set() for key in BACKFILL_KEYS}
    for key in BACKFILL_KEYS:
        for row in payload.get(key, []):
            timestamp = row.get("ts")
            if isinstance(timestamp, int):
                timestamps[key].add(timestamp)
    return timestamps


def missing_backfill_records(
    raw_rows: Iterable[Mapping[str, Any]],
    *,
    known_timestamps: Mapping[str, set[int]],
) -> tuple[list[dict[str, Any]], int]:
    """Return timestamped writes for missing fields and the invalid raw-row count."""

    records_by_timestamp: dict[int, dict[str, float]] = {}
    invalid_rows = 0
    for row in raw_rows:
        timestamp = row.get("ts")
        raw_response = row.get("value")
        if not isinstance(timestamp, int) or not isinstance(raw_response, str):
            invalid_rows += 1
            continue
        measurements = parse_atmos41_r0(raw_response)
        if measurements is None:
            invalid_rows += 1
            continue
        missing_values = {
            key: value
            for key, value in measurements.items()
            if timestamp not in known_timestamps.get(key, set())
        }
        if missing_values:
            records_by_timestamp.setdefault(timestamp, {}).update(missing_values)
    records = [
        {"ts": timestamp, "values": values}
        for timestamp, values in sorted(records_by_timestamp.items())
    ]
    return records, invalid_rows


def batches(records: list[dict[str, Any]], batch_size: int) -> Iterator[list[dict[str, Any]]]:
    """Yield write batches with a positive, bounded number of timestamped records."""

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    for offset in range(0, len(records), batch_size):
        yield records[offset : offset + batch_size]


def write_batch_with_retries(
    session: ThingsBoardSession,
    *,
    path: str,
    batch: list[dict[str, Any]],
    max_attempts: int,
    retry_delay_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, str | None]:
    """Write one batch with bounded retry for transient ThingsBoard transport failures."""

    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds must not be negative")

    for attempt in range(1, max_attempts + 1):
        try:
            session_request(session, path=path, method="POST", payload=batch)
        except (HTTPError, URLError, OSError) as error:
            if attempt == max_attempts:
                return attempt - 1, f"{type(error).__name__}: {error}"
            sleep(retry_delay_seconds * (2 ** (attempt - 1)))
        else:
            return attempt - 1, None
    raise AssertionError("write retry loop exited unexpectedly")


def first_raw_timestamp(session: ThingsBoardSession) -> int:
    """Return the earliest retained raw-packet timestamp."""

    now_ms = int(time.time() * 1000)
    payload = fetch_timeseries(
        session,
        keys=(RAW_KEY,),
        start_ts=1,
        end_ts=now_ms,
        limit=1,
    )
    rows = payload.get(RAW_KEY, [])
    if not rows or not isinstance(rows[0].get("ts"), int):
        raise ValueError("The ATMOS device has no retained raw data_data_sum telemetry")
    return rows[0]["ts"]


def backfill_atmos41(
    session: ThingsBoardSession,
    *,
    start_ts: int,
    end_ts: int,
    chunk_ms: int,
    write_batch_size: int,
    max_write_attempts: int,
    write_retry_delay_seconds: float,
    apply: bool,
    report_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Plan or apply an idempotent raw-packet replay over one time interval."""

    if chunk_ms < 1:
        raise ValueError("chunk_ms must be positive")
    report: dict[str, Any] = {
        "device_id": DEVICE_ID,
        "raw_key": RAW_KEY,
        "target_keys": list(BACKFILL_KEYS),
        "start_ts": start_ts,
        "end_ts": end_ts,
        "apply": apply,
        "chunks": 0,
        "raw_rows": 0,
        "invalid_raw_rows": 0,
        "records_needing_backfill": 0,
        "values_needing_backfill": 0,
        "written_records": 0,
        "written_values": 0,
        "write_retries": 0,
        "last_processed_ts": start_ts - 1,
        "failed_chunk_start_ts": None,
        "failed_chunk_end_ts": None,
        "failure": None,
        "complete": False,
    }
    target_path = f"/api/plugins/telemetry/DEVICE/{DEVICE_ID}/timeseries/ANY"

    for chunk_start, chunk_end in chunk_ranges(start_ts, end_ts, chunk_ms):
        try:
            raw_payload = fetch_timeseries(
                session, keys=(RAW_KEY,), start_ts=chunk_start, end_ts=chunk_end, limit=5000
            )
            raw_rows = raw_payload.get(RAW_KEY, [])
            existing_payload = fetch_timeseries(
                session, keys=BACKFILL_KEYS, start_ts=chunk_start, end_ts=chunk_end, limit=5000
            )
            records, invalid_rows = missing_backfill_records(
                raw_rows, known_timestamps=existing_timestamps(existing_payload)
            )
            report["chunks"] += 1
            report["raw_rows"] += len(raw_rows)
            report["invalid_raw_rows"] += invalid_rows
            report["records_needing_backfill"] += len(records)
            report["values_needing_backfill"] += sum(
                len(record["values"]) for record in records
            )
            if apply:
                for batch in batches(records, write_batch_size):
                    retries, failure = write_batch_with_retries(
                        session,
                        path=target_path,
                        batch=batch,
                        max_attempts=max_write_attempts,
                        retry_delay_seconds=write_retry_delay_seconds,
                    )
                    report["write_retries"] += retries
                    if failure is not None:
                        raise RuntimeError(failure)
                    report["written_records"] += len(batch)
                    report["written_values"] += sum(len(record["values"]) for record in batch)
        except Exception as error:
            report["failed_chunk_start_ts"] = chunk_start
            report["failed_chunk_end_ts"] = chunk_end
            report["failure"] = f"{type(error).__name__}: {error}"
            if report_callback is not None:
                report_callback(report)
            return report
        report["last_processed_ts"] = chunk_end
        if report_callback is not None:
            report_callback(report)
        print(
            f"processed through {chunk_end}: {report['written_records']} records, "
            f"{report['written_values']} values written",
            flush=True,
        )
    report["complete"] = True
    if report_callback is not None:
        report_callback(report)
    return report


def main() -> int:
    """Run a dry-run or an explicitly approved timestamp-preserving backfill."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
    )
    parser.add_argument("--start-ts", type=int)
    parser.add_argument("--end-ts", type=int)
    parser.add_argument(
        "--chunk-hours",
        type=float,
        default=24,
        help="Read and reconcile raw telemetry in this many hours per request (default: 24).",
    )
    parser.add_argument(
        "--write-batch-size",
        type=int,
        default=500,
        help="Timestamped records per ThingsBoard write request (default: 500).",
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--max-write-attempts", default=4, type=int)
    parser.add_argument("--write-retry-delay-seconds", default=2.0, type=float)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    if args.chunk_hours <= 0:
        raise ValueError("--chunk-hours must be positive")
    if args.max_write_attempts < 1:
        raise ValueError("--max-write-attempts must be positive")
    if args.write_retry_delay_seconds < 0:
        raise ValueError("--write-retry-delay-seconds must not be negative")
    if args.apply and args.report is None:
        raise ValueError("--apply requires --report so the backfill outcome is recorded")

    session = load_authenticated_session(args.config)
    start_ts = args.start_ts if args.start_ts is not None else first_raw_timestamp(session)
    end_ts = args.end_ts if args.end_ts is not None else int(time.time() * 1000)

    def report_callback(report: dict[str, Any]) -> None:
        if args.report is not None:
            write_json(args.report, report, create_parents=True)

    report = backfill_atmos41(
        session,
        start_ts=start_ts,
        end_ts=end_ts,
        chunk_ms=int(args.chunk_hours * 60 * 60 * 1000),
        write_batch_size=args.write_batch_size,
        max_write_attempts=args.max_write_attempts,
        write_retry_delay_seconds=args.write_retry_delay_seconds,
        apply=args.apply,
        report_callback=report_callback if args.report is not None else None,
    )
    if args.report is not None:
        write_json(args.report, report, create_parents=True)
    print(json.dumps(report, indent=2))
    return 1 if report["failure"] is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
