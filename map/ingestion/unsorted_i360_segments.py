"""Coordinate catalog grouping for adjacent unsorted Insta360 video segments."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion.unsorted_i360_segment_evidence import (
    I360SegmentMember as _I360SegmentMember,
    i360_segment_evidence as _i360_segment_evidence,
)
from map.ingestion.unsorted_i360_segment_grouping import (
    I360_MAX_SEGMENT_GAP_SECONDS as _I360_MAX_SEGMENT_GAP_SECONDS,
    I360_MAX_SEGMENT_HANDOFF_METERS as _I360_MAX_SEGMENT_HANDOFF_METERS,
    annotate_i360_segment_cluster as _annotate_i360_segment_cluster,
    cluster_i360_segment_members as _cluster_i360_segment_members,
)


def tag_i360_video_segment_groups(
    sets: Sequence[Mapping[str, Any]],
    *,
    max_gap_seconds: int = _I360_MAX_SEGMENT_GAP_SECONDS,
    max_handoff_meters: float = _I360_MAX_SEGMENT_HANDOFF_METERS,
) -> list[dict[str, Any]]:
    """Tag adjacent ready I360 video segments for catalog grouping."""

    records = [dict(item) for item in sets]
    members = [
        _I360SegmentMember(record=record, evidence=evidence)
        for record in records
        if (evidence := _i360_segment_evidence(record)) is not None
    ]
    for cluster in _cluster_i360_segment_members(
        members,
        max_gap_seconds=max_gap_seconds,
        max_handoff_meters=max_handoff_meters,
    ):
        if len(cluster) > 1:
            _annotate_i360_segment_cluster(cluster)
    return records


__all__ = ["tag_i360_video_segment_groups"]
