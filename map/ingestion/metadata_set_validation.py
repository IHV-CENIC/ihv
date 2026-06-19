"""Set-level validation for sorted-media metadata reports."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion.classifier import classify_sorted_media_set
from map.ingestion.grouping_helpers import group_items_by_key, latest_timestamp
from map.ingestion.s3_scanner import SortedMediaSet
from map.ingestion.summary_helpers import sorted_string_counts


def build_sorted_set_validation(
    bucket: str,
    files: Sequence[Mapping[str, Any]],
    *,
    sorted_prefix: str,
) -> dict[str, Any]:
    """Validate sorted-media set grouping, path metadata, and classification confidence."""

    sets = [
        _validate_sorted_set(bucket, relative_parent, members, sorted_prefix=sorted_prefix)
        for relative_parent, members in group_items_by_key(
            files, lambda item: str(item["relative_parent"])
        )
    ]
    review_sets = [item for item in sets if item["status"] == "needs_review"]
    categories = [
        str(finding["category"])
        for item in review_sets
        for finding in item.get("findings", [])
    ]
    priorities = [
        str(finding["priority"])
        for item in review_sets
        for finding in item.get("findings", [])
    ]
    return {
        "set_count": len(sets),
        "ready_set_count": len(sets) - len(review_sets),
        "review_needed_set_count": len(review_sets),
        "by_finding_category": sorted_string_counts(categories),
        "by_priority": sorted_string_counts(priorities),
        "sets": sets,
    }


def _validate_sorted_set(
    bucket: str,
    relative_parent: str,
    members: Sequence[Mapping[str, Any]],
    *,
    sorted_prefix: str,
) -> dict[str, Any]:
    """Build one set-level validation record for the sorted metadata report."""

    members = sorted(members, key=lambda item: str(item["key"]))
    set_prefix = "/".join(
        part for part in (sorted_prefix.strip("/"), relative_parent.strip("/")) if part
    )
    media_set = SortedMediaSet(
        bucket=bucket,
        set_prefix=set_prefix,
        relative_set_path=relative_parent,
        object_count=len(members),
        total_size=sum(int(item["size"]) for item in members),
        latest_modified=latest_timestamp(
            members,
            lambda item: _optional_str(item.get("last_modified")),
        ),
        sample_keys=tuple(str(item["key"]) for item in members[:25]),
    )
    path_metadata = dict(members[0].get("path_metadata") or {})
    classification = classify_sorted_media_set(media_set)
    findings = _sorted_set_findings(
        path_metadata,
        classification.confidence,
        classification.reasons,
    )
    return {
        "relative_set_path": relative_parent,
        "set_prefix": set_prefix,
        "status": "needs_review" if findings else "ready",
        "asset_class": classification.asset_class,
        "modality": classification.modality,
        "classification_confidence": classification.confidence,
        "file_count": len(members),
        "total_size": media_set.total_size,
        "by_role": sorted_string_counts(str(item["role"]) for item in members),
        "path_metadata": path_metadata,
        "findings": findings,
    }


def _sorted_set_findings(
    path_metadata: Mapping[str, Any],
    classification_confidence: str,
    classification_reasons: Sequence[str],
) -> list[dict[str, Any]]:
    """Return review findings for one sorted set."""

    findings = [
        {
            "category": "path_metadata",
            "priority": "high",
            "message": str(note),
        }
        for note in path_metadata.get("review_notes", [])
        if str(note).strip()
    ]
    path_messages = {str(finding["message"]) for finding in findings}
    if classification_confidence == "needs_review":
        messages = [
            str(reason)
            for reason in classification_reasons
            if str(reason).strip() and str(reason) not in path_messages
        ]
        findings.append(
            {
                "category": "classification",
                "priority": "high",
                "message": "; ".join(messages) or "classification needs review",
            }
        )
    return findings


def _optional_str(value: Any) -> str | None:
    """Return a non-empty string or None for set-validation timestamp aggregation."""

    text = str(value).strip() if value is not None else ""
    return text or None


__all__ = ["build_sorted_set_validation"]
