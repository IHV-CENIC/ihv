"""Build policy-driven review findings for sorted-media validation sets.

This module compares sorted paths with classifier, split-candidate, spatial, and cross-set
relation evidence. Set grouping and report-summary assembly stay in
:mod:`ingestion.sorting.set_validation.records`.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass
from typing import Any as _Any, Mapping as _Mapping, Sequence as _Sequence

from ingestion.sorting.sorted_combination_lineage import (
    TRACKED_COMBINATION as _TRACKED_COMBINATION,
    combination_tracking_classification as _combination_tracking_classification,
)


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


def build_sorted_relation_findings(
    extracted_metadata: _Mapping[str, _Any],
) -> list[dict[str, str]]:
    """Return review findings implied by cross-set relation annotations.

    Args:
        extracted_metadata: Spatially and lineage-annotated evidence for one sorted set.

    Returns:
        Pending combination and mixed combination/split findings in policy order.
    """

    findings: list[dict[str, str]] = []
    combinations = extracted_metadata.get("combination_candidates")
    pending_combinations = [
        item
        for item in combinations or []
        if isinstance(item, _Mapping)
        and _combination_tracking_classification(item) != _TRACKED_COMBINATION
    ]
    if pending_combinations:
        blocks = sorted(
            {
                str(item.get("block_id") or "")
                for item in pending_combinations
                if str(item.get("block_id") or "")
            }
        )
        findings.append(
            {
                "category": "combination_candidate",
                "priority": "medium",
                "message": (
                    "time-adjacent set footprints jointly cover block(s): " + ", ".join(blocks)
                ),
            }
        )
    route_continuations = extracted_metadata.get("route_continuation_candidates")
    pending_route_continuations = [
        item
        for item in route_continuations or []
        if isinstance(item, _Mapping) and item.get("candidate")
    ]
    if pending_route_continuations:
        route_ids = sorted(
            {
                str(item.get("route_boundary_id") or "")
                for item in pending_route_continuations
                if str(item.get("route_boundary_id") or "")
            }
        )
        findings.append(
            {
                "category": "route_continuation_candidate",
                "priority": "medium",
                "message": (
                    "time-adjacent sets have compatible route and altitude evidence: "
                    + ", ".join(route_ids)
                ),
            }
        )
    mixed = extracted_metadata.get("mixed_combination_split_candidates")
    if isinstance(mixed, list) and mixed:
        findings.append(
            {
                "category": "split_candidate",
                "priority": "medium",
                "message": (
                    "set contributes to a time-adjacent combination while also covering "
                    "another block"
                ),
            }
        )
    return findings


def _classification_discrepancy_findings(
    context: SortedSetFindingContext,
) -> list[dict[str, _Any]]:
    """Return findings when metadata-derived classification disagrees with the set label.

    Args:
        context: Sorted path, classifier, and extracted classification evidence.

    Returns:
        One high-priority discrepancy finding, or an empty list when classifications agree.
    """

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
    """Return findings when GPS block assignment disagrees with the sorted path.

    Args:
        path_metadata: Parsed sorted-path metadata containing its field block.
        extracted_metadata: Extracted spatial assignment and confidence evidence.

    Returns:
        One high- or medium-priority spatial finding, or an empty list when blocks agree.
    """

    path_route = _normalized_block_id(path_metadata.get("route_boundary_id"))
    if path_route:
        assignment = extracted_metadata.get("spatial_assignment") or {}
        suggested = _normalized_block_id(
            assignment.get("route_boundary_id")
            or assignment.get("suggested_route_boundary_id")
        )
        if suggested and suggested != path_route:
            return [
                {
                    "category": "spatial_discrepancy",
                    "priority": "medium",
                    "message": (
                        f"sorted path route {path_route} differs from GPS route {suggested}"
                    ),
                }
            ]
        return []
    path_block = _normalized_block_id(path_metadata.get("block_id"))
    if path_block is None:
        return []
    spatial_assignment = extracted_metadata.get("spatial_assignment")
    if not isinstance(spatial_assignment, _Mapping):
        return []
    assigned_block = _normalized_block_id(spatial_assignment.get("block_id"))
    if assigned_block and assigned_block != path_block:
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
    """Return findings when ordered GPS evidence looks like splitable block sections.

    Args:
        extracted_metadata: Extracted evidence containing an optional split candidate.

    Returns:
        One medium-priority split finding, or an empty list for inactive evidence.
    """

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
    """Return non-empty block IDs as normalized text.

    Args:
        value: Candidate block identifier.

    Returns:
        Stripped identifier text, or ``None`` when blank.
    """

    text = str(value or "").strip()
    return text or None


__all__ = [
    "SortedSetFindingContext",
    "build_sorted_relation_findings",
    "build_sorted_set_findings",
]
