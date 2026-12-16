"""Execute annotated-CSV Flux queries for InfluxDB operator inventories."""

from __future__ import annotations

import csv
import io
from typing import Any
from urllib.parse import urlencode

from sensors.influxdb.management.influxdb_auth import (
    InfluxRequestContext,
    organization_query_params,
)
from sensors.transport.http_transport import open_http_response


INFLUXDB_QUERY_PATHS = ("/api/v2/query", "/primary/api/v2/query")


def query_path(config: dict[str, Any]) -> str:
    """Return the configured allowlisted Flux query endpoint.

    Args:
        config: Loaded InfluxDB configuration.

    Returns:
        Configured query path or the standard InfluxDB query endpoint.

    Raises:
        ValueError: If the configured path is not an allowed query endpoint.
    """

    path = config.get("query_path", INFLUXDB_QUERY_PATHS[0])
    if path not in INFLUXDB_QUERY_PATHS:
        raise ValueError(f"Unsupported InfluxDB query path: {path!r}")
    return str(path)


def api_flux_query(
    request_context: InfluxRequestContext,
    query: str,
) -> str:
    """Execute a Flux query and return its annotated CSV response body.

    Args:
        request_context: Authenticated request setup for the current operator run.
        query: Flux source text to submit.

    Returns:
        Annotated CSV response body.

    Raises:
        ValueError: If the request context has no usable organization or query path.
    """

    params = organization_query_params(request_context.config)
    with open_http_response(
        f"{request_context.base_url}{query_path(request_context.config)}?{urlencode(params)}",
        method="POST",
        headers={
            **request_context.headers,
            "Accept": "application/csv",
            "Content-Type": "application/vnd.flux",
        },
        payload=query.encode("utf-8"),
        ssl_context=request_context.ssl_context,
    ) as response:
        return response.read().decode("utf-8")


def measurement_names(
    request_context: InfluxRequestContext,
    *,
    bucket_name: str,
    range_start: str,
) -> list[str]:
    """Return distinct measurement names observed in one bucket.

    Args:
        request_context: Authenticated request setup for the current operator run.
        bucket_name: Bucket to inspect for measurement names.
        range_start: Flux duration or timestamp bounding the inspection window.

    Returns:
        Sorted distinct measurement names observed in the requested window.
    """

    query = f'''
import "influxdata/influxdb/schema"

schema.measurements(bucket: "{bucket_name}", start: {range_start})
'''.strip()
    return parse_annotated_csv_values(api_flux_query(request_context, query), ["_value"])


def parse_annotated_csv_values(payload: str, columns: list[str]) -> list[str]:
    """Extract distinct non-empty values from selected annotated-CSV columns.

    Args:
        payload: Annotated CSV response body.
        columns: Candidate columns checked in priority order for each row.

    Returns:
        Sorted distinct values from the first populated candidate column in each row.
    """

    data_lines = [line for line in payload.splitlines() if line and not line.startswith("#")]
    if not data_lines:
        return []

    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    values: list[str] = []
    for row in reader:
        for column in columns:
            value = row.get(column)
            if value:
                values.append(value)
                break
    return sorted(set(values))


__all__ = [
    "INFLUXDB_QUERY_PATHS",
    "api_flux_query",
    "measurement_names",
    "parse_annotated_csv_values",
    "query_path",
]
