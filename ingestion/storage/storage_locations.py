"""Build storage-location manifests from prepared map-ingestion reports.

The manifest is intentionally non-destructive: it describes where source objects currently
live, where sorted copies are planned, and where derivative products should be written without
moving or uploading files itself.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ingestion.contracts.report_sets import (
    report_relative_set_path,
    report_set_id,
    report_sorted_copy_suffix,
    report_source_bucket,
    skipped_report_set,
)
from ingestion.contracts.sorting_candidates import (
    SORTING_CANDIDATE_NOT_READY_REASON,
    is_ready_sorting_candidate,
    sorting_candidate,
)
from common.values.summary_values import sorted_string_counts
from common.io.json_helpers import load_json_object
from storage.s3.s3_uri import s3_uri
from common.values.text_values import stripped_text as _stripped_text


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
        files = _files(item)
        set_raw_files = _raw_file_locations(item, files)
        raw_files.extend(set_raw_files)
        candidate = sorting_candidate(item)
        destination_prefix = _stripped_text(candidate.get("destination_prefix"))
        if not is_ready_sorting_candidate(item):
            skipped_sets.append(skipped_report_set(item, SORTING_CANDIDATE_NOT_READY_REASON))
            continue
        if not destination_prefix:
            skipped_sets.append(skipped_report_set(item, "missing_destination_prefix"))
            continue
        sorted_locations.extend(
            _sorted_file_locations(
                item,
                files,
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
        ValueError: If the report is not an object.
    """

    report_file = Path(report_path)
    report = load_json_object(report_file)
    return locate_report_storage(report, report_uri=str(report_file))


def _raw_file_locations(
    item: Mapping[str, Any], files: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Return raw source rows from the set's prepared file mappings."""

    set_id = report_set_id(item)
    return [
        {
            "etag": file_item.get("etag"),
            "file_name": _stripped_text(
                file_item.get("file_name") or Path(relative_path).name
            ),
            "key": _stripped_text(file_item.get("key")),
            "location_type": "raw_source",
            "relative_path": relative_path,
            "set_id": set_id,
            "size": file_item.get("size"),
            "uri": _stripped_text(file_item.get("uri")),
        }
        for file_item in files
        for relative_path in [_stripped_text(file_item.get("relative_path"))]
    ]


def _sorted_file_locations(
    item: Mapping[str, Any],
    files: Sequence[Mapping[str, Any]],
    *,
    bucket: str,
    destination_prefix: str,
) -> list[dict[str, Any]]:
    """Return sorted-copy rows from the same file mappings used for raw rows."""

    set_id = report_set_id(item)
    relative_set_path = report_relative_set_path(item)
    return [
        {
            "destination_key": destination_key,
            "destination_uri": s3_uri(bucket, destination_key),
            "etag": file_item.get("etag"),
            "location_type": "sorted_copy",
            "set_id": set_id,
            "source_key": _stripped_text(file_item.get("key")),
            "source_uri": _stripped_text(file_item.get("uri")),
            "status": "planned",
        }
        for file_item in files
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
                "destination_prefix": _stripped_text(item.get("destination_prefix")),
                "destination_uri": _stripped_text(item.get("destination_uri")),
                "job_id": _stripped_text(item.get("job_id")),
                "location_type": "processed_output",
                "product_name": _stripped_text(item.get("product_name")),
                "product_type": _stripped_text(item.get("product_type")),
                "required_tool": _stripped_text(item.get("required_tool")),
                "set_id": report_set_id(item),
                "source_uri": _stripped_text(item.get("source_uri")),
                "status": _stripped_text(item.get("status") or "planned"),
            }
        )
    return locations


def _files(item: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    """Return only mapping-like file entries from one report set."""

    return [file_item for file_item in item.get("files", []) if isinstance(file_item, Mapping)]
