"""Build section payloads for split-candidate review records.

The report-level split detector decides whether ordered GPS evidence is a
candidate for operator-approved block splitting. This module owns the lower
level payload construction for contiguous block sections, shared home-point
context, media summaries, and revisit counting.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from map.ingestion.split_candidate_evidence import CaptureGroup
from map.ingestion.summary_helpers import sorted_string_counts


@dataclass(frozen=True)
class SplitCandidatePoint:
    """One GPS evidence point matched to a split-candidate block.

    Attributes:
        block_id: Field block or route-boundary label selected for the point.
        evidence_index: Position in the ordered GPS evidence sequence.
        relative_path: Source media or sidecar path for report context.
        source: Evidence source label such as ``sidecar_gps`` or
            ``embedded_gps``.
    """

    block_id: str
    evidence_index: int
    relative_path: str
    source: str


def block_sections(
    matched_points: Sequence[SplitCandidatePoint],
    total_point_count: int,
    capture_groups: Mapping[int, CaptureGroup],
) -> list[dict[str, Any]]:
    """Return contiguous block-section payloads for ordered GPS evidence.

    Args:
        matched_points: Ordered split-candidate points after context outliers
            and route boundaries have been removed.
        total_point_count: Total ordered GPS evidence count used for section
            percentage calculations.
        capture_groups: Optional capture metadata keyed by evidence index.

    Returns:
        Serialized section dictionaries in evidence order.
    """

    sections: list[dict[str, Any]] = []
    current_block: str | None = None
    current_points: list[SplitCandidatePoint] = []
    for item in matched_points:
        if current_block is None or item.block_id == current_block:
            current_block = item.block_id
            current_points.append(item)
            continue
        sections.append(
            _section_payload(
                current_block,
                current_points,
                total_point_count,
                capture_groups,
            )
        )
        current_block = item.block_id
        current_points = [item]
    if current_block is not None and current_points:
        sections.append(
            _section_payload(
                current_block,
                current_points,
                total_point_count,
                capture_groups,
            )
        )
    return sections


def shared_context_payload(
    points: Sequence[SplitCandidatePoint],
    capture_groups: Mapping[int, CaptureGroup],
) -> dict[str, Any]:
    """Return media and block-count context duplicated across split sections.

    Args:
        points: Ordered context points that were excluded from the actual split
            sections, such as tiny home-point runs.
        capture_groups: Optional capture metadata keyed by evidence index.

    Returns:
        Serialized context payload with media summary fields, block counts, and
        point count.
    """

    payload = _media_summary(points, capture_groups)
    payload["block_counts"] = dict(sorted(Counter(item.block_id for item in points).items()))
    payload["point_count"] = len(points)
    return payload


def revisited_point_count(sections: Sequence[Mapping[str, Any]]) -> int:
    """Return the number of points in sections for blocks already seen earlier."""

    seen_blocks: set[str] = set()
    revisited = 0
    for section in sections:
        block_id = str(section.get("block_id") or "")
        point_count = _positive_int(section.get("point_count"))
        if block_id in seen_blocks:
            revisited += point_count
        else:
            seen_blocks.add(block_id)
    return revisited


def _section_payload(
    block_id: str,
    points: Sequence[SplitCandidatePoint],
    total_point_count: int,
    capture_groups: Mapping[int, CaptureGroup],
) -> dict[str, Any]:
    """Return one serialized section payload for a contiguous block run."""

    media = _media_summary(points, capture_groups)
    payload = {
        "block_id": block_id,
        "end_index": points[-1].evidence_index,
        "percent": _percent(len(points), total_point_count),
        "point_count": len(points),
        "relative_paths": sorted(
            {item.relative_path for item in points if item.relative_path}
        ),
        "source_counts": sorted_string_counts(item.source for item in points),
        "start_index": points[0].evidence_index,
    }
    payload.update(media)
    return payload


def _media_summary(
    points: Sequence[SplitCandidatePoint],
    capture_groups: Mapping[int, CaptureGroup],
) -> dict[str, Any]:
    """Return media-file summary fields for the points' capture groups."""

    groups = [
        capture_groups[item.evidence_index]
        for item in points
        if item.evidence_index in capture_groups
    ]
    if not groups:
        return {
            "end_file": "",
            "end_timestamp": "",
            "media_file_count": 0,
            "primary_media_file_count": 0,
            "start_file": "",
            "start_timestamp": "",
        }
    return {
        "end_file": groups[-1].primary_relative_path,
        "end_timestamp": groups[-1].primary_timestamp,
        "media_file_count": sum(item.media_file_count for item in groups),
        "primary_media_file_count": len(groups),
        "start_file": groups[0].primary_relative_path,
        "start_timestamp": groups[0].primary_timestamp,
    }


def _positive_int(value: Any) -> int:
    """Return a positive integer from a payload value, or zero."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def _percent(count: int, total: int) -> float:
    """Return a one-decimal percentage, guarding empty totals."""

    if total <= 0:
        return 0.0
    return round(count / total * 100, 1)


__all__ = [
    "SplitCandidatePoint",
    "block_sections",
    "revisited_point_count",
    "shared_context_payload",
]
