"""Grouping and routing helpers for unsorted intake set planning."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from map.ingestion.grouping_helpers import group_items_by_key, latest_timestamp
from map.ingestion.embedded_gps import EmbeddedGpsLoader
from map.ingestion.metadata_report_files import SidecarLoader
from map.ingestion.s3_scanner import SortedMediaObject
from map.ingestion.spatial_assignment import BlockPolygons, assign_points_to_block
from map.ingestion.spatial_geometry import (
    build_capture_geometry,
    build_spatial_record_candidates,
)
from map.ingestion.summary_helpers import sorted_string_counts
from map.ingestion import unsorted_intake_metadata

REVIEW_BLOCK = "_review"
UNKNOWN_DATE = "_unknown_date"
IGNORED_OBJECT_NAMES = {".DS_Store", ".gitkeep"}
DATE_FOLDER_RE = re.compile(r"^20\d{2}[-_]\d{1,2}[-_]\d{1,2}$")
DJI_SET_RE = re.compile(r"^DJI_20\d{10}_\d{3}")
I360_CAPTURE_RE = re.compile(
    r"^(?:VID|LRV)_(?P<date>20\d{6})_(?P<time>\d{6})_\d{2}_(?P<seq>\d{3})"
)

__all__ = [
    "build_set_records",
    "build_sorting_candidate",
    "group_path",
    "is_intake_object",
    "summarize_intake_sets",
]


def build_set_records(
    bucket: str,
    unsorted_prefix: str,
    objects: list[SortedMediaObject],
    *,
    sorted_prefix: str,
    sample_limit: int,
    max_sets: int | None,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
    parse_embedded_gps_content: bool,
    max_embedded_gps_files_per_set: int,
    max_embedded_gps_sets: int,
    max_embedded_gps_media_bytes: int,
    embedded_gps_max_points: int,
    embedded_gps_loader: EmbeddedGpsLoader | None,
    block_polygons: BlockPolygons | None = None,
    boundary_source: str | None = None,
) -> list[dict[str, Any]]:
    """Build serialized report records for each grouped unsorted media set."""
    groups = _group_objects(objects)
    if max_sets is not None:
        groups = groups[:max_sets]
    records: list[dict[str, Any]] = []
    embedded_sets_used = 0
    for relative_set_path, members in groups:
        embedded_allowed = parse_embedded_gps_content and (
            max_embedded_gps_sets <= 0 or embedded_sets_used < max_embedded_gps_sets
        )
        record = _set_record(
            bucket,
            unsorted_prefix,
            relative_set_path,
            members,
            sorted_prefix=sorted_prefix,
            sample_limit=sample_limit,
            endpoint_url=endpoint_url,
            max_sidecar_bytes=max_sidecar_bytes,
            parse_sidecar_content=parse_sidecar_content,
            sidecar_loader=sidecar_loader,
            parse_embedded_gps_content=embedded_allowed,
            max_embedded_gps_files_per_set=max_embedded_gps_files_per_set,
            max_embedded_gps_media_bytes=max_embedded_gps_media_bytes,
            embedded_gps_max_points=embedded_gps_max_points,
            embedded_gps_loader=embedded_gps_loader,
            block_polygons=block_polygons,
            boundary_source=boundary_source,
        )
        embedded_summary = record["extracted_metadata"].get("embedded_gps_summary")
        if (
            isinstance(embedded_summary, dict)
            and int(embedded_summary.get("media_file_count") or 0) > 0
        ):
            embedded_sets_used += 1
        records.append(record)
    return records


def _set_record(
    bucket: str,
    unsorted_prefix: str,
    relative_set_path: str,
    members: list[SortedMediaObject],
    *,
    sorted_prefix: str,
    sample_limit: int,
    endpoint_url: str | None,
    max_sidecar_bytes: int,
    parse_sidecar_content: bool,
    sidecar_loader: SidecarLoader,
    parse_embedded_gps_content: bool,
    max_embedded_gps_files_per_set: int,
    max_embedded_gps_media_bytes: int,
    embedded_gps_max_points: int,
    embedded_gps_loader: EmbeddedGpsLoader | None,
    block_polygons: BlockPolygons | None,
    boundary_source: str | None,
) -> dict[str, Any]:
    """Build one unsorted media set record with metadata and sorting hints."""
    members = sorted(members, key=lambda item: item.key)
    files = [
        unsorted_intake_metadata.file_record(
            bucket,
            member,
            endpoint_url=endpoint_url,
            max_sidecar_bytes=max_sidecar_bytes,
            parse_sidecar_content=parse_sidecar_content,
            sidecar_loader=sidecar_loader,
        )
        for member in members
    ]
    _annotate_i360_lrv_sidecars(files)
    sidecar_points = unsorted_intake_metadata.sidecar_gps_points(files)
    if (
        parse_embedded_gps_content
        and embedded_gps_loader is not None
        and not sidecar_points
    ):
        unsorted_intake_metadata.add_embedded_gps_metadata(
            bucket,
            files,
            endpoint_url=endpoint_url,
            max_points=embedded_gps_max_points,
            max_files=max_embedded_gps_files_per_set,
            max_media_bytes=max_embedded_gps_media_bytes,
            embedded_gps_loader=embedded_gps_loader,
        )
    source = _source_from_path(relative_set_path)
    set_name = _set_name(relative_set_path)
    capture = _capture_date(files, relative_set_path, members)
    classification = unsorted_intake_metadata.classification(source, files)
    embedded_points = unsorted_intake_metadata.embedded_gps_points(files)
    spatial_assignment = _spatial_assignment(
        sidecar_points,
        embedded_points,
        block_polygons,
        boundary_source,
    )
    capture_geometry = build_capture_geometry(sidecar_points, embedded_points)
    candidate_block_id = _candidate_block_id(spatial_assignment)
    set_id = _set_id(source, capture["capture_date"], set_name, relative_set_path)
    sorting_candidate = build_sorting_candidate(
        bucket,
        sorted_prefix,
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
    extracted_metadata = {
        "capture_date": capture["capture_date"],
        "capture_date_source": capture["source"],
        "source": source,
        "set_name": set_name,
        "extensions": sorted({str(item["extension"]) for item in files}),
        "media_kind_counts": sorted_string_counts(item["media_kind"] for item in files),
        "sidecar_count": sum(1 for item in files if item["role"] == "sidecar"),
        "required_tools": unsorted_intake_metadata.required_tools(files),
        "required_extractor_packages": (
            unsorted_intake_metadata.required_extractor_packages(files)
        ),
        "sidecar_gps_summary": unsorted_intake_metadata.sidecar_gps_summary(files),
        "embedded_gps_summary": unsorted_intake_metadata.embedded_gps_summary(files),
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
    if spatial_assignment is not None:
        extracted_metadata["spatial_assignment"] = spatial_assignment
    if capture_geometry is not None:
        extracted_metadata["capture_geometry"] = capture_geometry
        extracted_metadata["spatial_record_candidates"] = build_spatial_record_candidates(
            set_id,
            capture_geometry,
            spatial_assignment,
        )
    return {
        "set_id": set_id,
        "bucket": bucket,
        "set_prefix": set_prefix,
        "relative_set_path": relative_set_path,
        "object_count": len(members),
        "total_size": sum(member.size for member in members),
        "latest_modified": latest_timestamp(members, lambda item: item.last_modified),
        "sample_keys": [member.key for member in members[:sample_limit]],
        "classification": classification,
        "extracted_metadata": extracted_metadata,
        "sorting_candidate": sorting_candidate,
        "files": files,
    }


def _group_objects(
    objects: Iterable[SortedMediaObject],
) -> list[tuple[str, list[SortedMediaObject]]]:
    """Group unsorted objects into logical capture sets keyed by relative path."""
    return group_items_by_key(objects, lambda item: group_path(item.relative_path))


def _annotate_i360_lrv_sidecars(files: Sequence[dict[str, Any]]) -> None:
    """Mark Insta360 LRV proxy files as sidecars for their matching INSV media."""

    by_relative_path = {str(item.get("relative_path")): item for item in files}
    for item in files:
        if str(item.get("extension") or "").lower() != ".lrv":
            continue
        media_relative_path = _i360_lrv_media_relative_path(
            str(item.get("relative_path") or "")
        )
        if media_relative_path is None:
            continue
        media = by_relative_path.get(media_relative_path)
        if media is None:
            continue
        item["sidecar_role"] = "insta360_lrv_proxy"
        item["sidecar_for_key"] = media.get("key")
        item["sidecar_for_file_name"] = media.get("file_name")
        media.setdefault("sidecar_keys", [])
        if item.get("key") not in media["sidecar_keys"]:
            media["sidecar_keys"].append(item.get("key"))


def _i360_lrv_media_relative_path(relative_path: str) -> str | None:
    """Return the matching INSV relative path for a conventional LRV proxy name."""

    path = Path(relative_path)
    stem = path.stem
    if path.suffix.lower() != ".lrv" or not stem.startswith("LRV_"):
        return None
    media_stem = "VID_" + stem[4:].replace("_01_", "_00_", 1)
    return (path.parent / f"{media_stem}.insv").as_posix()


def group_path(relative_path: str) -> str:
    """Collapse a relative object path into the grouping key for one capture set."""
    parts = [part for part in Path(relative_path).parts if part not in {"", "."}]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    source = parts[0].lower()
    if source == "i360" and Path(relative_path).suffix.lower() in {".insv", ".lrv"}:
        match = I360_CAPTURE_RE.match(Path(relative_path).name)
        if match:
            capture_key = f"{match.group('date')}_{match.group('time')}_{match.group('seq')}"
            return "/".join([*parts[:-1], capture_key])
        return relative_path
    if source in {"m3m", "mini"}:
        for index, part in enumerate(parts[1:], start=1):
            if DJI_SET_RE.match(part):
                return "/".join(parts[: index + 1])
        if "DCIM" in parts:
            dcim_index = parts.index("DCIM")
            return "/".join(parts[: min(len(parts), dcim_index + 2)])
    parent = str(Path(relative_path).parent)
    return "" if parent == "." else parent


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
    block_segment = _segment(block_id or REVIEW_BLOCK)
    date_segment = _segment(capture_date or UNKNOWN_DATE)
    source_segment = _segment(source)
    set_segment = _segment(set_name)
    destination_prefix = (
        f"{sorted_prefix.strip('/')}/{block_segment}/{date_segment}/"
        f"{source_segment}/{set_segment}/"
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


def _candidate_block_id(spatial_assignment: Mapping[str, object] | None) -> str | None:
    """Return the block ID that is safe to use for an automated sorting candidate."""

    if not spatial_assignment:
        return None
    if spatial_assignment.get("assignment_confidence") not in {"high", "medium"}:
        return None
    block_id = spatial_assignment.get("block_id")
    return str(block_id) if block_id else None


def _capture_date(
    files: Sequence[Mapping[str, Any]],
    relative_set_path: str,
    members: list[SortedMediaObject],
) -> dict[str, str | None]:
    """Infer the best capture date from path, filename, or S3 timestamps."""
    folder_date = _date_from_path(relative_set_path)
    if folder_date:
        return {"capture_date": folder_date, "source": "path"}
    filename_dates = [
        date_value
        for item in files
        for date_value in [
            unsorted_intake_metadata.date_from_filename_metadata(item["filename_metadata"])
        ]
        if item["filename_metadata"].get("date_token") and date_value is not None
    ]
    if filename_dates:
        return {"capture_date": sorted(filename_dates)[0], "source": "filename"}
    latest = latest_timestamp(members, lambda item: item.last_modified)
    if latest:
        return {"capture_date": latest[:10], "source": "s3_last_modified"}
    return {"capture_date": None, "source": None}


def _date_from_path(relative_set_path: str) -> str | None:
    """Extract a normalized capture date from a dated path segment."""
    for part in Path(relative_set_path).parts:
        if DATE_FOLDER_RE.match(part):
            fields = re.split(r"[-_]", part)
            return f"{int(fields[0]):04d}-{int(fields[1]):02d}-{int(fields[2]):02d}"
    return None


def _source_from_path(relative_set_path: str) -> str:
    """Infer the capture source from the leading relative path segment."""
    parts = [part for part in Path(relative_set_path).parts if part not in {"", "."}]
    if not parts:
        return "unknown"
    first = parts[0].lower()
    if first in {"i360", "m3m", "mini"}:
        return first
    return "unknown"


def _set_name(relative_set_path: str) -> str:
    """Return the human-facing set name for a relative set path."""
    name = Path(relative_set_path).name
    return name or "unknown"


def _set_id(
    source: str,
    capture_date: str | None,
    set_name: str,
    relative_set_path: str,
) -> str:
    """Build a stable slug identifier for one unsorted media set."""
    base = "-".join([source or "unknown", capture_date or "unknown-date", set_name])
    slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    if slug:
        return slug
    return re.sub(r"[^a-z0-9]+", "-", relative_set_path.lower()).strip("-") or "unsorted-set"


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
    return Path(key).name not in IGNORED_OBJECT_NAMES


def _segment(value: str) -> str:
    """Sanitize one destination path segment for the proposed sorted prefix."""
    clean = re.sub(r"[^\w.-]+", "_", value.strip())
    clean = clean.strip(".")
    return clean or "unknown"
