"""Poll the vineyard PurpleAir sensor and write the sample to both telemetry sinks."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import os
import sys
import time
import uuid
from typing import Any
from urllib.error import HTTPError

from sensors.purpleair.api_telemetry import api_telemetry_record as _telemetry_record
from sensors.purpleair.influxdb_sink import write_telemetry as _write_influxdb
from sensors.purpleair.source import DEFAULT_SENSOR_INDEX
from sensors.purpleair.source import fetch_api_sample as _fetch_api_sample
from sensors.thingsboard.thingsboard_device_telemetry import (
    upload_telemetry as _write_thingsboard,
)
from common.io.json_helpers import canonical_json_bytes, emit_json_report


def _environment_value(name: str, *, enabled: bool = True) -> str:
    """Read a required value unchanged, or return empty without reading when disabled."""

    if not enabled:
        return ""
    value = os.environ.get(name, "")
    if value.strip():
        return value
    raise ValueError(f"{name} is required")


class SyncFailure(RuntimeError):
    """Retain the safe report when a source or sink fails.

    Attributes:
        report: Source identity, bounded timings and independent sink outcomes.
    """

    def __init__(self, report: dict[str, Any]) -> None:
        """Keep the report and expose a safe failure summary."""
        self.report = report
        failed = [
            f"{label}: {outcome['errorType']}"
            for label, outcome in [
                ("Source", report["source"]),
                ("ThingsBoard", report["sinks"]["thingsboard"]),
                ("InfluxDB", report["sinks"]["influxdb"]),
            ]
            if outcome["status"] == "failed"
        ]
        super().__init__(", ".join(failed))


def _failure_details(error: Exception) -> dict[str, Any]:
    """Return an exception class and optional HTTP status without its message or URL."""
    result: dict[str, Any] = {"status": "failed", "errorType": type(error).__name__}
    status = getattr(error, "code", None)
    if type(status) is int and 100 <= status <= 599:
        result["httpStatus"] = status
    if isinstance(error, HTTPError):
        try:
            error.close()
        except OSError as close_error:
            result["responseCloseErrorType"] = type(close_error).__name__
    return result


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
    """Fetch one sample and retain safe outcomes from both independent submissions.

    Raises:
        SyncFailure: If collection or either sink fails. Its report retains each outcome.
    """
    started = time.monotonic()
    report: dict[str, Any] = {
        "sensorIndex": sensor_index,
        "sensorName": None,
        "timestamp": None,
        "fieldCount": 0,
        "fields": [],
        "thingsboardWritten": 0,
        "influxdbWritten": 0,
        "dryRun": dry_run,
        "deliveryVerified": False,
        "execution": {
            "id": uuid.uuid4().hex,
            "podUid": os.environ.get("POD_UID", ""),
            "startedAt": datetime.now(timezone.utc).isoformat(),
        },
        "source": {"status": "not_attempted"},
        "sinks": {
            name: {"status": "not_attempted", "acceptedRecords": 0}
            for name in ["thingsboard", "influxdb"]
        },
    }
    source = report["source"]
    source["startedAt"] = datetime.now(timezone.utc).isoformat()
    source_started = time.monotonic()
    try:
        sample = _fetch_api_sample(api_key, sensor_index=sensor_index)
        record = _telemetry_record(sample)
        source.update(
            {
                "status": "fetched",
                "timestamp": record["ts"],
                "sha256": hashlib.sha256(canonical_json_bytes(record)).hexdigest(),
                "hashScope": "normalized-api-telemetry-record",
            }
        )
        report.update(
            {
                "sensorName": record["values"].get("sensorName"),
                "timestamp": record["ts"],
                "fieldCount": len(record["values"]),
                "fields": sorted(record["values"]),
            }
        )
    except Exception as error:
        source.update(_failure_details(error))
        source["durationSeconds"] = round(time.monotonic() - source_started, 6)
        source["completedAt"] = datetime.now(timezone.utc).isoformat()
        report["execution"]["durationSeconds"] = round(time.monotonic() - started, 6)
        raise SyncFailure(report) from None
    source["durationSeconds"] = round(time.monotonic() - source_started, 6)
    source["completedAt"] = datetime.now(timezone.utc).isoformat()
    if not dry_run:
        submissions = [
            (
                "thingsboard",
                "thingsboardWritten",
                lambda: _write_thingsboard(
                    thingsboard_url=thingsboard_url,
                    access_token=thingsboard_token,
                    records=[record],
                ),
            ),
            (
                "influxdb",
                "influxdbWritten",
                lambda: _write_influxdb(
                    influxdb_url=influxdb_url,
                    org=influxdb_org,
                    bucket=influxdb_bucket,
                    token=influxdb_token,
                    records=[record],
                ),
            ),
        ]
        for name, legacy_count, submit in submissions:
            outcome = report["sinks"][name]
            outcome["startedAt"] = datetime.now(timezone.utc).isoformat()
            sink_started = time.monotonic()
            try:
                accepted = submit()
                report[legacy_count] = outcome["acceptedRecords"] = accepted
                outcome["status"] = "accepted"
            except Exception as error:
                outcome.update(_failure_details(error))
            outcome["durationSeconds"] = round(time.monotonic() - sink_started, 6)
            outcome["completedAt"] = datetime.now(timezone.utc).isoformat()
    report["execution"]["durationSeconds"] = round(time.monotonic() - started, 6)
    if any(outcome["status"] == "failed" for outcome in report["sinks"].values()):
        raise SyncFailure(report) from None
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
    except SyncFailure as error:
        emit_json_report(error.report, sort_keys=False)
        print(f"PurpleAir sync failed: {error}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError) as error:
        print(f"PurpleAir sync configuration failed: {type(error).__name__}", file=sys.stderr)
        return 1
    emit_json_report(report, sort_keys=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
