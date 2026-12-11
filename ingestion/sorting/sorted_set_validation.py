"""Assemble grouped sorted-media validation records for metadata reports.

This module owns grouping, classification, and validation summaries. Finding policy lives in
:mod:`ingestion.sorting.sorted_set_validation_findings`.
"""

from __future__ import annotations

from typing import Any as _Any, Mapping as _Mapping, Sequence as _Sequence

from ingestion.intake.classifier import classify_sorted_media_set as _classify_sorted_media_set
from ingestion.storage.object_grouping import (
    group_items_by_key as _group_items_by_key,
    latest_timestamp as _latest_timestamp,
)
from ingestion.sorting.sorted_set_validation_findings import (
    SortedSetFindingContext as _SortedSetFindingContext,
    build_sorted_set_findings as _build_sorted_set_findings,
)
from ingestion.sorting.set_quality_flags import (
    quality_fields_for_set as _quality_fields_for_set,
)
from ingestion.sorting.sorted_set_contamination import (
    sorted_set_contamination_findings as _sorted_set_contamination_findings,
)
from ingestion.contracts.sorted_media_scan_contracts import SortedMediaSet as _SortedMediaSet
from common.values.summary_values import sorted_string_counts as _sorted_string_counts
from common.values.text_values import optional_stripped_text as _optional_stripped_text


def build_sorted_set_validation(
    bucket: str,
    files: _Sequence[_Mapping[str, _Any]],
    *,
    sorted_prefix: str,
    set_metadata_by_parent: _Mapping[str, _Mapping[str, _Any]] | None = None,
) -> dict[str, _Any]:
    """Validate sorted-media set grouping, path metadata, and classification confidence.

    Args:
        bucket: S3 bucket containing the sorted-media objects.
        files: File records enriched with relative-parent and path metadata fields.
        sorted_prefix: Prefix beneath which the sorted-media files were listed.
        set_metadata_by_parent: Optional extracted evidence keyed by relative set path.

    Returns:
        Set records and summary counts partitioned by review findings and priority.
        The shared counter converts values to strings and sorts the count keys.
    """

    metadata_by_parent = set_metadata_by_parent or {}
    sets = [
        _validate_sorted_set(
            bucket,
            relative_parent,
            members,
            sorted_prefix=sorted_prefix,
            extracted_metadata=metadata_by_parent.get(relative_parent) or {},
        )
        for relative_parent, members in _group_items_by_key(
            files, lambda item: str(item["relative_parent"])
        )
    ]
    review_sets = [item for item in sets if item["status"] == "needs_review"]
    return {
        "set_count": len(sets),
        "ready_set_count": len(sets) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": _sorted_string_counts(
            finding["category"] for item in review_sets for finding in item.get("findings", [])
        ),
        "by_priority": _sorted_string_counts(
            finding["priority"] for item in review_sets for finding in item.get("findings", [])
        ),
        "by_set_flag": _sorted_string_counts(
            flag for item in sets for flag in item.get("set_flags") or []
        ),
        "sets": sets,
    }


def _validate_sorted_set(
    bucket: str,
    relative_parent: str,
    members: _Sequence[_Mapping[str, _Any]],
    *,
    sorted_prefix: str,
    extracted_metadata: _Mapping[str, _Any],
) -> dict[str, _Any]:
    """Build one set-level validation record for the sorted metadata report."""

    members = sorted(members, key=lambda item: str(item["key"]))
    set_prefix = "/".join(
        part for part in (sorted_prefix.strip("/"), relative_parent.strip("/")) if part
    )
    media_set = _SortedMediaSet(
        bucket=bucket,
        set_prefix=set_prefix,
        relative_set_path=relative_parent,
        object_count=len(members),
        total_size=sum(int(item["size"]) for item in members),
        latest_modified=_latest_timestamp(
            members,
            lambda item: _optional_stripped_text(item.get("last_modified")),
        ),
        sample_keys=tuple(str(item["key"]) for item in members[:25]),
    )
    path_metadata = dict(members[0].get("path_metadata") or {})
    classification = _classify_sorted_media_set(media_set)
    findings = _build_sorted_set_findings(
        _SortedSetFindingContext(
            path_metadata=path_metadata,
            asset_class=classification.asset_class,
            modality=classification.modality,
            classification_confidence=classification.confidence,
            classification_reasons=classification.reasons,
            extracted_metadata=extracted_metadata,
        )
    )
    findings.extend(_sorted_set_contamination_findings(relative_parent, members))
    record = {
        "relative_set_path": relative_parent,
        "set_prefix": set_prefix,
        "status": "needs_review" if findings else "ready",
        "asset_class": classification.asset_class,
        "modality": classification.modality,
        "classification_confidence": classification.confidence,
        "file_count": len(members),
        "total_size": media_set.total_size,
        "by_role": _sorted_string_counts(item["role"] for item in members),
        "path_metadata": path_metadata,
        "findings": findings,
    }
    if extracted_metadata:
        record["extracted_metadata"] = dict(extracted_metadata)
    record.update(_quality_fields_for_set(record, files=members))
    return record


__all__ = ["build_sorted_set_validation"]
