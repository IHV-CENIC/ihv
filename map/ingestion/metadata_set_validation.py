"""Set-level validation for sorted-media metadata reports."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion.classifier import classify_sorted_media_set
from map.ingestion.grouping_helpers import group_items_by_key, latest_timestamp
from map.ingestion.s3_scanner import SortedMediaSet
from map.ingestion.spatial_route_boundaries import is_route_boundary
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.value_helpers import optional_stripped_text


def build_sorted_set_validation(
    bucket: str,
    files: Sequence[Mapping[str, Any]],
    *,
    sorted_prefix: str,
    set_metadata_by_parent: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate sorted-media set grouping, path metadata, and classification confidence."""

    metadata_by_parent = set_metadata_by_parent or {}
    sets = [
        _validate_sorted_set(
            bucket,
            relative_parent,
            members,
            sorted_prefix=sorted_prefix,
            extracted_metadata=metadata_by_parent.get(relative_parent) or {},
        )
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
    extracted_metadata: Mapping[str, Any],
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
            lambda item: optional_stripped_text(item.get("last_modified")),
        ),
        sample_keys=tuple(str(item["key"]) for item in members[:25]),
    )
    path_metadata = dict(members[0].get("path_metadata") or {})
    classification = classify_sorted_media_set(media_set)
    findings = _sorted_set_findings(
        path_metadata,
        classification.asset_class,
        classification.modality,
        classification.confidence,
        classification.reasons,
        extracted_metadata,
    )
    record = {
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
    if extracted_metadata:
        record["extracted_metadata"] = dict(extracted_metadata)
    return record


def _sorted_set_findings(
    path_metadata: Mapping[str, Any],
    classification_asset_class: str,
    classification_modality: str,
    classification_confidence: str,
    classification_reasons: Sequence[str],
    extracted_metadata: Mapping[str, Any],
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
    findings.extend(
        _classification_discrepancy_findings(
            classification_asset_class,
            classification_modality,
            extracted_metadata,
        )
    )
    split_findings = _split_candidate_findings(extracted_metadata)
    findings.extend(split_findings)
    if not split_findings:
        findings.extend(_spatial_discrepancy_findings(path_metadata, extracted_metadata))
    return findings


def _classification_discrepancy_findings(
    classification_asset_class: str,
    classification_modality: str,
    extracted_metadata: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return findings when metadata-derived classification disagrees with the set label."""

    metadata_classification = extracted_metadata.get("classification")
    if not isinstance(metadata_classification, Mapping):
        return []
    metadata_asset_class = str(metadata_classification.get("asset_class") or "")
    metadata_modality = str(metadata_classification.get("modality") or "")
    metadata_confidence = str(metadata_classification.get("confidence") or "")
    if metadata_confidence == "needs_review":
        return []
    if (
        metadata_asset_class == classification_asset_class
        and metadata_modality == classification_modality
    ):
        return []
    return [
        {
            "category": "classification_discrepancy",
            "priority": "high",
            "message": (
                "metadata-derived classification "
                f"{metadata_asset_class}/{metadata_modality} differs from sorted "
                f"classification {classification_asset_class}/{classification_modality}"
            ),
        }
    ]


def _spatial_discrepancy_findings(
    path_metadata: Mapping[str, Any],
    extracted_metadata: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return findings when GPS block assignment disagrees with the sorted path."""

    path_block = _normalized_block_id(path_metadata.get("block_id"))
    if path_block is None:
        return []
    spatial_assignment = extracted_metadata.get("spatial_assignment")
    if not isinstance(spatial_assignment, Mapping):
        return []
    assigned_block = _normalized_block_id(spatial_assignment.get("block_id"))
    if assigned_block and assigned_block != path_block:
        if is_route_boundary(assigned_block):
            return []
        return [
            {
                "category": "spatial_discrepancy",
                "priority": "high",
                "message": (
                    f"sorted path block {path_block} does not match "
                    f"GPS-assigned block {assigned_block}"
                ),
            }
        ]
    suggested_block = _normalized_block_id(spatial_assignment.get("suggested_block_id"))
    if suggested_block and suggested_block != path_block:
        if is_route_boundary(suggested_block):
            return []
        confidence = str(spatial_assignment.get("assignment_confidence") or "unknown")
        return [
            {
                "category": "spatial_discrepancy",
                "priority": "medium",
                "message": (
                    f"sorted path block {path_block} differs from GPS-suggested "
                    f"block {suggested_block} ({confidence})"
                ),
            }
        ]
    return []


def _split_candidate_findings(
    extracted_metadata: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return findings when ordered GPS evidence looks like splitable block sections."""

    split_candidate = extracted_metadata.get("split_candidate")
    if not isinstance(split_candidate, Mapping) or not split_candidate.get("candidate"):
        return []
    message = str(split_candidate.get("message") or "").strip()
    if not message:
        blocks = split_candidate.get("blocks")
        block_text = (
            ", ".join(str(block) for block in blocks)
            if isinstance(blocks, list)
            else ""
        )
        message = f"ordered GPS evidence is a split-block candidate: {block_text}"
    return [
        {
            "category": "split_candidate",
            "priority": "medium",
            "message": message,
        }
    ]


def _normalized_block_id(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


__all__ = ["build_sorted_set_validation"]
