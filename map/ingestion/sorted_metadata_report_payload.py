"""Build the final sorted-media metadata report envelope and summary."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from map.ingestion.extractor_output_summary import extractor_output_summary
from scripts.summary_values import sorted_string_counts


def metadata_report_payload(
    bucket: str,
    sorted_prefix: str,
    uri: str,
    files: Sequence[dict[str, Any]],
    set_validation: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the standard sorted metadata report envelope.

    Args:
        bucket: S3 bucket containing the sorted media.
        sorted_prefix: Canonical sorted-media object prefix.
        uri: Complete source URI recorded in the report.
        files: Final per-file metadata records.
        set_validation: Reconciled set records and aggregate validation counts.

    Returns:
        Versioned source, summary, validation, and file sections.
    """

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
    """Aggregate high-level counts across sorted metadata records.

    Args:
        files: Final per-file metadata records.
        set_validation: Reconciled validation counts and set records.

    Returns:
        File, size, role, extension, media, sidecar, extractor, and set-validation summaries.
    """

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
            "by_set_flag": dict(set_validation.get("by_set_flag") or {}),
        },
    }


__all__ = ["metadata_report_payload", "sorted_metadata_summary"]
