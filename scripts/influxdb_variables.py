#!/usr/bin/env python3
"""Collect a redacted inventory of InfluxDB measurements, tags, and variable values."""

from __future__ import annotations

import argparse
import ssl
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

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
    measurement_names as measurements,
    parse_annotated_csv_values,
    signin_session_headers,
)
from scripts.json_helpers import write_json
from scripts.service_urls import normalize_influxdb_base_url as normalize_base_url


def is_system_tag(tag_name: str) -> bool:
    """Return whether an InfluxDB tag name is reserved/internal."""
    return tag_name.startswith("_")


def measurement_tag_keys(
    *,
    base_url: str,
    bucket_name: str,
    measurement_name: str,
    config: dict[str, Any],
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    range_start: str,
) -> list[str]:
    """Return the distinct non-system tag keys observed for one measurement."""
    query = f'''
import "influxdata/influxdb/schema"

schema.measurementTagKeys(
  bucket: "{bucket_name}",
  measurement: "{measurement_name}",
  start: {range_start},
)
'''.strip()
    payload = api_flux_query(
        base_url=base_url,
        config=config,
        headers=headers,
        query=query,
        ssl_context=ssl_context,
    )
    return parse_annotated_csv_values(payload, ["_value"])


def measurement_tag_values(
    *,
    base_url: str,
    bucket_name: str,
    measurement_name: str,
    tag_name: str,
    config: dict[str, Any],
    headers: dict[str, str],
    ssl_context: ssl.SSLContext | None,
    range_start: str,
) -> list[str]:
    """Return the distinct values observed for one measurement tag."""
    query = f'''
import "influxdata/influxdb/schema"

schema.measurementTagValues(
  bucket: "{bucket_name}",
  measurement: "{measurement_name}",
  tag: "{tag_name}",
  start: {range_start},
)
'''.strip()
    payload = api_flux_query(
        base_url=base_url,
        config=config,
        headers=headers,
        query=query,
        ssl_context=ssl_context,
    )
    return parse_annotated_csv_values(payload, ["_value"])


def collect_inventory(config_path: Path, bucket_name: str, range_start: str) -> dict[str, Any]:
    """Collect the redacted InfluxDB variable inventory payload for one bucket."""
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

    measurement_list = measurements(
        base_url=base_url,
        bucket_name=bucket_name,
        config=config,
        headers=headers,
        ssl_context=ssl_context,
        range_start=range_start,
    )

    tag_usage: dict[str, set[str]] = defaultdict(set)
    tag_values_by_name: dict[str, set[str]] = defaultdict(set)
    measurement_records: list[dict[str, Any]] = []
    for measurement_name in measurement_list:
        tags = measurement_tag_keys(
            base_url=base_url,
            bucket_name=bucket_name,
            measurement_name=measurement_name,
            config=config,
            headers=headers,
            ssl_context=ssl_context,
            range_start=range_start,
        )
        tags = [tag_name for tag_name in tags if not is_system_tag(tag_name)]
        tag_records: list[dict[str, Any]] = []
        for tag_name in tags:
            values = measurement_tag_values(
                base_url=base_url,
                bucket_name=bucket_name,
                measurement_name=measurement_name,
                tag_name=tag_name,
                config=config,
                headers=headers,
                ssl_context=ssl_context,
                range_start=range_start,
            )
            tag_usage[tag_name].add(measurement_name)
            tag_values_by_name[tag_name].update(values)
            tag_records.append({"name": tag_name, "values": values})
        measurement_records.append({"name": measurement_name, "tags": tag_records})

    return {
        "base_url": base_url,
        "bucket": bucket_name,
        "range_start": range_start,
        "auth_mode": auth_mode,
        "global_tags": [
            {
                "name": tag_name,
                "measurements": sorted(tag_usage[tag_name]),
                "values": sorted(tag_values_by_name[tag_name]),
            }
            for tag_name in sorted(tag_usage)
        ],
        "measurements": measurement_records,
    }


def render_variables_markdown(inventory: dict[str, Any]) -> str:
    """Render the collected InfluxDB variable inventory as Markdown."""
    lines: list[str] = []
    lines.append("# InfluxDB Variables")
    lines.append("")
    lines.append(f"- Base URL: `{inventory['base_url']}`")
    lines.append(f"- Bucket: `{inventory['bucket']}`")
    lines.append(f"- Query window start: `{inventory['range_start']}`")
    lines.append(f"- Auth mode used for inspection: `{inventory['auth_mode']}`")
    lines.append("")
    lines.append("## Global Tag Keys")
    lines.append("")
    global_tags = inventory.get("global_tags", [])
    if not global_tags:
        lines.append("No tag keys were returned for the requested bucket and time range.")
    else:
        for record in global_tags:
            values = ", ".join(f"`{value}`" for value in record["values"])
            measurement_count = len(record["measurements"])
            lines.append(f"- `{record['name']}` ({measurement_count} measurements): {values}")
    lines.append("")
    lines.append("## Per-Measurement Variables")
    lines.append("")
    for measurement in inventory.get("measurements", []):
        lines.append(f"### `{measurement['name']}`")
        lines.append("")
        if not measurement["tags"]:
            lines.append("No tag keys returned in the requested time window.")
            lines.append("")
            continue
        for tag in measurement["tags"]:
            if tag["values"]:
                values = ", ".join(f"`{value}`" for value in tag["values"])
            else:
                values = "No values returned"
            lines.append(f"- `{tag['name']}`: {values}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Run the CLI variable probe and return a process-style exit code."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="dashboard/influxdb-credentials.secret.yaml",
        type=Path,
    )
    parser.add_argument("--bucket", default="ihv")
    parser.add_argument("--range-start", default="-365d")
    parser.add_argument("--json-output", type=Path)
    parser.add_argument("--variables-output", type=Path)
    args = parser.parse_args()

    try:
        inventory = collect_inventory(args.config, args.bucket, args.range_start)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"InfluxDB variable probe failed: {exc}", file=sys.stderr)
        return 1

    if args.json_output:
        write_json(args.json_output, inventory)
    rendered = render_variables_markdown(inventory)
    if args.variables_output:
        args.variables_output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
