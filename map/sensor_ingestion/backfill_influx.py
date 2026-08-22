"""Backfill the reconciled InfluxDB and ThingsBoard history into Postgres."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Callable, TypeVar
from urllib.error import HTTPError, URLError

import psycopg2

from dashboard.influxdb.sensor_notebook import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    DEFAULT_URL,
    PUBLIC_READ_TOKEN,
)
from map.sensor_ingestion.influx_history import count_influx_uplinks, read_influx_window
from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import PostgresSettings
from scripts.json_helpers import write_json
from scripts.incluster_runtime import require_incluster_runtime
from scripts.time_helpers import utc_now_iso


_DEFAULT_START = "2026-01-22T00:00:00Z"
_ResultT = TypeVar("_ResultT")


def main() -> int:
    """Stream bounded historical windows into Postgres and record verification."""

    require_incluster_runtime("sensor history backfill")

    parser = argparse.ArgumentParser()
    parser.add_argument("--influx-url", default=DEFAULT_URL)
    parser.add_argument("--influx-token-env", default="INFLUXDB_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--start", default=_DEFAULT_START)
    parser.add_argument("--end", default=utc_now_iso())
    parser.add_argument("--window-hours", type=int, default=24)
    parser.add_argument(
        "--device",
        help="Refresh only this exact Influx device name",
    )
    parser.add_argument(
        "--postgres-host",
        default="map-postgis.ihv-cenic.svc.cluster.local",
    )
    parser.add_argument("--postgres-port", type=int, default=5432)
    parser.add_argument("--postgres-db", default="ihv-cenic")
    parser.add_argument("--postgres-user", default="ihv-cenic")
    parser.add_argument("--postgres-password-env", default="POSTGRES_PASSWORD")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--refresh-existing",
        action="store_true",
        help=(
            "reread and idempotently merge every window even when its row count already "
            "matches, so newly reconciled fields and metadata reach Postgres"
        ),
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("dashboard/chirpstack/reconciliation/postgres-sensor-backfill.json"),
    )
    args = parser.parse_args()
    repository: SensorRepository | None = None
    try:
        start = _timestamp(args.start)
        end = _timestamp(args.end)
        if end <= start:
            raise ValueError("end must be after start")
        if args.window_hours < 1 or args.window_hours > 24 * 31:
            raise ValueError("window-hours must be between 1 and 744")
        token = os.getenv(args.influx_token_env, "") or PUBLIC_READ_TOKEN
        password = os.getenv(args.postgres_password_env, "")
        if args.apply and not password:
            raise ValueError(f"{args.postgres_password_env} is required with --apply")
        if args.apply:
            repository = SensorRepository.from_settings(
                PostgresSettings(
                    host=args.postgres_host,
                    port=args.postgres_port,
                    database=args.postgres_db,
                    user=args.postgres_user,
                    password=password,
                )
            )
            repository.initialize()

        total = 0
        payload_uplinks = 0
        window_reports: list[dict[str, object]] = []
        cursor = start
        while cursor < end:
            stop = min(cursor + timedelta(hours=args.window_hours), end)
            window_start = _rfc3339(cursor)
            window_stop = _rfc3339(stop)
            source_count: int | None = None
            persisted_before = None
            payload_count = 0
            reused_existing_rows = False
            if repository is not None:
                persisted_before, payload_count = repository.historical_window_stats(
                    cursor, stop, device_name=args.device
                )
                # Window writes are atomic. Only a non-empty prior window needs the
                # independent source count before it can be reused safely.
                if persisted_before:
                    source_count = _with_retry(
                        lambda: count_influx_uplinks(
                            base_url=args.influx_url,
                            token=token,
                            org=args.org,
                            bucket=args.bucket,
                            start=window_start,
                            stop=window_stop,
                            device_name=args.device,
                        ),
                        f"count {window_start} through {window_stop}",
                    )
                    reused_existing_rows = _reuse_existing_window(
                        persisted_before,
                        source_count,
                        refresh_existing=args.refresh_existing,
                    )
            if not reused_existing_rows:
                uplinks = _with_retry(
                    lambda: read_influx_window(
                        base_url=args.influx_url,
                        token=token,
                        org=args.org,
                        bucket=args.bucket,
                        start=window_start,
                        stop=window_stop,
                        device_name=args.device,
                    ),
                    f"read {window_start} through {window_stop}",
                )
                if source_count is not None and len(uplinks) != source_count:
                    raise ValueError(
                        f"source count mismatch for {window_start}: "
                        f"count query returned {source_count}, read returned {len(uplinks)}"
                    )
                source_count = len(uplinks)
                if repository is not None:
                    repository.write_uplinks(uplinks)
                    persisted_window, payload_count = repository.historical_window_stats(
                        cursor, stop, device_name=args.device
                    )
                    if persisted_window != source_count:
                        raise ValueError(
                            f"post-write count mismatch for {window_start}: "
                            f"source {source_count}, persisted {persisted_window}"
                        )
                else:
                    payload_count = sum(bool(item.object) for item in uplinks)
            if source_count is None:
                raise AssertionError("window source count was not resolved")
            total += source_count
            payload_uplinks += payload_count
            window_report = {
                "start": window_start,
                "stop": window_stop,
                "uplinks": source_count,
                "uplinks_with_payload": payload_count,
                "uplinks_without_decoded_payload": source_count - payload_count,
                "reused_existing_rows": reused_existing_rows,
                "refreshed_existing_rows": bool(args.refresh_existing and persisted_before),
            }
            window_reports.append(window_report)
            print(json.dumps(window_report, sort_keys=True), flush=True)
            cursor = stop

        persisted = None
        distinct_devices = None
        earliest = None
        latest = None
        if repository is not None:
            persisted, _payload_count = repository.historical_window_stats(
                start, end, device_name=args.device
            )
            distinct_devices, earliest, latest = repository.historical_range_metadata(
                start, end, device_name=args.device
            )
            if persisted != total:
                raise ValueError(
                    f"post-write count mismatch: planned {total}, persisted {persisted}"
                )
        report = {
            "schema_version": 1,
            "recorded_at": utc_now_iso(),
            "apply": args.apply,
            "refresh_existing": args.refresh_existing,
            "window_start": _rfc3339(start),
            "window_end": _rfc3339(end),
            "source": "InfluxDB after verified ThingsBoard-to-Influx reconciliation",
            "device_name": args.device,
            "thingsboard_reconciliation_report": (
                "dashboard/chirpstack/reconciliation/thingsboard-fleet-influx-backfill.json"
            ),
            "uplink_count": total,
            "uplinks_with_payload_count": payload_uplinks,
            "uplinks_without_decoded_payload_count": total - payload_uplinks,
            "persisted_uplink_count": persisted,
            "distinct_device_count": distinct_devices,
            "persisted_earliest": earliest.isoformat() if earliest else None,
            "persisted_latest": latest.isoformat() if latest else None,
            "windows": window_reports,
            "credentials_in_report": False,
        }
        write_json(args.report, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
        return 0
    except (HTTPError, URLError, OSError, ValueError, psycopg2.Error) as exc:
        print(f"Postgres sensor backfill failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if repository is not None:
            repository.close()


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _reuse_existing_window(
    persisted_count: int,
    source_count: int,
    *,
    refresh_existing: bool,
) -> bool:
    """Reuse a count-matched window unless an explicit metadata refresh was requested."""

    return not refresh_existing and persisted_count == source_count


def _rfc3339(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _with_retry(
    operation: Callable[[], _ResultT],
    description: str,
    *,
    attempts: int = 3,
) -> _ResultT:
    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except (HTTPError, URLError, OSError) as exc:
            if attempt == attempts:
                raise
            delay = 2 ** (attempt - 1)
            print(
                f"Influx {description} failed ({exc}); retrying in {delay}s",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)
    raise AssertionError("retry loop exhausted")


if __name__ == "__main__":
    raise SystemExit(main())
