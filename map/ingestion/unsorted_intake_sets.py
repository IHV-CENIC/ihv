"""Grouping and routing helpers for unsorted intake set planning."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.grouping_helpers import group_items_by_key, latest_timestamp
from map.ingestion.embedded_gps import EmbeddedGpsBatchLoader, EmbeddedGpsLoader
from map.ingestion.extractor_outputs import ExtractorOutputConfig
from map.ingestion.metadata_report_files import SidecarLoader
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.spatial_assignment import (
    assign_points_to_block,
    candidate_block_id_for_assignment,
)
from map.ingestion.spatial_kml import BlockPolygons
from map.ingestion.spatial_geometry import (
    build_capture_geometry,
    build_spatial_record_candidates,
)
from map.ingestion.s3_inventory import is_ignored_object_name
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion.unsorted_intake_i360 import annotate_i360_lrv_sidecars
from map.ingestion.unsorted_intake_metadata import (
    add_embedded_gps_metadata,
    classification as classify_unsorted_files,
    embedded_gps_points,
    embedded_gps_summary,
    extractor_outputs_summary,
    file_record,
    required_extractor_packages,
    required_tools,
    sidecar_gps_points,
    sidecar_gps_summary,
    set_altitude_summary,
    mark_embedded_gps_skipped_for_sidecars,
)
from map.ingestion.unsorted_intake_paths import (
    capture_date_for_set,
    group_path as _group_path,
    set_id_for_path,
    set_name_from_path,
    sorting_destination_prefix,
    source_from_path,
)

__all__ = [
    "SetRecordOptions",
    "build_set_records",
    "build_sorting_candidate",
    "is_intake_object",
    "summarize_intake_sets",
    "tag_i360_video_segment_groups",
]

I360_SEGMENT_SET_RE = re.compile(
    r"^(?P<parent>.+)/(?P<date>20\d{6})_(?P<time>\d{6})_(?P<seq>\d{3})$"
)
I360_MAX_SEGMENT_GAP_SECONDS = 15 * 60
I360_MAX_SEGMENT_HANDOFF_METERS = 75.0


@dataclass(frozen=True)
class SetRecordOptions:
    """Settings shared while building unsorted intake set records."""

    sorted_prefix: str
    sample_limit: int
    max_sets: int | None
    endpoint_url: str | None
    max_sidecar_bytes: int
    parse_sidecar_content: bool
    sidecar_loader: SidecarLoader
    parse_embedded_gps_content: bool
    max_embedded_gps_files_per_set: int
    max_embedded_gps_sets: int
    max_embedded_gps_media_bytes: int
    embedded_gps_max_points: int
    embedded_gps_loader: EmbeddedGpsLoader | None
    embedded_gps_batch_loader: EmbeddedGpsBatchLoader | None = None
    embedded_gps_sample_every: int = 1
    skip_embedded_gps_when_sidecar_points: bool = True
    embedded_gps_cache_root: str | None = None
    extractor_output_config: ExtractorOutputConfig | None = None
    block_polygons: BlockPolygons | None = None
    boundary_source: str | None = None


def build_set_records(
    bucket: str,
    unsorted_prefix: str,
    objects: list[SortedMediaObject],
    *,
    options: SetRecordOptions,
) -> list[dict[str, Any]]:
    """Build serialized report records for each grouped unsorted media set."""
    groups = _group_objects(objects)
    if options.max_sets is not None:
        groups = groups[: options.max_sets]
    records: list[dict[str, Any]] = []
    embedded_sets_used = 0
    for relative_set_path, members in groups:
        embedded_allowed = options.parse_embedded_gps_content and (
            options.max_embedded_gps_sets <= 0
            or embedded_sets_used < options.max_embedded_gps_sets
        )
        record = _set_record(
            bucket,
            unsorted_prefix,
            relative_set_path,
            members,
            options=options,
            parse_embedded_gps_content=embedded_allowed,
        )
        embedded_summary = record["extracted_metadata"].get("embedded_gps_summary")
        if (
            isinstance(embedded_summary, dict)
            and int(embedded_summary.get("media_file_count") or 0) > 0
        ):
            embedded_sets_used += 1
        records.append(record)
    return tag_i360_video_segment_groups(records)


def _set_record(
    bucket: str,
    unsorted_prefix: str,
    relative_set_path: str,
    members: list[SortedMediaObject],
    *,
    options: SetRecordOptions,
    parse_embedded_gps_content: bool,
) -> dict[str, Any]:
    """Build one unsorted media set record with metadata and sorting hints."""
    members = sorted(members, key=lambda item: item.key)
    files = [
        file_record(
            bucket,
            member,
            endpoint_url=options.endpoint_url,
            max_sidecar_bytes=options.max_sidecar_bytes,
            parse_sidecar_content=options.parse_sidecar_content,
            sidecar_loader=options.sidecar_loader,
            extractor_output_config=options.extractor_output_config,
        )
        for member in members
    ]
    annotate_i360_lrv_sidecars(files)
    sidecar_points = sidecar_gps_points(files)
    if (
        parse_embedded_gps_content
        and options.embedded_gps_loader is not None
        and (not sidecar_points or not options.skip_embedded_gps_when_sidecar_points)
    ):
        add_embedded_gps_metadata(
            bucket,
            files,
            endpoint_url=options.endpoint_url,
            max_points=options.embedded_gps_max_points,
            max_files=options.max_embedded_gps_files_per_set,
            max_media_bytes=options.max_embedded_gps_media_bytes,
            embedded_gps_loader=options.embedded_gps_loader,
            embedded_gps_batch_loader=options.embedded_gps_batch_loader,
            sample_every=options.embedded_gps_sample_every,
            cache_root=options.embedded_gps_cache_root,
        )
    elif (
        parse_embedded_gps_content
        and sidecar_points
        and options.skip_embedded_gps_when_sidecar_points
    ):
        mark_embedded_gps_skipped_for_sidecars(
            files,
            sample_every=options.embedded_gps_sample_every,
        )
    source = source_from_path(relative_set_path)
    set_name = set_name_from_path(relative_set_path)
    capture = capture_date_for_set(files, relative_set_path, members)
    classification = classify_unsorted_files(source, files)
    embedded_points = embedded_gps_points(files)
    spatial_assignment = _spatial_assignment(
        sidecar_points,
        embedded_points,
        options.block_polygons,
        options.boundary_source,
    )
    capture_geometry = build_capture_geometry(sidecar_points, embedded_points)
    candidate_block_id = candidate_block_id_for_assignment(spatial_assignment)
    set_id = set_id_for_path(source, capture["capture_date"], set_name, relative_set_path)
    sorting_candidate = build_sorting_candidate(
        bucket,
        options.sorted_prefix,
        block_id=candidate_block_id,
        capture_date=capture["capture_date"],
        source=source,
        set_name=set_name,
        classification=classification,
        spatial_assignment=spatial_assignment,
    )
    set_prefix = "/".join(
        part for part in (unsorted_prefix, relative_set_path.strip("/")) if part
    )
    extracted_metadata = _extracted_metadata(
        files,
        capture=capture,
        source=source,
        set_name=set_name,
        spatial_assignment=spatial_assignment,
        capture_geometry=capture_geometry,
        set_id=set_id,
    )
    return {
        "set_id": set_id,
        "bucket": bucket,
        "set_prefix": set_prefix,
        "relative_set_path": relative_set_path,
        "object_count": len(members),
        "total_size": sum(member.size for member in members),
        "latest_modified": latest_timestamp(members, lambda item: item.last_modified),
        "sample_keys": [member.key for member in members[: options.sample_limit]],
        "classification": classification,
        "extracted_metadata": extracted_metadata,
        "sorting_candidate": sorting_candidate,
        "files": files,
    }


def _extracted_metadata(
    files: Sequence[Mapping[str, Any]],
    *,
    capture: Mapping[str, str | None],
    source: str,
    set_name: str,
    spatial_assignment: Mapping[str, object] | None,
    capture_geometry: Mapping[str, Any] | None,
    set_id: str,
) -> dict[str, Any]:
    """Build the report metadata block for one unsorted intake set."""

    metadata: dict[str, Any] = {
        "capture_date": capture["capture_date"],
        "capture_date_source": capture["source"],
        "source": source,
        "set_name": set_name,
        "extensions": sorted({str(item["extension"]) for item in files}),
        "media_kind_counts": sorted_string_counts(item["media_kind"] for item in files),
        "sidecar_count": sum(1 for item in files if item["role"] == "sidecar"),
        "required_tools": required_tools(files),
        "required_extractor_packages": required_extractor_packages(files),
        "extractor_outputs_summary": extractor_outputs_summary(files),
        "sidecar_gps_summary": sidecar_gps_summary(files),
        "embedded_gps_summary": embedded_gps_summary(files),
        "filename_datetime_tokens": sorted(
            {
                str(item["filename_metadata"]["date_token"])
                for item in files
                if item["filename_metadata"].get("date_token")
            }
        ),
        "multispectral_bands": sorted(
            {
                str(item["filename_metadata"]["multispectral_band"])
                for item in files
                if item["filename_metadata"].get("multispectral_band")
            }
        ),
    }
    if source.lower() not in {"i360", "insta360"}:
        altitude = set_altitude_summary(files)
        if altitude:
            metadata["altitude_summary"] = altitude
    if spatial_assignment is not None:
        metadata["spatial_assignment"] = spatial_assignment
    if capture_geometry is not None:
        metadata["capture_geometry"] = capture_geometry
        metadata["spatial_record_candidates"] = build_spatial_record_candidates(
            set_id,
            capture_geometry,
            spatial_assignment,
        )
    return metadata


def _group_objects(
    objects: Iterable[SortedMediaObject],
) -> list[tuple[str, list[SortedMediaObject]]]:
    """Group unsorted objects into logical capture sets keyed by relative path."""
    return group_items_by_key(objects, lambda item: _group_path(item.relative_path))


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
    first = cluster[0]["_i360_segment"]
    last = cluster[-1]["_i360_segment"]
    set_name = f"{first['token']}--{last['token']}"
    relative_set_path = f"{first['parent']}/{set_name}"
    return set_id_for_path("i360", first["capture_date"], set_name, relative_set_path)


def _i360_segment_group_payload(
    cluster: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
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
    try:
        return datetime.strptime(f"{date_token}{time_token}", "%Y%m%d%H%M%S")
    except ValueError:
        return None


def _point(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 2:
        return None
    try:
        return (float(value[0]), float(value[1]))
    except (TypeError, ValueError):
        return None


def _distance_meters(left: tuple[float, float], right: tuple[float, float]) -> float:
    lon1, lat1 = left
    lon2, lat2 = right
    radius_m = 6_371_000.0
    lat_delta = radians(lat2 - lat1)
    lon_delta = radians(lon2 - lon1)
    lat1_r = radians(lat1)
    lat2_r = radians(lat2)
    a = sin(lat_delta / 2) ** 2 + cos(lat1_r) * cos(lat2_r) * sin(lon_delta / 2) ** 2
    return 2 * radius_m * asin(sqrt(a))


def build_sorting_candidate(
    bucket: str,
    sorted_prefix: str,
    *,
    block_id: str | None,
    capture_date: str | None,
    source: str,
    set_name: str,
    classification: Mapping[str, Any],
    spatial_assignment: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the proposed sorted destination and review reasons for a set."""
    reasons = list(classification.get("reasons") or [])
    if block_id is None:
        if spatial_assignment:
            reasons.extend(str(reason) for reason in spatial_assignment.get("reasons") or [])
        if not spatial_assignment or not spatial_assignment.get("reasons"):
            reasons.append("block assignment requires GPS/GIS classification")
    if capture_date is None:
        reasons.append("capture date requires metadata extraction or review")
    status = (
        "needs_review"
        if reasons or classification.get("confidence") == "needs_review"
        else "ready"
    )
    destination_prefix = sorting_destination_prefix(
        sorted_prefix,
        block_id=block_id,
        capture_date=capture_date,
        source=source,
        set_name=set_name,
    )
    return {
        "status": status,
        "destination_prefix": destination_prefix,
        "destination_uri": f"s3://{bucket}/{destination_prefix}",
        "block_id": block_id,
        "capture_date": capture_date,
        "source": source,
        "set_name": set_name,
        "reasons": reasons,
    }


def _spatial_assignment(
    sidecar_points: Sequence[tuple[float, float]],
    embedded_points: Sequence[tuple[float, float]],
    block_polygons: BlockPolygons | None,
    boundary_source: str | None,
) -> dict[str, object] | None:
    """Assign parsed GPS sidecar points to blocks when boundaries are available."""

    if block_polygons is None:
        return None
    return assign_points_to_block(
        [*sidecar_points, *embedded_points],
        block_polygons,
        boundary_source=boundary_source,
    )


def summarize_intake_sets(
    objects: list[SortedMediaObject],
    sets: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build top-level counts for the unsorted intake report."""
    return {
        "object_count": len(objects),
        "total_size": sum(item.size for item in objects),
        "set_count": len(sets),
        "by_sorting_status": sorted_string_counts(
            item["sorting_candidate"]["status"] for item in sets
        ),
        "by_asset_class": sorted_string_counts(
            item["classification"]["asset_class"] for item in sets
        ),
    }


def is_intake_object(payload: Mapping[str, Any]) -> bool:
    """Ignore empty keys and placeholder objects in the unsorted prefix."""
    key = str(payload.get("Key") or "").strip("/")
    if not key:
        return False
    return not is_ignored_object_name(Path(key).name)
