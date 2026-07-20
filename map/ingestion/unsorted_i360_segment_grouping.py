"""Apply temporal-spatial catalog grouping to normalized I360 segment evidence."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from map.ingestion.unsorted_i360_segment_evidence import (
    I360SegmentMember as _I360SegmentMember,
    handoff_distance_meters as _handoff_distance_meters,
    i360_segment_evidence as _i360_segment_evidence,
)
from map.ingestion.unsorted_intake_paths import set_id_for_path

I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60
I360_MAX_SEGMENT_HANDOFF_METERS = 75.0


def cluster_i360_segment_members(
    members: Sequence[_I360SegmentMember],
    *,
    max_gap_seconds: int,
    max_handoff_meters: float,
) -> list[list[_I360SegmentMember]]:
    """Cluster matching I360 segments when time and GPS handoff evidence is close."""

    grouped: dict[tuple[str, str, str], list[_I360SegmentMember]] = {}
    for member in members:
        evidence = member.evidence
        grouped.setdefault(
            (evidence.parent, evidence.capture_date, evidence.block_id),
            [],
        ).append(member)
    return [
        cluster
        for group in grouped.values()
        for cluster in _i360_segment_clusters(
            group,
            max_gap_seconds=max_gap_seconds,
            max_handoff_meters=max_handoff_meters,
        )
    ]


def annotate_i360_segment_cluster(
    cluster: Sequence[_I360SegmentMember],
) -> None:
    """Attach shared catalog-group metadata to every intake record in ``cluster``."""

    payload = _i360_segment_group_payload(cluster)
    for index, member in enumerate(cluster, start=1):
        record = member.record
        extracted = dict(record.get("extracted_metadata") or {})
        extracted["i360_segment_group"] = {
            **payload,
            "member_index": index,
            "member_set_id": record.get("set_id"),
            "member_relative_set_path": record.get("relative_set_path"),
        }
        record["extracted_metadata"] = extracted


def tag_i360_video_segment_groups(
    sets: Sequence[Mapping[str, Any]],
    *,
    max_gap_seconds: int = I360_MAX_SEGMENT_GAP_SECONDS,
    max_handoff_meters: float = I360_MAX_SEGMENT_HANDOFF_METERS,
) -> list[dict[str, Any]]:
    """Annotate adjacent ready I360 video records with catalog-group metadata.

    Args:
        sets: Serialized intake records to inspect and copy before annotation.
        max_gap_seconds: Maximum start-time gap allowed within one catalog group.
        max_handoff_meters: Maximum GPS handoff distance allowed within one catalog group.

    Returns:
        Copied intake records with adjacent eligible I360 segments annotated.
    """

    records = [dict(item) for item in sets]
    members = [
        _I360SegmentMember(record=record, evidence=evidence)
        for record in records
        if (evidence := _i360_segment_evidence(record)) is not None
    ]
    for cluster in cluster_i360_segment_members(
        members,
        max_gap_seconds=max_gap_seconds,
        max_handoff_meters=max_handoff_meters,
    ):
        if len(cluster) > 1:
            annotate_i360_segment_cluster(cluster)
    return records


def _i360_segment_clusters(
    members: Sequence[_I360SegmentMember],
    *,
    max_gap_seconds: int,
    max_handoff_meters: float,
) -> list[list[_I360SegmentMember]]:
    """Return ordered clusters from one parent/date/block I360 group."""

    ordered = sorted(members, key=lambda member: member.evidence.start_at)
    clusters: list[list[_I360SegmentMember]] = []
    current: list[_I360SegmentMember] = []
    for member in ordered:
        if not current:
            current = [member]
        elif _i360_segments_are_adjacent(
            current[-1],
            member,
            max_gap_seconds=max_gap_seconds,
            max_handoff_meters=max_handoff_meters,
        ):
            current.append(member)
        else:
            clusters.append(current)
            current = [member]
    if current:
        clusters.append(current)
    return clusters


def _i360_segments_are_adjacent(
    left: _I360SegmentMember,
    right: _I360SegmentMember,
    *,
    max_gap_seconds: int,
    max_handoff_meters: float,
) -> bool:
    """Return whether two ordered I360 segment members share a catalog group."""

    gap_seconds = (right.evidence.start_at - left.evidence.start_at).total_seconds()
    if gap_seconds < 0 or gap_seconds > max_gap_seconds:
        return False
    distance = _handoff_distance_meters(left.evidence.last_point, right.evidence.first_point)
    return distance <= max_handoff_meters


def _i360_segment_group_payload(
    cluster: Sequence[_I360SegmentMember],
) -> dict[str, Any]:
    """Return shared catalog-group metadata for one adjacent I360 segment cluster."""

    first = cluster[0].evidence
    last = cluster[-1].evidence
    set_name = f"{first.token}--{last.token}"
    relative_set_path = f"{first.parent}/{set_name}"
    segments = []
    for index, member in enumerate(cluster):
        evidence = member.evidence
        previous = cluster[index - 1].evidence if index else None
        segments.append(
            {
                "relative_set_path": member.record.get("relative_set_path"),
                "set_id": member.record.get("set_id"),
                "start_at": evidence.start_at.isoformat(),
                "start_point": list(evidence.first_point),
                "end_point": list(evidence.last_point),
                "gap_from_previous_seconds": (
                    round((evidence.start_at - previous.start_at).total_seconds(), 3)
                    if previous
                    else None
                ),
                "handoff_from_previous_m": (
                    round(
                        _handoff_distance_meters(previous.last_point, evidence.first_point),
                        3,
                    )
                    if previous
                    else None
                ),
            }
        )
    return {
        "action": "catalog_group_i360_segments",
        "catalog_group_id": set_id_for_path(
            "i360",
            first.capture_date,
            set_name,
            relative_set_path,
        ),
        "catalog_group_kind": "i360_adjacent_segments",
        "catalog_group_relative_set_path": relative_set_path,
        "grouped_for": "cataloging",
        "max_gap_seconds": I360_MAX_SEGMENT_GAP_SECONDS,
        "max_handoff_meters": I360_MAX_SEGMENT_HANDOFF_METERS,
        "segment_count": len(cluster),
        "member_set_ids": [str(member.record.get("set_id") or "") for member in cluster],
        "member_relative_set_paths": [
            str(member.record.get("relative_set_path") or "") for member in cluster
        ],
        "segments": segments,
    }


__all__ = [
    "I360_MAX_SEGMENT_GAP_SECONDS",
    "I360_MAX_SEGMENT_HANDOFF_METERS",
    "annotate_i360_segment_cluster",
    "cluster_i360_segment_members",
    "tag_i360_video_segment_groups",
]
