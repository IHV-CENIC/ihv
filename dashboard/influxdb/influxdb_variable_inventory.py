"""Collect redacted InfluxDB measurement tag keys and variable values."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from dashboard.influxdb.influxdb_auth import (
    InfluxRequestContext,
    load_request_context,
)
from dashboard.influxdb.influxdb_flux import (
    api_flux_query as _api_flux_query,
    measurement_names as _measurement_names,
    parse_annotated_csv_values,
)


def is_system_tag(tag_name: str) -> bool:
    """Return whether an InfluxDB tag name is reserved/internal."""
    return tag_name.startswith("_")


def measurement_tag_keys(
    *,
    request_context: InfluxRequestContext,
    bucket_name: str,
    measurement_name: str,
    range_start: str,
) -> list[str]:
    """Return the distinct non-system tag keys observed for one measurement.

    Args:
        request_context: Authenticated request setup for the current probe run.
        bucket_name: Bucket that owns the measurement.
        measurement_name: Measurement to inspect for tag keys.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Sorted distinct tag keys observed in the requested window.
    """
    query = f'''
import "influxdata/influxdb/schema"

schema.measurementTagKeys(
  bucket: "{bucket_name}",
  measurement: "{measurement_name}",
  start: {range_start},
)
'''.strip()
    payload = _api_flux_query(request_context, query)
    return parse_annotated_csv_values(payload, ["_value"])


def measurement_tag_values(
    *,
    request_context: InfluxRequestContext,
    bucket_name: str,
    measurement_name: str,
    tag_name: str,
    range_start: str,
) -> list[str]:
    """Return the distinct values observed for one measurement tag.

    Args:
        request_context: Authenticated request setup for the current probe run.
        bucket_name: Bucket that owns the measurement.
        measurement_name: Measurement that owns the tag.
        tag_name: Tag key to inspect for values.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Sorted distinct tag values observed in the requested window.
    """
    query = f'''
import "influxdata/influxdb/schema"

schema.measurementTagValues(
  bucket: "{bucket_name}",
  measurement: "{measurement_name}",
  tag: "{tag_name}",
  start: {range_start},
)
'''.strip()
    payload = _api_flux_query(request_context, query)
    return parse_annotated_csv_values(payload, ["_value"])


def collect_inventory(config_path: Path, bucket_name: str, range_start: str) -> dict[str, Any]:
    """Collect the redacted InfluxDB variable inventory payload for one bucket.

    Args:
        config_path: Path to the InfluxDB credentials configuration.
        bucket_name: Bucket to inspect for measurements and tag values.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Redacted measurement, tag-key, and tag-value inventory for the requested bucket.
    """
    request_context = load_request_context(config_path)
    measurement_list = _measurement_names(
        request_context,
        bucket_name=bucket_name,
        range_start=range_start,
    )

    tag_usage: dict[str, set[str]] = defaultdict(set)
    tag_values_by_name: dict[str, set[str]] = defaultdict(set)
    measurement_records: list[dict[str, Any]] = []
    for measurement_name in measurement_list:
        tags = measurement_tag_keys(
            request_context=request_context,
            bucket_name=bucket_name,
            measurement_name=measurement_name,
            range_start=range_start,
        )
        tags = [tag_name for tag_name in tags if not is_system_tag(tag_name)]
        tag_records: list[dict[str, Any]] = []
        for tag_name in tags:
            values = measurement_tag_values(
                request_context=request_context,
                bucket_name=bucket_name,
                measurement_name=measurement_name,
                tag_name=tag_name,
                range_start=range_start,
            )
            tag_usage[tag_name].add(measurement_name)
            tag_values_by_name[tag_name].update(values)
            tag_records.append({"name": tag_name, "values": values})
        measurement_records.append({"name": measurement_name, "tags": tag_records})

    return {
        "base_url": request_context.base_url,
        "bucket": bucket_name,
        "range_start": range_start,
        "auth_mode": request_context.auth_mode,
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


__all__ = [
    "collect_inventory",
    "is_system_tag",
    "measurement_tag_keys",
    "measurement_tag_values",
]
