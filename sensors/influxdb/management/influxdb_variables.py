#!/usr/bin/env python3
"""Own complete InfluxDB variable inventories with one authenticated schema window.

Private tag queries bind context, bucket, and range. Flux transport and CSV parsing,
Markdown rendering, authentication, and command output keep their shared owners.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sensors.inventory.inventory_command import (
    add_inventory_config_argument as _add_inventory_config_argument,
)
from sensors.inventory.inventory_command import (
    build_variable_inventory_command as _build_variable_inventory_command,
)
from sensors.influxdb.management.influxdb_auth import (
    INFLUXDB_CREDENTIALS_PATH,
    InfluxRequestContext,
    load_request_context,
)
from sensors.influxdb.management.influxdb_flux import (
    api_flux_query as _api_flux_query,
    measurement_names as _measurement_names,
    parse_annotated_csv_values,
)
from sensors.influxdb.management.influxdb_variable_markdown import (
    render_variables_markdown as _render_variables_markdown,
)


@dataclass(frozen=True)
class _TagSchemaWindow:
    """Keep authenticated tag-schema queries within one bucket and time range.

    Attributes:
        request_context: Shared authenticated request setup for one inventory.
        bucket_name: Bucket inspected by each tag query.
        range_start: Flux duration or timestamp bounding every query.
    """

    request_context: InfluxRequestContext
    bucket_name: str
    range_start: str

    def values(self, measurement_name: str, tag_name: str | None = None) -> list[str]:
        """Read one measurement's tag keys or one tag's distinct values.

        Args:
            measurement_name: Measurement whose tag schema is inspected.
            tag_name: Tag whose values are requested. Omit it to request tag keys.

        Returns:
            Sorted distinct nonempty keys or values parsed from annotated CSV.
        """
        schema_function = "measurementTagKeys" if tag_name is None else "measurementTagValues"
        tag_argument = f'  tag: "{tag_name}",\n' if tag_name is not None else ""
        query = f'''
import "influxdata/influxdb/schema"

schema.{schema_function}(
  bucket: "{self.bucket_name}",
  measurement: "{measurement_name}",
{tag_argument}  start: {self.range_start},
)
'''.strip()
        payload = _api_flux_query(self.request_context, query)
        return parse_annotated_csv_values(payload, ["_value"])


def collect_inventory(config_path: Path, bucket_name: str, range_start: str) -> dict[str, Any]:
    """Collect the redacted InfluxDB variable inventory payload for one bucket.

    Args:
        config_path: Path to the InfluxDB credentials configuration.
        bucket_name: Bucket to inspect for measurements and tag values.
        range_start: Flux duration or timestamp that bounds the inspection window.

    Returns:
        Redacted measurement, tag-key, and tag-value inventory for the requested bucket.

    Raises:
        OSError: If configuration reads or Flux requests fail.
        ValueError: If configuration or query request settings are invalid.
    """
    window = _TagSchemaWindow(load_request_context(config_path), bucket_name, range_start)
    measurement_list = _measurement_names(
        window.request_context,
        bucket_name=window.bucket_name,
        range_start=window.range_start,
    )

    tag_usage: dict[str, set[str]] = defaultdict(set)
    tag_values_by_name: dict[str, set[str]] = defaultdict(set)
    measurement_records: list[dict[str, Any]] = []
    for measurement_name in measurement_list:
        tags = [
            tag_name
            for tag_name in window.values(measurement_name)
            if not tag_name.startswith("_")
        ]
        tag_records: list[dict[str, Any]] = []
        for tag_name in tags:
            values = window.values(measurement_name, tag_name)
            tag_usage[tag_name].add(measurement_name)
            tag_values_by_name[tag_name].update(values)
            tag_records.append({"name": tag_name, "values": values})
        measurement_records.append({"name": measurement_name, "tags": tag_records})

    return {
        "base_url": window.request_context.base_url,
        "bucket": bucket_name,
        "range_start": range_start,
        "auth_mode": window.request_context.auth_mode,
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


_parser = argparse.ArgumentParser()
_add_inventory_config_argument(
    _parser,
    default=INFLUXDB_CREDENTIALS_PATH,
)
_parser.add_argument("--bucket", default="ihv")
_parser.add_argument("--range-start", default="-365d")
main = _build_variable_inventory_command(
    _parser,
    lambda args: collect_inventory(args.config, args.bucket, args.range_start),
    lambda inventory: _render_variables_markdown(inventory),
    failure_label="InfluxDB variable probe",
)


__all__ = ["collect_inventory", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
