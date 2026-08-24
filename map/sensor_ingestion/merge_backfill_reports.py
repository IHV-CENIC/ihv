"""Merge contiguous verified sensor-backfill reports and reread Postgres."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import json
import os
from pathlib import Path
import sys
from typing import Any

import psycopg2

from map.sensor_ingestion import backfill_reports
from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import PostgresSettings
from scripts.json_helpers import write_json
from scripts.incluster_runtime import require_incluster_runtime
from scripts.time_helpers import parse_rfc3339_utc


def main() -> int:
    """Merge report files and require exact persisted parity across their full range."""

    require_incluster_runtime("sensor backfill report merge")

    parser = argparse.ArgumentParser()
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument(
        "--postgres-host",
        default="map-postgis.ihv-cenic.svc.cluster.local",
    )
    parser.add_argument("--postgres-port", type=int, default=5432)
    parser.add_argument("--postgres-db", default="ihv-cenic")
    parser.add_argument("--postgres-user", default="ihv-cenic")
    parser.add_argument("--postgres-password-env", default="POSTGRES_PASSWORD")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("dashboard/chirpstack/reconciliation/postgres-sensor-backfill.json"),
    )
    args = parser.parse_args()
    repository: SensorRepository | None = None
    try:
        password = os.getenv(args.postgres_password_env, "")
        if not password:
            raise ValueError(f"{args.postgres_password_env} is required")
        parts = [_read_report(path) for path in args.reports]
        report = backfill_reports.merge_report_parts(parts)
        start = parse_rfc3339_utc(report["window_start"])
        end = parse_rfc3339_utc(report["window_end"])
        repository = SensorRepository.from_settings(
            PostgresSettings(
                host=args.postgres_host,
                port=args.postgres_port,
                database=args.postgres_db,
                user=args.postgres_user,
                password=password,
            )
        )
        persisted, _payload_count = repository.historical_window_stats(start, end)
        if persisted != report["uplink_count"]:
            raise ValueError(
                f"merged count mismatch: source {report['uplink_count']}, "
                f"persisted {persisted}"
            )
        distinct_devices, earliest, latest = repository.historical_range_metadata(start, end)
        report.update(
            backfill_reports.persistence_metadata(
                persisted_uplink_count=persisted,
                distinct_device_count=distinct_devices,
                earliest=earliest,
                latest=latest,
            )
        )
        write_json(args.output, report, create_parents=True, sort_keys=True)
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
        return 0
    except (json.JSONDecodeError, OSError, TypeError, ValueError, psycopg2.Error) as exc:
        print(f"Postgres sensor report merge failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if repository is not None:
            repository.close()


def _read_report(path: Path) -> Mapping[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"report must contain a JSON object: {path}")
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
