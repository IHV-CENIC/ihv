"""Define sensor export columns and decode native annotated Flux CSV records.

Query selection and catalog enrichment stay with ``sensor_export``. File writers
use the same column order without depending on query or publication lifetimes.
"""

from __future__ import annotations

from collections.abc import Iterator
import json

import pandas as pd


METADATA_COLUMNS = ["slope", "latitude", "longitude", "label", "altitude_asl_m"]


COLUMNS = [
    "timestamp",
    "device_name",
    "sensor_type",
    "block",
    "measurement",
    "value",
    *METADATA_COLUMNS,
    "value_type",
    "source_tags_json",
]


_FLUX_COLUMNS = {
    "",
    "result",
    "table",
    "_start",
    "_stop",
    "_time",
    "_value",
    "_field",
    "_measurement",
}


def native_records(rows: Iterator[list[str]]) -> Iterator[dict[str, object]]:
    """Read native annotations, tags, types, and timestamps without dropping precision.

    Args:
        rows: Parsed Flux CSV rows, including annotations and native headers.

    Yields:
        Timestamp, device, measurement, typed value, value type, and compact tag JSON.

    Raises:
        ValueError: If annotations, headers, record widths, fields, or native values are
            invalid, or the query returns an error table.
    """
    header: list[str] | None = None
    datatypes: list[str] = []
    defaults: list[str] = []
    for row in rows:
        if not row:
            continue
        if row[0] == "#datatype":
            datatypes = row
            defaults = []
            header = None
            continue
        if row[0] == "#default":
            defaults = row
            continue
        if row[0] == "#group":
            continue
        if row[0] == "" and "error" in row and "reference" in row:
            raise ValueError("The sensor query returned an error table.")
        if header is None:
            if not {"_time", "_value", "_field", "_measurement", "device_name"}.issubset(row):
                raise ValueError("The sensor query has no native record header.")
            if not len(row) == len(datatypes) == len(defaults):
                raise ValueError("The sensor query has incomplete native annotations.")
            header = row
            continue
        if len(row) != len(header):
            raise ValueError("The sensor query has an incomplete record.")
        resolved = dict(
            zip(header, [value or defaults[i] for i, value in enumerate(row)], strict=True)
        )
        if resolved["_field"] != "value":
            raise ValueError("The sensor query returned an unexpected field.")
        value_type = datatypes[header.index("_value")]
        raw = resolved["_value"]
        value: object = raw
        if value_type == "double":
            value = float(raw) if raw else None
        elif value_type in {"long", "unsignedLong"}:
            value = int(raw) if raw else None
        elif value_type == "boolean":
            if raw not in {"true", "false", ""}:
                raise ValueError("The sensor query returned an invalid boolean.")
            value = None if not raw else raw == "true"
        elif value_type != "string":
            raise ValueError(f"Unsupported sensor value type: {value_type}")
        tags = {key: value for key, value in resolved.items() if key not in _FLUX_COLUMNS}
        yield {
            "timestamp": pd.Timestamp(resolved["_time"]),
            "device_name": resolved["device_name"],
            "measurement": resolved["_measurement"],
            "value": value,
            "value_type": value_type,
            "source_tags_json": json.dumps(tags, sort_keys=True, separators=(",", ":")),
        }
