"""Poll the vineyard PurpleAir sensor and write the sample to both telemetry sinks."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from dashboard.purpleair.api_telemetry import api_telemetry_record as _telemetry_record
from dashboard.purpleair.influxdb_sink import write_telemetry as _write_influxdb
from dashboard.purpleair.source import DEFAULT_SENSOR_INDEX
from dashboard.purpleair.source import fetch_api_sample as _fetch_api_sample
from dashboard.thingsboard.thingsboard_device_telemetry import (
    upload_telemetry as _write_thingsboard,
)
from scripts.json_helpers import emit_json_report


def _environment_value(name: str, *, enabled: bool = True) -> str:
    """Read a required value unchanged, or return empty without reading when disabled."""

    if not enabled:
        return ""
    value = os.environ.get(name, "")
    if value.strip():
        return value
    raise ValueError(f"{name} is required")


def sync_sample(
    *,
    api_key: str,
    sensor_index: int,
    thingsboard_url: str,
    thingsboard_token: str,
    influxdb_url: str,
    influxdb_org: str,
    influxdb_bucket: str,
    influxdb_token: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Fetch one sample and submit it independently to both idempotent sinks."""

    sample = _fetch_api_sample(api_key, sensor_index=sensor_index)
    record = _telemetry_record(sample)
    report: dict[str, Any] = {
        "sensorIndex": sensor_index,
        "sensorName": record["values"].get("sensorName"),
        "timestamp": record["ts"],
        "fieldCount": len(record["values"]),
        "fields": sorted(record["values"]),
        "thingsboardWritten": 0,
        "influxdbWritten": 0,
        "dryRun": dry_run,
    }
    if dry_run:
        return report

    failures: list[str] = []
    try:
        report["thingsboardWritten"] = _write_thingsboard(
            thingsboard_url=thingsboard_url,
            access_token=thingsboard_token,
            records=[record],
        )
    except (OSError, ValueError) as error:
        failures.append(f"ThingsBoard: {error}")
    try:
        report["influxdbWritten"] = _write_influxdb(
            influxdb_url=influxdb_url,
            org=influxdb_org,
            bucket=influxdb_bucket,
            token=influxdb_token,
            records=[record],
        )
    except (OSError, ValueError) as error:
        failures.append(f"InfluxDB: {error}")
    if failures:
        raise RuntimeError("; ".join(failures))
    return report


def main() -> int:
    """Run one poll and emit a credential-free JSON report.

    Returns:
        Zero after a successful dry run or sink write; one for a handled source or sink error.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sensor-index",
        type=int,
        default=int(os.environ.get("PURPLEAIR_SENSOR_INDEX", DEFAULT_SENSOR_INDEX)),
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        report = sync_sample(
            api_key=_environment_value("PURPLEAIR_API_KEY"),
            sensor_index=args.sensor_index,
            thingsboard_url=_environment_value("THINGSBOARD_URL", enabled=not args.dry_run),
            thingsboard_token=_environment_value(
                "THINGSBOARD_DEVICE_TOKEN", enabled=not args.dry_run
            ),
            influxdb_url=_environment_value("INFLUXDB_URL", enabled=not args.dry_run),
            influxdb_org=_environment_value("INFLUXDB_ORG", enabled=not args.dry_run),
            influxdb_bucket=_environment_value("INFLUXDB_BUCKET", enabled=not args.dry_run),
            influxdb_token=_environment_value("INFLUXDB_TOKEN", enabled=not args.dry_run),
            dry_run=args.dry_run,
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"PurpleAir sync failed: {error}", file=sys.stderr)
        return 1
    emit_json_report(report, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
