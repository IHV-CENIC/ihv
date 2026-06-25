"""Report-level split-candidate detection for multi-block GPS sets."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from scripts.ihv_sorter.kml_blocks import build_block_bounds, blocks_for_point

from map.ingestion.split_candidate_evidence import (
    CaptureGroup,
    capture_groups_by_evidence_index,
    ordered_gps_evidence,
)
from map.ingestion.spatial_best_fit import is_route_boundary, preferred_point_boundary
from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.summary_helpers import sorted_string_counts

DEFAULT_MAX_SPLIT_OVERLAP_RATIO = 0.25
DEFAULT_MIN_BLOCK_POINT_COUNT = 2
DEFAULT_CONTEXT_OUTLIER_RATIO = 0.02
DEFAULT_CONTEXT_OUTLIER_MIN_POINTS = 3
HOME_POINT_CONTEXT_BLOCKS = frozenset({"H2", "H4", "I"})


def build_split_candidate(
    files: Sequence[Mapping[str, Any]],
    *,
    block_polygons: BlockPolygons | None,
    spatial_assignment: Mapping[str, Any] | None,
    max_overlap_ratio: float = DEFAULT_MAX_SPLIT_OVERLAP_RATIO,
    min_block_point_count: int = DEFAULT_MIN_BLOCK_POINT_COUNT,
    context_outlier_ratio: float = DEFAULT_CONTEXT_OUTLIER_RATIO,
    context_outlier_min_points: int = DEFAULT_CONTEXT_OUTLIER_MIN_POINTS,
) -> dict[str, Any] | None:
    """Detect whether a mixed-block GPS set looks like splitable route sections.

    The detector is intentionally report-level only. It explains when ordered GPS evidence
    looks like contiguous sections that an operator may approve via the existing split-block
    review path; it does not change copy/delete behavior by itself.
    """

    if block_polygons is None or not _is_multi_block_review(spatial_assignment):
        return None
    evidence = ordered_gps_evidence(files)
    if not evidence:
        return None
    block_bounds = build_block_bounds(block_polygons)
    matched_points: list[_PointBlock] = []
    unmatched_point_count = 0
    ambiguous_point_count = 0
    for index, item in enumerate(evidence):
        hits = blocks_for_point(
            item.point[0],
            item.point[1],
            block_polygons,
            block_bounds=block_bounds,
        )
        if not hits:
            unmatched_point_count += 1
            continue
        if len(hits) > 1:
            ambiguous_point_count += 1
        block_id = preferred_point_boundary(hits)
        if block_id is None:
            unmatched_point_count += 1
            continue
        matched_points.append(
            _PointBlock(
                block_id=block_id,
                evidence_index=index,
                relative_path=item.relative_path,
                source=item.source,
            )
        )
    if len(matched_points) < 2:
        return None

    candidate_points = [
        item for item in matched_points if not is_route_boundary(item.block_id)
    ]
    if len(candidate_points) < 2:
        return None
    raw_block_counts = Counter(item.block_id for item in candidate_points)
    context_blocks = _context_outlier_blocks(
        raw_block_counts,
        len(candidate_points),
        context_outlier_ratio=context_outlier_ratio,
        context_outlier_min_points=context_outlier_min_points,
    )
    split_points = [item for item in candidate_points if item.block_id not in context_blocks]
    if len(split_points) < 2:
        return None
    block_counts = Counter(item.block_id for item in split_points)
    if len(block_counts) < 2:
        return None
    if any(count < min_block_point_count for count in block_counts.values()):
        return None

    capture_groups = capture_groups_by_evidence_index(files, len(evidence))
    sections = _block_sections(split_points, len(evidence), capture_groups)
    if len(sections) < 2:
        return None
    overlap_count = _revisited_point_count(sections)
    overlap_ratio = overlap_count / len(split_points)
    if overlap_ratio > max_overlap_ratio:
        return None

    blocks = sorted(block_counts)
    context_points = [item for item in candidate_points if item.block_id in context_blocks]
    shared_context = _shared_context_payload(context_points, capture_groups)
    route_boundary_counts = Counter(
        item.block_id for item in matched_points if is_route_boundary(item.block_id)
    )
    sidecar_file_count = sum(1 for item in files if str(item.get("role") or "") == "sidecar")
    return {
        "action": "split_block",
        "block_counts": dict(sorted(block_counts.items())),
        "blocks": blocks,
        "candidate": True,
        "context_block_counts": dict(
            sorted((block, raw_block_counts[block]) for block in context_blocks)
        ),
        "context_outlier_blocks": sorted(context_blocks),
        "context_outlier_min_points": context_outlier_min_points,
        "context_outlier_ratio": context_outlier_ratio,
        "duplicated_sidecar_file_count": sidecar_file_count,
        "max_overlap_ratio": max_overlap_ratio,
        "message": _candidate_message(block_counts, len(split_points), sections),
        "min_block_point_count": min_block_point_count,
        "overlap_point_count": overlap_count,
        "overlap_ratio": round(overlap_ratio, 4),
        "point_count": len(evidence),
        "matched_point_count": len(split_points),
        "field_point_count": len(candidate_points),
        "route_boundary_block_counts": dict(sorted(route_boundary_counts.items())),
        "route_boundary_point_count": len(matched_points) - len(candidate_points),
        "shared_context": shared_context,
        "shared_context_point_count": int(shared_context.get("point_count") or 0),
        "sidecar_file_count": sidecar_file_count,
        "unmatched_point_count": unmatched_point_count,
        "ambiguous_point_count": ambiguous_point_count,
        "section_count": len(sections),
        "sections": sections,
    }


def _is_multi_block_review(spatial_assignment: Mapping[str, Any] | None) -> bool:
    if not isinstance(spatial_assignment, Mapping):
        return False
    if spatial_assignment.get("block_id"):
        return False
    method = str(spatial_assignment.get("assignment_method") or "")
    if method not in {"multi_block_gps_intersection", "tied_gps_block_counts"}:
        return False
    block_counts = spatial_assignment.get("block_counts")
    if not isinstance(block_counts, Mapping):
        return False
    positive_blocks = [
        block
        for block, count in block_counts.items()
        if str(block).strip() and _positive_int(count) > 0
    ]
    return len(positive_blocks) >= 2


class _PointBlock:
    def __init__(
        self,
        *,
        block_id: str,
        evidence_index: int,
        relative_path: str,
        source: str,
    ) -> None:
        self.block_id = block_id
        self.evidence_index = evidence_index
        self.relative_path = relative_path
        self.source = source


def _block_sections(
    matched_points: Sequence[_PointBlock],
    total_point_count: int,
    capture_groups: Mapping[int, CaptureGroup],
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    current_block: str | None = None
    current_points: list[_PointBlock] = []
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


def _section_payload(
    block_id: str,
    points: Sequence[_PointBlock],
    total_point_count: int,
    capture_groups: Mapping[int, CaptureGroup],
) -> dict[str, Any]:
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


def _context_outlier_blocks(
    block_counts: Mapping[str, int],
    point_count: int,
    *,
    context_outlier_ratio: float,
    context_outlier_min_points: int,
) -> set[str]:
    if point_count <= 0 or len(block_counts) <= 2:
        return set()
    threshold = max(context_outlier_min_points, int(point_count * context_outlier_ratio))
    return {
        block_id
        for block_id, count in block_counts.items()
        if block_id.strip().upper() in HOME_POINT_CONTEXT_BLOCKS and count <= threshold
    }


def _shared_context_payload(
    points: Sequence[_PointBlock],
    capture_groups: Mapping[int, CaptureGroup],
) -> dict[str, Any]:
    payload = _media_summary(points, capture_groups)
    payload["block_counts"] = dict(sorted(Counter(item.block_id for item in points).items()))
    payload["point_count"] = len(points)
    return payload


def _media_summary(
    points: Sequence[_PointBlock],
    capture_groups: Mapping[int, CaptureGroup],
) -> dict[str, Any]:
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


def _revisited_point_count(sections: Sequence[Mapping[str, Any]]) -> int:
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


def _candidate_message(
    block_counts: Mapping[str, int],
    matched_point_count: int,
    sections: Sequence[Mapping[str, Any]],
) -> str:
    block_text = "; ".join(
        f"{block}: {count}/{matched_point_count} ({_percent(count, matched_point_count)}%)"
        for block, count in sorted(block_counts.items())
    )
    return (
        "ordered GPS evidence forms "
        f"{len(sections)} contiguous block sections suitable for split review: "
        f"{block_text}"
    )


def _positive_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


def _percent(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(count / total * 100, 1)


__all__ = ["build_split_candidate"]
