"""Merge contiguous verified sensor-backfill reports and reread Postgres."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import json
import os
from pathlib import Path
import sys
from typing import Any

import psycopg2

from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import PostgresSettings
from scripts.json_helpers import write_json
from scripts.incluster_runtime import require_incluster_runtime
from scripts.time_helpers import parse_rfc3339_utc, utc_now_iso


def merge_report_parts(parts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Merge contiguous applied reports after validating their internal counts."""

    if not parts:
        raise ValueError("at least one report part is required")
    ordered = sorted(parts, key=lambda part: _required_text(part, "window_start"))
    windows: list[dict[str, Any]] = []
    expected_start = _required_text(ordered[0], "window_start")
    total = 0
    payload_total = 0
    for index, part in enumerate(ordered):
        if part.get("schema_version") != 1 or part.get("apply") is not True:
            raise ValueError(f"report part {index + 1} is not an applied schema-v1 report")
        if part.get("credentials_in_report") is not False:
            raise ValueError(f"report part {index + 1} has no credential-safety assertion")
        part_start = _required_text(part, "window_start")
        part_end = _required_text(part, "window_end")
        if part_start != expected_start:
            raise ValueError(
                f"report parts are not contiguous: expected {expected_start}, got {part_start}"
            )
        part_total = _required_count(part, "uplink_count")
        if _required_count(part, "persisted_uplink_count") != part_total:
            raise ValueError(f"report part {index + 1} did not verify its persisted count")
        part_windows = part.get("windows")
        if not isinstance(part_windows, list) or not part_windows:
            raise ValueError(f"report part {index + 1} has no verified windows")
        expected_window_start = part_start
        for window in part_windows:
            if not isinstance(window, Mapping):
                raise ValueError(f"report part {index + 1} contains a non-object window")
            window_start = _required_text(window, "start")
            if window_start != expected_window_start:
                raise ValueError(f"report part {index + 1} windows are not contiguous")
            expected_window_start = _required_text(window, "stop")
        if expected_window_start != part_end:
            raise ValueError(f"report part {index + 1} windows do not reach its end")
        if sum(_required_count(window, "uplinks") for window in part_windows) != part_total:
            raise ValueError(f"report part {index + 1} window counts do not match its total")
        windows.extend(dict(window) for window in part_windows)
        total += part_total
        payload_total += _required_count(part, "uplinks_with_payload_count")
        expected_start = part_end
    return {
        "schema_version": 1,
        "recorded_at": utc_now_iso(),
        "apply": True,
        "window_start": _required_text(ordered[0], "window_start"),
        "window_end": _required_text(ordered[-1], "window_end"),
        "source": "InfluxDB after verified ThingsBoard-to-Influx reconciliation",
        "thingsboard_reconciliation_report": (
            "dashboard/chirpstack/reconciliation/thingsboard-fleet-influx-backfill.json"
        ),
        "uplink_count": total,
        "uplinks_with_payload_count": payload_total,
        "uplinks_without_decoded_payload_count": total - payload_total,
        "windows": windows,
        "merged_part_count": len(ordered),
        "credentials_in_report": False,
    }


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
        report = merge_report_parts(parts)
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
            {
                "persisted_uplink_count": persisted,
                "distinct_device_count": distinct_devices,
                "persisted_earliest": earliest.isoformat() if earliest else None,
                "persisted_latest": latest.isoformat() if latest else None,
            }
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


def _required_text(record: Mapping[str, Any], name: str) -> str:
    value = record.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError(f"report field {name} must be non-empty text")
    return value


def _required_count(record: Mapping[str, Any], name: str) -> int:
    value = record.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"report field {name} must be a non-negative integer")
    return value


if __name__ == "__main__":
    raise SystemExit(main())
