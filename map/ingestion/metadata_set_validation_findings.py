"""Build policy-driven review findings for sorted-media validation sets.

This module compares sorted paths with classifier, split-candidate, and spatial evidence. Set
grouping and report-summary assembly stay in :mod:`map.ingestion.metadata_set_validation`.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from typing import Any as _Any, Mapping as _Mapping, Sequence as _Sequence

from map.ingestion.spatial_route_boundaries import is_route_boundary as _is_route_boundary


@_dataclass(frozen=True)
class SortedSetFindingContext:
    """Evidence required to derive review findings for one sorted-media set.

    Attributes:
        path_metadata: Parsed block, capture, source, and review-note path fields.
        asset_class: Classifier asset-class result for the set.
        modality: Classifier media-modality result for the set.
        classification_confidence: Confidence assigned to the classifier result.
        classification_reasons: Classifier explanations when confidence requires review.
        extracted_metadata: Sidecar, embedded-GPS, spatial, and split-candidate evidence.
    """

    path_metadata: _Mapping[str, _Any]
    asset_class: str
    modality: str
    classification_confidence: str
    classification_reasons: _Sequence[str]
    extracted_metadata: _Mapping[str, _Any]


def build_sorted_set_findings(
    context: SortedSetFindingContext,
) -> list[dict[str, _Any]]:
    """Return ordered review findings for a classified sorted-media set.

    Args:
        context: Path, classifier, and extracted evidence for one sorted-media set.

    Returns:
        Findings in path, classification, split, then spatial-policy order. A split candidate
        suppresses the ordinary spatial move finding because it needs a different review flow.
    """

    findings = [
        {
            "category": "path_metadata",
            "priority": "high",
            "message": str(note),
        }
        for note in context.path_metadata.get("review_notes", [])
        if str(note).strip()
    ]
    path_messages = {str(finding["message"]) for finding in findings}
    if context.classification_confidence == "needs_review":
        messages = [
            str(reason)
            for reason in context.classification_reasons
            if str(reason).strip() and str(reason) not in path_messages
        ]
        findings.append(
            {
                "category": "classification",
                "priority": "high",
                "message": "; ".join(messages) or "classification needs review",
            }
        )
    findings.extend(_classification_discrepancy_findings(context))
    split_findings = _split_candidate_findings(context.extracted_metadata)
    findings.extend(split_findings)
    if not split_findings:
        findings.extend(
            _spatial_discrepancy_findings(
                context.path_metadata,
                context.extracted_metadata,
            )
        )
    return findings


def _classification_discrepancy_findings(
    context: SortedSetFindingContext,
) -> list[dict[str, _Any]]:
    """Return findings when metadata-derived classification disagrees with the set label."""

    metadata_classification = context.extracted_metadata.get("classification")
    if not isinstance(metadata_classification, _Mapping):
        return []
    metadata_asset_class = str(metadata_classification.get("asset_class") or "")
    metadata_modality = str(metadata_classification.get("modality") or "")
    metadata_confidence = str(metadata_classification.get("confidence") or "")
    if metadata_confidence == "needs_review":
        return []
    if metadata_asset_class == context.asset_class and metadata_modality == context.modality:
        return []
    return [
        {
            "category": "classification_discrepancy",
            "priority": "high",
            "message": (
                "metadata-derived classification "
                f"{metadata_asset_class}/{metadata_modality} differs from sorted "
                f"classification {context.asset_class}/{context.modality}"
            ),
        }
    ]


def _spatial_discrepancy_findings(
    path_metadata: _Mapping[str, _Any],
    extracted_metadata: _Mapping[str, _Any],
) -> list[dict[str, _Any]]:
    """Return findings when GPS block assignment disagrees with the sorted path."""

    path_block = _normalized_block_id(path_metadata.get("block_id"))
    if path_block is None:
        return []
    spatial_assignment = extracted_metadata.get("spatial_assignment")
    if not isinstance(spatial_assignment, _Mapping):
        return []
    assigned_block = _normalized_block_id(spatial_assignment.get("block_id"))
    if assigned_block and assigned_block != path_block:
        if _is_route_boundary(assigned_block):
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
        if _is_route_boundary(suggested_block):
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
    extracted_metadata: _Mapping[str, _Any],
) -> list[dict[str, _Any]]:
    """Return findings when ordered GPS evidence looks like splitable block sections."""

    split_candidate = extracted_metadata.get("split_candidate")
    if not isinstance(split_candidate, _Mapping) or not split_candidate.get("candidate"):
        return []
    message = str(split_candidate.get("message") or "").strip()
    if not message:
        blocks = split_candidate.get("blocks")
        block_text = (
            ", ".join(str(block) for block in blocks) if isinstance(blocks, list) else ""
        )
        message = f"ordered GPS evidence is a split-block candidate: {block_text}"
    return [
        {
            "category": "split_candidate",
            "priority": "medium",
            "message": message,
        }
    ]


def _normalized_block_id(value: _Any) -> str | None:
    """Return non-empty block IDs as normalized text."""

    text = str(value or "").strip()
    return text or None


__all__ = ["SortedSetFindingContext", "build_sorted_set_findings"]
