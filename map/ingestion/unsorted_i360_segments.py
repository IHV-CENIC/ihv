"""Catalog grouping helpers for adjacent unsorted Insta360 video segments."""

from __future__ import annotations

from datetime import datetime
from math import asin, cos, radians, sin, sqrt
import re
from typing import Any, Mapping, Sequence

from map.ingestion.unsorted_intake_paths import set_id_for_path

I360_SEGMENT_SET_RE = re.compile(
    r"^(?P<parent>.+)/(?P<date>20\d{6})_(?P<time>\d{6})_(?P<seq>\d{3})$"
)
I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60
I360_MAX_SEGMENT_HANDOFF_METERS = 75.0


def tag_i360_video_segment_groups(
    sets: Sequence[Mapping[str, Any]],
    *,
    max_gap_seconds: int = I360_MAX_SEGMENT_GAP_SECONDS,
    max_handoff_meters: float = I360_MAX_SEGMENT_HANDOFF_METERS,
) -> list[dict[str, Any]]:
    """Tag adjacent ready Insta360 video segments for catalog grouping."""

    records = [dict(item) for item in sets]
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for record in records:
        segment = _i360_segment_metadata(record)
        if segment is None:
            continue
        grouped.setdefault(
            (segment["parent"], segment["capture_date"], segment["block_id"]),
            [],
        ).append({**record, "_i360_segment": segment})
    for segments in grouped.values():
        for cluster in _i360_segment_clusters(
            segments,
            max_gap_seconds=max_gap_seconds,
            max_handoff_meters=max_handoff_meters,
        ):
            if len(cluster) > 1:
                _tag_i360_segment_cluster(records, cluster)
    return records


def _i360_segment_metadata(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return catalog grouping evidence for one ready I360 video segment."""

    candidate = record.get("sorting_candidate")
    extracted = record.get("extracted_metadata")
    classification = record.get("classification")
    if not (
        isinstance(candidate, Mapping)
        and isinstance(extracted, Mapping)
        and isinstance(classification, Mapping)
    ):
        return None
    if str(extracted.get("source") or "").lower() != "i360":
        return None
    if str(classification.get("asset_class") or "") != "i360_row_video":
        return None
    if str(candidate.get("status") or "") != "ready":
        return None
    block_id = str(candidate.get("block_id") or "").strip()
    capture_date = str(candidate.get("capture_date") or "").strip()
    match = I360_SEGMENT_SET_RE.match(str(record.get("relative_set_path") or ""))
    if not match or not block_id or not capture_date:
        return None
    start_at = _parse_i360_start(match.group("date"), match.group("time"))
    summary = extracted.get("embedded_gps_summary")
    if not isinstance(summary, Mapping):
        return None
    first_point = _point(summary.get("first_point"))
    last_point = _point(summary.get("last_point"))
    if start_at is None or first_point is None or last_point is None:
        return None
    return {
        "block_id": block_id,
        "capture_date": capture_date,
        "first_point": first_point,
        "last_point": last_point,
        "parent": match.group("parent"),
        "seq": match.group("seq"),
        "start_at": start_at,
        "token": f"{match.group('date')}_{match.group('time')}_{match.group('seq')}",
    }


def _i360_segment_clusters(
    segments: Sequence[dict[str, Any]],
    *,
    max_gap_seconds: int,
    max_handoff_meters: float,
) -> list[list[dict[str, Any]]]:
    """Cluster ordered I360 segments when timestamp and GPS handoff evidence is close."""

    ordered = sorted(segments, key=lambda item: item["_i360_segment"]["start_at"])
    clusters: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for item in ordered:
        if not current:
            current = [item]
            continue
        if _i360_segments_are_adjacent(
            current[-1],
            item,
            max_gap_seconds=max_gap_seconds,
            max_handoff_meters=max_handoff_meters,
        ):
            current.append(item)
            continue
        clusters.append(current)
        current = [item]
    if current:
        clusters.append(current)
    return clusters


def _i360_segments_are_adjacent(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    *,
    max_gap_seconds: int,
    max_handoff_meters: float,
) -> bool:
    """Return whether two I360 segments should share a catalog group."""

    left_segment = left["_i360_segment"]
    right_segment = right["_i360_segment"]
    gap_seconds = (
        right_segment["start_at"] - left_segment["start_at"]
    ).total_seconds()
    if gap_seconds < 0 or gap_seconds > max_gap_seconds:
        return False
    distance = _distance_meters(left_segment["last_point"], right_segment["first_point"])
    return distance <= max_handoff_meters


def _tag_i360_segment_cluster(
    records: list[dict[str, Any]],
    cluster: Sequence[dict[str, Any]],
) -> None:
    """Attach catalog grouping metadata to every record in one segment cluster."""

    payload = _i360_segment_group_payload(cluster)
    by_path = {
        str(record.get("relative_set_path") or ""): record
        for record in records
    }
    for index, item in enumerate(cluster, start=1):
        relative_set_path = str(item.get("relative_set_path") or "")
        record = by_path.get(relative_set_path)
        if record is None:
            continue
        extracted = dict(record.get("extracted_metadata") or {})
        extracted["i360_segment_group"] = {
            **payload,
            "member_index": index,
            "member_set_id": item.get("set_id"),
            "member_relative_set_path": relative_set_path,
        }
        record["extracted_metadata"] = extracted


def _i360_segment_group_id(cluster: Sequence[Mapping[str, Any]]) -> str:
    """Build the stable catalog group ID for an adjacent I360 segment cluster."""

    first = cluster[0]["_i360_segment"]
    last = cluster[-1]["_i360_segment"]
    set_name = f"{first['token']}--{last['token']}"
    relative_set_path = f"{first['parent']}/{set_name}"
    return set_id_for_path("i360", first["capture_date"], set_name, relative_set_path)


def _i360_segment_group_payload(
    cluster: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return shared catalog grouping metadata for one adjacent I360 cluster."""

    segments = []
    for index, item in enumerate(cluster):
        segment = item["_i360_segment"]
        previous = cluster[index - 1]["_i360_segment"] if index > 0 else None
        segments.append(
            {
                "relative_set_path": item.get("relative_set_path"),
                "set_id": item.get("set_id"),
                "start_at": segment["start_at"].isoformat(),
                "start_point": list(segment["first_point"]),
                "end_point": list(segment["last_point"]),
                "gap_from_previous_seconds": (
                    round((segment["start_at"] - previous["start_at"]).total_seconds(), 3)
                    if previous
                    else None
                ),
                "handoff_from_previous_m": (
                    round(_distance_meters(previous["last_point"], segment["first_point"]), 3)
                    if previous
                    else None
                ),
            }
        )
    return {
        "action": "catalog_group_i360_segments",
        "catalog_group_id": _i360_segment_group_id(cluster),
        "catalog_group_kind": "i360_adjacent_segments",
        "catalog_group_relative_set_path": (
            f"{cluster[0]['_i360_segment']['parent']}/"
            f"{cluster[0]['_i360_segment']['token']}--"
            f"{cluster[-1]['_i360_segment']['token']}"
        ),
        "grouped_for": "cataloging",
        "max_gap_seconds": I360_MAX_SEGMENT_GAP_SECONDS,
        "max_handoff_meters": I360_MAX_SEGMENT_HANDOFF_METERS,
        "segment_count": len(cluster),
        "member_set_ids": [
            str(item.get("set_id") or "") for item in cluster
        ],
        "member_relative_set_paths": [
            str(item.get("relative_set_path") or "") for item in cluster
        ],
        "segments": segments,
    }


def _parse_i360_start(date_token: str, time_token: str) -> datetime | None:
    """Parse the timestamp embedded in an I360 segment set path."""

    try:
        return datetime.strptime(f"{date_token}{time_token}", "%Y%m%d%H%M%S")
    except ValueError:
        return None


def _point(value: Any) -> tuple[float, float] | None:
    """Coerce a two-item coordinate payload into a ``(lon, lat)`` tuple."""

    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 2:
        return None
    try:
        return (float(value[0]), float(value[1]))
    except (TypeError, ValueError):
        return None


def _distance_meters(left: tuple[float, float], right: tuple[float, float]) -> float:
    """Return haversine distance between two ``(lon, lat)`` points in meters."""

    lon1, lat1 = left
    lon2, lat2 = right
    radius_m = 6_371_000.0
    lat_delta = radians(lat2 - lat1)
    lon_delta = radians(lon2 - lon1)
    lat1_r = radians(lat1)
    lat2_r = radians(lat2)
    a = sin(lat_delta / 2) ** 2 + cos(lat1_r) * cos(lat2_r) * sin(lon_delta / 2) ** 2
    return 2 * radius_m * asin(sqrt(a))


__all__ = ["tag_i360_video_segment_groups"]
