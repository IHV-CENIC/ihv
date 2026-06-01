#!/usr/bin/env python3
"""Collect a redacted inventory of live InfluxDB buckets and measurements."""

from __future__ import annotations

import argparse
import json
import ssl
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[1]
if __package__ in {None, ""}:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.config_loading import build_ssl_context
from scripts.config_placeholders import is_placeholder
from scripts.influxdb_common import (
    api_flux_query,
    basic_auth_header,
    build_auth_headers,
    load_config,
    measurement_names,
    parse_annotated_csv_values,
    signin_session_headers,
)
from scripts.json_helpers import write_json
from scripts.service_urls import normalize_influxdb_base_url as normalize_base_url


def api_get_json(
    *,
    base_url: str,
    path: str,
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
) -> dict[str, Any]:
    """Issue a JSON GET request against one InfluxDB API path."""
    request = Request(
        f"{base_url}{path}",
        headers={**headers, "Accept": "application/json"},
        method="GET",
    )
    with urlopen(request, context=ssl_context) as response:
        return json.loads(response.read().decode("utf-8"))


def field_names(
    *,
    base_url: str,
    bucket_name: str,
    measurement_name: str,
    config: dict[str, Any],
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    range_start: str,
) -> list[str]:
    """Return the distinct field names observed for one measurement."""
    query = f'''
from(bucket: "{bucket_name}")
  |> range(start: {range_start})
  |> filter(fn: (r) => r._measurement == "{measurement_name}")
  |> keep(columns: ["_field"])
  |> distinct(column: "_field")
'''.strip()
    payload = api_flux_query(
        base_url=base_url,
        config=config,
        headers=headers,
        query=query,
        ssl_context=ssl_context,
    )
    return parse_annotated_csv_values(payload, ["_field", "_value"])


def summarize_bucket(
    *,
    bucket: dict[str, Any],
    base_url: str,
    config: dict[str, Any],
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    range_start: str,
) -> dict[str, Any]:
    """Build the redacted inventory summary for one InfluxDB bucket."""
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

    measurements = measurement_names(
        base_url=base_url,
        bucket_name=bucket_name,
        config=config,
        headers=headers,
        ssl_context=ssl_context,
        range_start=range_start,
    )

    for name in measurements:
        summary["measurements"].append(
            {
                "name": name,
                "fields": field_names(
                    base_url=base_url,
                    bucket_name=bucket_name,
                    measurement_name=name,
                    config=config,
                    headers=headers,
                    ssl_context=ssl_context,
                    range_start=range_start,
                ),
            }
        )

    return summary


def collect_inventory(config_path: Path, range_start: str) -> dict[str, Any]:
    """Collect the redacted InfluxDB bucket and measurement inventory payload."""
    config = load_config(config_path)
    base_url = normalize_base_url(str(config.get("url", "")))
    headers, auth_mode = build_auth_headers(config)
    ssl_context = build_ssl_context(config)

    if auth_mode == "basic-bootstrap":
        headers, auth_mode = signin_session_headers(
            base_url=base_url,
            config=config,
            ssl_context=ssl_context,
        )

    bucket_params: dict[str, str] = {}
    org_id = config.get("org_id")
    org = config.get("org")
    if isinstance(org_id, str) and not is_placeholder(org_id):
        bucket_params["orgID"] = org_id
    elif isinstance(org, str) and not is_placeholder(org):
        bucket_params["org"] = org

    bucket_query = urlencode(bucket_params)
    bucket_path = "/api/v2/buckets"
    if bucket_query:
        bucket_path = f"{bucket_path}?{bucket_query}"

    buckets_payload = api_get_json(
        base_url=base_url,
        path=bucket_path,
        headers=headers,
        ssl_context=ssl_context,
    )

    inventory: dict[str, Any] = {
        "base_url": base_url,
        "org": config.get("org"),
        "org_id": config.get("org_id"),
        "auth_mode": auth_mode,
        "buckets": [],
    }

    for bucket in buckets_payload.get("buckets", []):
        inventory["buckets"].append(
            summarize_bucket(
                bucket=bucket,
                base_url=base_url,
                config=config,
                headers=headers,
                ssl_context=ssl_context,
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
