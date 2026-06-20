"""Build storage-location manifests from prepared map-ingestion reports.

The manifest is intentionally non-destructive: it describes where source objects currently
live, where sorted copies are planned, and where derivative products should be written without
moving or uploading files itself.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from map.ingestion.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_sorted_copy_suffix,
    report_source_bucket,
    skipped_report_set,
)
from map.ingestion.s3_paths import s3_uri
from map.ingestion.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    is_ready_sorting_candidate,
    sorting_candidate,
)
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import stripped_text
from scripts.json_helpers import write_json


def locate_report_storage(
    report: Mapping[str, Any],
    *,
    report_uri: str | None = None,
) -> dict[str, Any]:
    """Locate raw, sorted, and processed paths described by one ingestion report.

    Args:
        report: Prepared ingestion report containing source bucket, set, sorting candidate, and
            derivative job sections.
        report_uri: Optional report path or URI to include in the output for traceability.

    Returns:
        Storage-location manifest with summary counts, raw source files, planned sorted-copy
        destinations, derivative output locations, and skipped set reasons.

    Examples:
        >>> manifest = locate_report_storage({"source": {"bucket": "ihv-cenic"}, "sets": []})
        >>> manifest["summary"]["raw_file_count"]
        0
    """

    bucket = report_source_bucket(report)
    raw_files: list[dict[str, Any]] = []
    sorted_locations: list[dict[str, Any]] = []
    skipped_sets: list[dict[str, Any]] = []
    for item in report.get("sets", []):
        set_raw_files = _raw_file_locations(item)
        raw_files.extend(set_raw_files)
        candidate = sorting_candidate(item)
        destination_prefix = stripped_text(candidate.get("destination_prefix"))
        if not is_ready_sorting_candidate(item):
            skipped_sets.append(skipped_report_set(item, SORTING_CANDIDATE_NOT_READY_REASON))
            continue
        if not destination_prefix:
            skipped_sets.append(skipped_report_set(item, "missing_destination_prefix"))
            continue
        sorted_locations.extend(
            _sorted_file_locations(
                item,
                bucket=bucket,
                destination_prefix=destination_prefix,
            )
        )

    processed_locations = _processed_locations(report.get("derivative_jobs", []))
    return {
        "schema_version": 1,
        "source_report": report_uri,
        "summary": {
            "raw_file_count": len(raw_files),
            "set_count": len(list(report.get("sets", []))),
            "skipped_set_count": len(skipped_sets),
            "sorted_location_count": len(sorted_locations),
            "processed_location_count": len(processed_locations),
            "by_skip_reason": sorted_string_counts(item["reason"] for item in skipped_sets),
            "by_processed_product_type": sorted_string_counts(
                item["product_type"] for item in processed_locations
            ),
        },
        "raw_files": raw_files,
        "sorted_locations": sorted_locations,
        "processed_locations": processed_locations,
        "skipped_sets": skipped_sets,
    }


def build_storage_location_report(report_path: str | Path) -> dict[str, Any]:
    """Load a prepared ingestion report and return its storage-location manifest.

    Args:
        report_path: JSON report produced by the map-ingestion derivative planning stage.

    Returns:
        Storage-location manifest generated from the loaded report.

    Raises:
        OSError: If the report cannot be read.
        json.JSONDecodeError: If the report is not valid JSON.
    """

    report_file = Path(report_path)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    return locate_report_storage(report, report_uri=str(report_file))


def write_storage_location_report(
    report_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Write a storage-location manifest for a prepared ingestion report.

    Args:
        report_path: JSON report produced by the map-ingestion derivative planning stage.
        output_path: Destination file for the generated manifest.

    Returns:
        Path to the written manifest.

    Raises:
        OSError: If the input report cannot be read or the output cannot be written.
        json.JSONDecodeError: If the input report is not valid JSON.
    """

    output = Path(output_path)
    located = build_storage_location_report(report_path)
    write_json(output, located, create_parents=True, sort_keys=True)
    return output


def _raw_file_locations(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return raw source-file location rows for one prepared set."""

    set_id = report_set_id(item)
    return [
        {
            "etag": file_item.get("etag"),
            "file_name": stripped_text(file_item.get("file_name") or Path(relative_path).name),
            "key": stripped_text(file_item.get("key")),
            "location_type": "raw_source",
            "relative_path": relative_path,
            "set_id": set_id,
            "size": file_item.get("size"),
            "uri": stripped_text(file_item.get("uri")),
        }
        for file_item in _files(item)
        for relative_path in [stripped_text(file_item.get("relative_path"))]
    ]


def _sorted_file_locations(
    item: Mapping[str, Any],
    *,
    bucket: str,
    destination_prefix: str,
) -> list[dict[str, Any]]:
    """Return planned sorted-copy rows for one ready sorting candidate."""

    set_id = report_set_id(item)
    relative_set_path = report_relative_set_path(item)
    return [
        {
            "destination_key": destination_key,
            "destination_uri": s3_uri(bucket, destination_key),
            "etag": file_item.get("etag"),
            "location_type": "sorted_copy",
            "set_id": set_id,
            "source_key": stripped_text(file_item.get("key")),
            "source_uri": stripped_text(file_item.get("uri")),
            "status": "planned",
        }
        for file_item in _files(item)
        for destination_key in [
            f"{destination_prefix}{report_sorted_copy_suffix(relative_set_path, file_item)}"
        ]
    ]


def _processed_locations(value: Any) -> list[dict[str, Any]]:
    """Return derivative product output rows from the report's job section."""

    locations: list[dict[str, Any]] = []
    for item in value or []:
        if not isinstance(item, Mapping):
            continue
        locations.append(
            {
                "destination_prefix": stripped_text(item.get("destination_prefix")),
                "destination_uri": stripped_text(item.get("destination_uri")),
                "job_id": stripped_text(item.get("job_id")),
                "location_type": "processed_output",
                "product_name": stripped_text(item.get("product_name")),
                "product_type": stripped_text(item.get("product_type")),
                "required_tool": stripped_text(item.get("required_tool")),
                "set_id": report_set_id(item),
                "source_uri": stripped_text(item.get("source_uri")),
                "status": stripped_text(item.get("status") or "planned"),
            }
        )
    return locations


def _files(item: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    """Return only mapping-like file entries from one report set."""

    return [file_item for file_item in item.get("files", []) if isinstance(file_item, Mapping)]
