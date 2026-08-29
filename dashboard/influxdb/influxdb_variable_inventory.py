"""Collect redacted InfluxDB measurement tag keys and variable values."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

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


def _measurement_tag_schema_values(
    *,
    request_context: InfluxRequestContext,
    bucket_name: str,
    measurement_name: str,
    range_start: str,
    schema_function: Literal["measurementTagKeys", "measurementTagValues"],
    tag_name: str | None = None,
) -> list[str]:
    """Return one measurement's distinct tag keys or tag values.

    Args:
        request_context: Authenticated request setup for the current probe run.
        bucket_name: Bucket containing the measurement.
        measurement_name: Measurement whose tag schema is inspected.
        range_start: Flux duration or timestamp that bounds the inspection window.
        schema_function: Explicit InfluxDB schema function for keys or values.
        tag_name: Tag key supplied only when requesting its distinct values.

    Returns:
        Sorted distinct tag keys or values observed in the requested window.
    """
    tag_argument = f'  tag: "{tag_name}",\n' if tag_name is not None else ""
    query = f'''
import "influxdata/influxdb/schema"

schema.{schema_function}(
  bucket: "{bucket_name}",
  measurement: "{measurement_name}",
{tag_argument}  start: {range_start},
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
        tags = _measurement_tag_schema_values(
            request_context=request_context,
            bucket_name=bucket_name,
            measurement_name=measurement_name,
            range_start=range_start,
            schema_function="measurementTagKeys",
        )
        tags = [tag_name for tag_name in tags if not is_system_tag(tag_name)]
        tag_records: list[dict[str, Any]] = []
        for tag_name in tags:
            values = _measurement_tag_schema_values(
                request_context=request_context,
                bucket_name=bucket_name,
                measurement_name=measurement_name,
                tag_name=tag_name,
                range_start=range_start,
                schema_function="measurementTagValues",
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
]
