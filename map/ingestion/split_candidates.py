"""Report-level split-candidate detection for multi-block GPS sets."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from scripts.ihv_sorter.kml_blocks import build_block_bounds, blocks_for_point

from map.ingestion.spatial_best_fit import preferred_point_boundary
from map.ingestion.spatial_kml import BlockPolygons, Coordinate
from map.ingestion.spatial_points import valid_lon_lat_point
from map.ingestion.summary_helpers import sorted_string_counts

DEFAULT_MAX_SPLIT_OVERLAP_RATIO = 0.25
DEFAULT_MIN_BLOCK_POINT_COUNT = 2


def build_split_candidate(
    files: Sequence[Mapping[str, Any]],
    *,
    block_polygons: BlockPolygons | None,
    spatial_assignment: Mapping[str, Any] | None,
    max_overlap_ratio: float = DEFAULT_MAX_SPLIT_OVERLAP_RATIO,
    min_block_point_count: int = DEFAULT_MIN_BLOCK_POINT_COUNT,
) -> dict[str, Any] | None:
    """Detect whether a mixed-block GPS set looks like splitable route sections.

    The detector is intentionally report-level only. It explains when ordered GPS evidence
    looks like contiguous sections that an operator may approve via the existing split-block
    review path; it does not change copy/delete behavior by itself.
    """

    if block_polygons is None or not _is_multi_block_review(spatial_assignment):
        return None
    evidence = _ordered_gps_evidence(files)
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
    block_counts = Counter(item.block_id for item in matched_points)
    if len(block_counts) < 2:
        return None
    if any(count < min_block_point_count for count in block_counts.values()):
        return None

    sections = _block_sections(matched_points, len(evidence))
    if len(sections) < 2:
        return None
    overlap_count = _revisited_point_count(sections)
    overlap_ratio = overlap_count / len(matched_points)
    if overlap_ratio > max_overlap_ratio:
        return None

    blocks = sorted(block_counts)
    return {
        "action": "split_block",
        "block_counts": dict(sorted(block_counts.items())),
        "blocks": blocks,
        "candidate": True,
        "max_overlap_ratio": max_overlap_ratio,
        "message": _candidate_message(block_counts, len(matched_points), sections),
        "min_block_point_count": min_block_point_count,
        "overlap_point_count": overlap_count,
        "overlap_ratio": round(overlap_ratio, 4),
        "point_count": len(evidence),
        "matched_point_count": len(matched_points),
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


class _GpsEvidence:
    def __init__(self, point: Coordinate, relative_path: str, source: str) -> None:
        self.point = point
        self.relative_path = relative_path
        self.source = source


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


def _ordered_gps_evidence(files: Sequence[Mapping[str, Any]]) -> list[_GpsEvidence]:
    sidecar = _metadata_gps_evidence(files, "sidecar_gps_metadata", "sidecar_gps")
    if sidecar:
        return sidecar
    return _metadata_gps_evidence(files, "embedded_gps_metadata", "embedded_gps")


def _metadata_gps_evidence(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
    source: str,
) -> list[_GpsEvidence]:
    evidence: list[_GpsEvidence] = []
    for item in sorted(files, key=_file_order_key):
        metadata = item.get(metadata_key)
        if not isinstance(metadata, Mapping):
            continue
        relative_path = str(item.get("relative_path") or "")
        for point in metadata.get("points") or []:
            parsed = _coerce_point(point)
            if parsed is not None:
                evidence.append(_GpsEvidence(parsed, relative_path, source))
    return evidence


def _file_order_key(item: Mapping[str, Any]) -> tuple[str, str, int, str]:
    filename_metadata = item.get("filename_metadata")
    metadata = filename_metadata if isinstance(filename_metadata, Mapping) else {}
    point_index = _positive_int(metadata.get("point_index"))
    return (
        str(metadata.get("date_token") or ""),
        str(metadata.get("time_token") or ""),
        point_index if point_index > 0 else 0,
        str(item.get("relative_path") or item.get("key") or ""),
    )


def _coerce_point(value: Any) -> Coordinate | None:
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 2:
        return None
    try:
        return valid_lon_lat_point(value[0], value[1])
    except (TypeError, ValueError):
        return None


def _block_sections(
    matched_points: Sequence[_PointBlock],
    total_point_count: int,
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    current_block: str | None = None
    current_points: list[_PointBlock] = []
    for item in matched_points:
        if current_block is None or item.block_id == current_block:
            current_block = item.block_id
            current_points.append(item)
            continue
        sections.append(_section_payload(current_block, current_points, total_point_count))
        current_block = item.block_id
        current_points = [item]
    if current_block is not None and current_points:
        sections.append(_section_payload(current_block, current_points, total_point_count))
    return sections


def _section_payload(
    block_id: str,
    points: Sequence[_PointBlock],
    total_point_count: int,
) -> dict[str, Any]:
    return {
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
