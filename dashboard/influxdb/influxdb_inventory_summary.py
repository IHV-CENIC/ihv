"""Print concise summaries of collected InfluxDB bucket inventories."""

from __future__ import annotations

from typing import Any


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


__all__ = ["print_summary"]
