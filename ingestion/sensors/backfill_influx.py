"""Backfill the reconciled InfluxDB and ThingsBoard history into Postgres.

This module owns the command surface only: argument parsing, credential admission, repository
lifetime, window iteration, and the final run report. Reading, verifying, and persisting one
window belongs to :mod:`ingestion.sensors.backfill_windows`.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys

import psycopg2

from sensors.influxdb.sensor_notebook import (
    DEFAULT_BUCKET,
    DEFAULT_ORG,
    DEFAULT_URL,
)
from map.postgres.postgres_runtime import PostgresSettings
from ingestion.sensors import backfill_reports
from ingestion.sensors.backfill_windows import (
    InfluxWindowSource,
    backfill_window,
)
from ingestion.sensors.repository import SensorRepository
from k8s.runtime.incluster_runtime import require_incluster_runtime
from common.io.json_helpers import emit_json_report
from common.values.time_helpers import (
    format_aware_rfc3339,
    parse_aware_rfc3339_utc,
    utc_now_iso,
)


_DEFAULT_START = "2026-01-22T00:00:00Z"


def main() -> int:
    """Stream bounded historical windows into Postgres and record verification.

    Returns:
        Zero after successful verification and report emission; one for a handled source,
        persistence, or report failure.
    """

    require_incluster_runtime("sensor history backfill")

    args = _parse_args()
    repository: SensorRepository | None = None
    try:
        start, end = _validated_range(args)
        source = InfluxWindowSource(
            base_url=args.influx_url,
            token=_required_influx_token(args.influx_token_env),
            org=args.org,
            bucket=args.bucket,
            device_name=args.device,
            refresh_existing=args.refresh_existing,
        )
        if args.apply:
            repository = _open_repository(args)

        total = 0
        payload_uplinks = 0
        window_reports: list[dict[str, object]] = []
        cursor = start
        while cursor < end:
            stop = min(cursor + timedelta(hours=args.window_hours), end)
            outcome = backfill_window(source, start=cursor, stop=stop, repository=repository)
            total += outcome.uplink_count
            payload_uplinks += outcome.payload_count
            window_reports.append(outcome.report)
            print(json.dumps(outcome.report, sort_keys=True), flush=True)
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
        report = backfill_reports.build_backfill_report(
            apply=args.apply,
            refresh_existing=args.refresh_existing,
            window_start=format_aware_rfc3339(start),
            window_end=format_aware_rfc3339(end),
            device_name=args.device,
            uplink_count=total,
            payload_count=payload_uplinks,
            persisted_uplink_count=persisted,
            distinct_device_count=distinct_devices,
            persisted_earliest=earliest,
            persisted_latest=latest,
            windows=window_reports,
        )
        emit_json_report(report, output_path=args.report)
        return 0
    except (OSError, ValueError, psycopg2.Error) as exc:
        print(f"Postgres sensor backfill failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if repository is not None:
            repository.close()


def _required_influx_token(variable: str) -> str:
    """Require an operator-provided raw read credential before opening a source."""
    token = os.getenv(variable, "")
    if not token.strip():
        raise ValueError(f"{variable} is required for authenticated history backfill")
    return token


def _parse_args() -> argparse.Namespace:
    """Parse the Influx source, Postgres destination, window, and report options."""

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
        default=Path("tmp/tasks/sensors/chirpstack/evidence/postgres-sensor-backfill.json"),
    )
    return parser.parse_args()


def _validated_range(args: argparse.Namespace) -> tuple[datetime, datetime]:
    """Return the ordered backfill bounds after rejecting an unusable window size.

    Args:
        args: Parsed command options.

    Returns:
        Timezone-aware inclusive start and exclusive end.

    Raises:
        ValueError: If the range is empty or the window size is outside one hour to 31 days.
    """

    start = parse_aware_rfc3339_utc(args.start)
    end = parse_aware_rfc3339_utc(args.end)
    if end <= start:
        raise ValueError("end must be after start")
    if args.window_hours < 1 or args.window_hours > 24 * 31:
        raise ValueError("window-hours must be between 1 and 744")
    return start, end


def _open_repository(args: argparse.Namespace) -> SensorRepository:
    """Open and check the existing destination schema for an applied run.

    Args:
        args: Parsed command options carrying the Postgres destination.

    Returns:
        A schema-checked repository the caller must close.

    Raises:
        ValueError: If the configured password environment variable is empty.
    """

    password = os.getenv(args.postgres_password_env, "")
    if not password:
        raise ValueError(f"{args.postgres_password_env} is required with --apply")
    repository = SensorRepository.from_settings(
        PostgresSettings(
            host=args.postgres_host,
            port=args.postgres_port,
            database=args.postgres_db,
            user=args.postgres_user,
            password=password,
        ),
        connect_timeout_seconds=5,
        statement_timeout_ms=10_000,
        lock_timeout_ms=5_000,
    )
    try:
        repository.check_schema()
    except Exception:
        repository.close()
        raise
    return repository


if __name__ == "__main__":
    raise SystemExit(main())
