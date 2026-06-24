"""Merge and envelope helpers for sorted-media metadata reports."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from map.ingestion.extractor_outputs import extractor_output_summary
from map.ingestion.summary_helpers import sorted_string_counts


def merge_sorted_metadata_report_payloads(
    reports: Iterable[Mapping[str, Any]],
    *,
    bucket: str,
    sorted_prefix: str,
    uri: str,
) -> dict[str, Any]:
    """Merge per-set sorted metadata reports into the standard report envelope."""

    files = _unique_records_by_string_key(
        (
            dict(file_record)
            for report in reports
            for file_record in report.get("files", [])
            if isinstance(file_record, Mapping)
        ),
        "key",
    )
    set_records = _unique_records_by_string_key(
        (
            dict(set_record)
            for report in reports
            for set_record in dict(report.get("set_validation") or {}).get("sets", [])
            if isinstance(set_record, Mapping)
        ),
        "relative_set_path",
    )
    set_validation = _merged_set_validation(set_records)
    return metadata_report_payload(
        bucket,
        sorted_prefix,
        uri,
        files,
        set_validation,
    )


def metadata_report_payload(
    bucket: str,
    sorted_prefix: str,
    uri: str,
    files: Sequence[dict[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the standard sorted metadata report envelope."""

    return {
        "schema_version": 1,
        "source": {
            "bucket": bucket,
            "prefix": sorted_prefix,
            "uri": uri,
        },
        "summary": sorted_metadata_summary(files, set_validation),
        "set_validation": set_validation,
        "files": files,
    }


def sorted_metadata_summary(
    files: Sequence[Mapping[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Aggregate high-level counts across per-file sorted metadata records."""

    sidecar_link_count = sum(len(item.get("sidecar_keys", [])) for item in files)
    return {
        "file_count": len(files),
        "total_size": sum(int(item["size"]) for item in files),
        "by_role": sorted_string_counts(item["role"] for item in files),
        "by_extension": sorted_string_counts(item["extension"] for item in files),
        "by_media_kind": sorted_string_counts(item["media_kind"] for item in files),
        "media_sidecar_link_count": sidecar_link_count,
        "extractor_outputs": extractor_output_summary(files),
        "set_validation": {
            "set_count": int(set_validation.get("set_count", 0)),
            "ready_set_count": int(set_validation.get("ready_set_count", 0)),
            "review_needed_set_count": int(set_validation.get("review_needed_set_count", 0)),
            "by_finding_category": dict(set_validation.get("by_finding_category") or {}),
            "by_priority": dict(set_validation.get("by_priority") or {}),
        },
    }


def _unique_records_by_string_key(
    records: Iterable[Mapping[str, Any]],
    key_name: str,
) -> list[dict[str, Any]]:
    """Return records de-duplicated by a stable string key."""

    by_key: dict[str, dict[str, Any]] = {}
    missing_key: list[dict[str, Any]] = []
    for record in records:
        item = dict(record)
        key = str(item.get(key_name) or "")
        if not key:
            missing_key.append(item)
            continue
        by_key.setdefault(key, item)
    return (
        sorted(by_key.values(), key=lambda item: str(item.get(key_name) or ""))
        + missing_key
    )


def _merged_set_validation(
    set_records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-set validation records from partial reports."""

    review_sets = [item for item in set_records if item.get("status") == "needs_review"]
    categories = [
        str(finding["category"])
        for item in review_sets
        for finding in item.get("findings", [])
        if isinstance(finding, Mapping) and finding.get("category")
    ]
    priorities = [
        str(finding["priority"])
        for item in review_sets
        for finding in item.get("findings", [])
        if isinstance(finding, Mapping) and finding.get("priority")
    ]
    return {
        "set_count": len(set_records),
        "ready_set_count": len(set_records) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": sorted_string_counts(categories),
        "by_priority": sorted_string_counts(priorities),
        "sets": [dict(item) for item in set_records],
    }


__all__ = [
    "merge_sorted_metadata_report_payloads",
    "metadata_report_payload",
    "sorted_metadata_summary",
]
