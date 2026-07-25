"""Group adjacent, same-block I360 captures into one actionable set."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping, Sequence

from map.ingestion.unsorted_i360_segment_evidence import (
    I360SegmentMember as _I360SegmentMember,
    i360_segment_evidence as _i360_segment_evidence,
)
from map.ingestion.unsorted_intake_paths import (
    set_id_for_path as _set_id_for_path,
    sorting_destination_prefix as _sorting_destination_prefix,
)

I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60


def cluster_i360_segment_members(
    members: Sequence[_I360SegmentMember],
    *,
    max_gap_seconds: int,
) -> list[list[_I360SegmentMember]]:
    """Cluster I360 videos that have the same date/block and adjacent timestamps."""

    grouped: dict[tuple[str, str], list[_I360SegmentMember]] = {}
    for member in members:
        evidence = member.evidence
        grouped.setdefault((evidence.capture_date, evidence.block_id), []).append(member)
    return [
        cluster
        for group in grouped.values()
        for cluster in _i360_segment_clusters(group, max_gap_seconds=max_gap_seconds)
    ]


def group_i360_video_action_sets(
    sets: Sequence[Mapping[str, Any]],
    *,
    max_gap_seconds: int = I360_MAX_SEGMENT_GAP_SECONDS,
) -> list[dict[str, Any]]:
    """Return actionable I360 sets merged by block, date, and timestamp adjacency.

    Each member must already be a ready ``i360_row_video`` record with one canonical
    block assignment. The merged record owns one review, approval, move, and future
    action identity; its file list retains every source object from every member.
    """

    records = [deepcopy(dict(item)) for item in sets]
    members = [
        _I360SegmentMember(record=record, evidence=evidence)
        for record in records
        if (evidence := _i360_segment_evidence(record)) is not None
    ]
    merged_by_member_id: dict[int, dict[str, Any]] = {}
    for cluster in cluster_i360_segment_members(
        members,
        max_gap_seconds=max_gap_seconds,
    ):
        if len(cluster) < 2:
            continue
        merged = _merge_i360_segment_cluster(cluster)
        for member in cluster:
            merged_by_member_id[id(member.record)] = merged

    grouped_records: list[dict[str, Any]] = []
    emitted_merged_ids: set[int] = set()
    for record in records:
        merged = merged_by_member_id.get(id(record))
        if merged is None:
            grouped_records.append(record)
        elif id(merged) not in emitted_merged_ids:
            grouped_records.append(merged)
            emitted_merged_ids.add(id(merged))
    return sorted(grouped_records, key=lambda item: str(item.get("relative_set_path") or ""))


def _i360_segment_clusters(
    members: Sequence[_I360SegmentMember],
    *,
    max_gap_seconds: int,
) -> list[list[_I360SegmentMember]]:
    """Return timestamp-ordered adjacency clusters from one date/block I360 group."""

    ordered = sorted(members, key=lambda member: member.evidence.start_at)
    clusters: list[list[_I360SegmentMember]] = []
    current: list[_I360SegmentMember] = []
    for member in ordered:
        if not current or _i360_segments_are_adjacent(
            current[-1],
            member,
            max_gap_seconds=max_gap_seconds,
        ):
            current.append(member)
            continue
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
) -> bool:
    """Return whether two time-ordered I360 captures are adjacent."""

    gap_seconds = (right.evidence.start_at - left.evidence.start_at).total_seconds()
    return 0 <= gap_seconds <= max_gap_seconds


def _merge_i360_segment_cluster(
    cluster: Sequence[_I360SegmentMember],
) -> dict[str, Any]:
    """Build one report record that owns moves and actions for an I360 cluster."""

    first = cluster[0]
    last = cluster[-1]
    first_evidence = first.evidence
    set_name = f"{first_evidence.token}--{last.evidence.token}"
    relative_set_path = f"{first_evidence.parent}/{set_name}"
    set_id = _set_id_for_path(
        "i360",
        first_evidence.capture_date,
        set_name,
        relative_set_path,
    )
    files = sorted(
        (
            deepcopy(file_record)
            for member in cluster
            for file_record in member.record.get("files") or []
            if isinstance(file_record, Mapping)
        ),
        key=lambda item: str(item.get("key") or ""),
    )
    member_records = [member.record for member in cluster]
    merged = deepcopy(first.record)
    candidate = dict(merged.get("sorting_candidate") or {})
    candidate.update(
        {
            "set_name": set_name,
            "destination_prefix": _sorting_destination_prefix(
                _sorted_prefix(candidate),
                block_id=first_evidence.block_id,
                capture_date=first_evidence.capture_date,
                source="i360",
                set_name=set_name,
            ),
            "capture_date": first_evidence.capture_date,
            "source": "i360",
        }
    )
    destination_prefix = str(candidate["destination_prefix"])
    bucket = str(merged.get("bucket") or "")
    candidate["destination_uri"] = f"s3://{bucket}/{destination_prefix}"
    extracted = dict(merged.get("extracted_metadata") or {})
    extracted["set_name"] = set_name
    extracted["i360_action_group"] = _i360_action_group_payload(
        cluster,
        set_id=set_id,
        relative_set_path=relative_set_path,
    )
    merged.update(
        {
            "set_id": set_id,
            "set_prefix": _group_set_prefix(first.record, set_name),
            "relative_set_path": relative_set_path,
            "object_count": len(files),
            "total_size": sum(int(record.get("size") or 0) for record in files),
            "latest_modified": max(
                (str(record.get("latest_modified") or "") for record in member_records),
                default="",
            )
            or None,
            "sample_keys": [str(record.get("key") or "") for record in files[:25]],
            "extracted_metadata": extracted,
            "sorting_candidate": candidate,
            "files": files,
        }
    )
    return merged


def _sorted_prefix(candidate: Mapping[str, Any]) -> str:
    """Return the sorted-root prefix from an existing per-video destination."""

    destination_prefix = str(candidate.get("destination_prefix") or "").strip("/")
    marker = "/BLOCKS/"
    if marker in destination_prefix:
        return destination_prefix.split(marker, 1)[0] + marker
    parts = destination_prefix.split("/")
    return "/".join(parts[:-4]) or "IHV/SORTED/BLOCKS"


def _group_set_prefix(record: Mapping[str, Any], set_name: str) -> str:
    """Return the virtual source prefix used to identify one merged action set."""

    prefix = str(record.get("set_prefix") or "").rstrip("/")
    parent, separator, _name = prefix.rpartition("/")
    return f"{parent}/{set_name}" if separator else set_name


def _i360_action_group_payload(
    cluster: Sequence[_I360SegmentMember],
    *,
    set_id: str,
    relative_set_path: str,
) -> dict[str, Any]:
    """Return auditable membership evidence for one grouped I360 action set."""

    first = cluster[0].evidence
    return {
        "action": "group_i360_videos",
        "group_id": set_id,
        "group_kind": "i360_same_block_adjacent_videos",
        "grouped_for": "moves_and_actions",
        "block_id": first.block_id,
        "capture_date": first.capture_date,
        "relative_set_path": relative_set_path,
        "max_gap_seconds": I360_MAX_SEGMENT_GAP_SECONDS,
        "member_set_ids": [str(member.record.get("set_id") or "") for member in cluster],
        "member_relative_set_paths": [
            str(member.record.get("relative_set_path") or "") for member in cluster
        ],
        "segments": [
            {
                "set_id": str(member.record.get("set_id") or ""),
                "relative_set_path": str(member.record.get("relative_set_path") or ""),
                "start_at": member.evidence.start_at.isoformat(),
                "gap_from_previous_seconds": (
                    round(
                        (
                            member.evidence.start_at - cluster[index - 1].evidence.start_at
                        ).total_seconds(),
                        3,
                    )
                    if index
                    else None
                ),
                "spatial_assignment": dict(
                    (member.record.get("extracted_metadata") or {}).get("spatial_assignment")
                    or {}
                ),
            }
            for index, member in enumerate(cluster)
        ],
    }


__all__ = [
    "I360_MAX_SEGMENT_GAP_SECONDS",
    "cluster_i360_segment_members",
    "group_i360_video_action_sets",
]
