#!/usr/bin/env python3
"""Collect a redacted inventory of live InfluxDB buckets and measurements."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from dashboard.influxdb.influxdb_common import (
    InfluxRequestContext,
    api_get_json as _api_get_json,
    api_flux_query as _api_flux_query,
    load_request_context,
    measurement_names as _measurement_names,
    organization_query_params,
    parse_annotated_csv_values,
)
from scripts.json_helpers import write_json


def field_names(
    *,
    request_context: InfluxRequestContext,
    bucket_name: str,
    measurement_name: str,
    range_start: str,
) -> list[str]:
    """Return the distinct field names observed for one measurement.

    Args:
        request_context: Authenticated request setup for the current probe run.
        bucket_name: Bucket that owns the measurement.
        measurement_name: Measurement to inspect for field names.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Sorted distinct field names observed in the requested window.
    """
    query = f'''
from(bucket: "{bucket_name}")
  |> range(start: {range_start})
  |> filter(fn: (r) => r._measurement == "{measurement_name}")
  |> keep(columns: ["_field"])
  |> distinct(column: "_field")
'''.strip()
    payload = _api_flux_query(request_context, query)
    return parse_annotated_csv_values(payload, ["_field", "_value"])


def summarize_bucket(
    *,
    bucket: dict[str, Any],
    request_context: InfluxRequestContext,
    range_start: str,
) -> dict[str, Any]:
    """Build the redacted inventory summary for one InfluxDB bucket.

    Args:
        bucket: Bucket record returned by the InfluxDB API.
        request_context: Authenticated request setup for the current probe run.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Redacted bucket metadata with measurements and field names.
    """
    bucket_name = bucket.get("name", "<unknown>")
    summary: dict[str, Any] = {
        "name": bucket_name,
        "id": bucket.get("id"),
        "retention_seconds": None,
        "measurements": [],
    }

    retention_rules = bucket.get("retentionRules") or []
    if retention_rules:
        every_seconds = retention_rules[0].get("everySeconds")
        if isinstance(every_seconds, int):
            summary["retention_seconds"] = every_seconds

    measurements = _measurement_names(
        request_context,
        bucket_name=bucket_name,
        range_start=range_start,
    )

    for name in measurements:
        summary["measurements"].append(
            {
                "name": name,
                "fields": field_names(
                    request_context=request_context,
                    bucket_name=bucket_name,
                    measurement_name=name,
                    range_start=range_start,
                ),
            }
        )

    return summary


def collect_inventory(config_path: Path, range_start: str) -> dict[str, Any]:
    """Collect the redacted InfluxDB bucket and measurement inventory payload.

    Args:
        config_path: Path to the InfluxDB credentials configuration.
        range_start: Flux duration or timestamp that bounds field inspection.

    Returns:
        Redacted API base URL, auth mode, buckets, measurements, and field names.
    """
    request_context = load_request_context(config_path)
    bucket_query = urlencode(organization_query_params(request_context.config))
    bucket_path = f"/api/v2/buckets?{bucket_query}"

    buckets_payload = _api_get_json(request_context, bucket_path)

    inventory: dict[str, Any] = {
        "base_url": request_context.base_url,
        "org": request_context.config.get("org"),
        "org_id": request_context.config.get("org_id"),
        "auth_mode": request_context.auth_mode,
        "buckets": [],
    }

    for bucket in buckets_payload.get("buckets", []):
        inventory["buckets"].append(
            summarize_bucket(
                bucket=bucket,
                request_context=request_context,
                range_start=range_start,
            )
        )

    return inventory


def print_summary(inventory: dict[str, Any]) -> None:
    """Print a short human-readable summary of the collected inventory."""
    print(f"InfluxDB base URL: {inventory['base_url']}")
    print(f"Auth mode: {inventory['auth_mode']}")
    print(f"Bucket count: {len(inventory['buckets'])}")
    for bucket in inventory["buckets"]:
        print(f"- Bucket: {bucket['name']}")
        retention = bucket.get("retention_seconds")
        if retention is None:
            print("  Retention: infinite or unspecified")
        else:
            print(f"  Retention seconds: {retention}")
        measurements = bucket.get("measurements", [])
        if not measurements:
            print("  Measurements: none found in requested time range")
            continue
        for measurement in measurements:
            fields = ", ".join(measurement["fields"]) or "no fields found"
            print(f"  Measurement: {measurement['name']}")
            print(f"    Fields: {fields}")


def main() -> int:
    """Run the CLI inventory probe and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/influxdb-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument("--range-start", default="-90d")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        inventory = collect_inventory(args.config, args.range_start)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"InfluxDB inventory probe failed: {exc}", file=sys.stderr)
        return 1

    print_summary(inventory)
    if args.output:
        write_json(args.output, inventory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
