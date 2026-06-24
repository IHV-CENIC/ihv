"""Link parsed I360 capture metadata to the checked-in embedded field catalog."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from map.ingestion.value_helpers import stripped_text

DEFAULT_I360_EMBEDDED_CATALOG_SOURCE = "metadata/I360_EMBEDDED.csv"
DEFAULT_I360_EMBEDDED_CATALOG_PATH = (
    Path(__file__).resolve().parents[2] / DEFAULT_I360_EMBEDDED_CATALOG_SOURCE
)
I360_SOURCES = frozenset({"i360", "insta360"})
GPS_TELEMETRY_CATEGORY = "GPS telemetry"


def i360_embedded_metadata_reference(
    source: str,
    embedded_gps_summary: Mapping[str, Any],
    *,
    catalog_path: Path = DEFAULT_I360_EMBEDDED_CATALOG_PATH,
) -> dict[str, Any] | None:
    """Return a catalog reference for parsed I360 embedded GPS metadata."""

    if source.lower() not in I360_SOURCES:
        return None
    point_count = _int_value(embedded_gps_summary.get("point_count"))
    if point_count <= 0:
        return None
    records = _catalog_records(catalog_path, category=GPS_TELEMETRY_CATEGORY)
    if not records:
        return None
    return {
        "source_csv": DEFAULT_I360_EMBEDDED_CATALOG_SOURCE,
        "matched_category": GPS_TELEMETRY_CATEGORY,
        "match_reason": "embedded GPS points parsed from I360 media",
        "point_count": point_count,
        "record_count": len(records),
        "records": records,
    }


def _catalog_records(path: Path, *, category: str) -> list[dict[str, str]]:
    """Load compact field references from the embedded metadata catalog."""

    try:
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter="|"))
    except OSError:
        return []
    return [
        _record_reference(row)
        for row in rows
        if stripped_text(row.get("category")) == category
    ]


def _record_reference(row: Mapping[str, Any]) -> dict[str, str]:
    """Return the stable row fields useful to report and catalog consumers."""

    return {
        "field_name": stripped_text(row.get("field_name")),
        "category": stripped_text(row.get("category")),
        "scope": stripped_text(row.get("scope")),
        "primary_group": stripped_text(row.get("primary_group")),
    }


def _int_value(value: Any) -> int:
    """Coerce a report count value to an integer."""

    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0
