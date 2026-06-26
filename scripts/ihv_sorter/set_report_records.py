"""Structured payload helpers for unsorted-media sorter set reports."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ihv_sorter.kml_blocks import UNKNOWN_BLOCK
from ihv_sorter.models import FileAssignment, MediaSet
from ihv_sorter.set_date_resolution import SetDateInfo
from ihv_sorter.set_report_ranges import compress_value_ranges

GPS_ASSIGNMENT_REPORT_VERSION = 3


def format_nearest_block_tag(block: str, dist_m: float) -> str:
    """Format a nearest-block review tag for GPS points outside polygons."""
    return f"{block} ({round(dist_m)}m)"


def _nearest_assignment_block(
    assignments: Iterable[FileAssignment],
) -> tuple[str, float] | None:
    """Return the nearest block and distance across assignment metadata."""
    best: tuple[str, float] | None = None
    for assignment in assignments:
        if assignment.nearest_block is None or assignment.nearest_block_dist_m is None:
            continue
        if best is None or assignment.nearest_block_dist_m < best[1]:
            best = (assignment.nearest_block, assignment.nearest_block_dist_m)
    return best


def _nearest_block_display_payload(
    nearest_block: tuple[str, float],
    *,
    include_display: bool = True,
) -> dict[str, Any]:
    """Build report fields for a nearest-block review tag."""
    block, dist_m = nearest_block
    payload: dict[str, Any] = {
        "nearest_block": block,
        "nearest_block_dist_m": round(dist_m),
    }
    if include_display:
        payload["block_display"] = format_nearest_block_tag(block, dist_m)
    return payload


def build_destination_path(
    media_set: MediaSet,
    block_label: str,
    set_date: str,
    *,
    file_name: str | None = None,
) -> str:
    """Build the destination path for a set or chunk."""
    source = media_set.source.upper()
    block = block_label if block_label else UNKNOWN_BLOCK
    if media_set.mode == "folder-set":
        leaf = media_set.set_path.name
    elif media_set.mode == "mini-timestamp-set" and file_name is None:
        leaf = media_set.set_path.name
    else:
        leaf = file_name or media_set.media_files[0].name
    return f"IHV_BLOCKS/{block}/{set_date}/{source}/{leaf}"


def build_filename_chunk_records(
    media_set: MediaSet,
    assignments: list[FileAssignment],
    *,
    set_date: str,
) -> list[dict[str, Any]]:
    """Build filename-chunk records for a set report."""
    records: list[dict[str, Any]] = []
    for start_idx, end_idx, block, count in compress_value_ranges(
        assignments,
        get_value=lambda assignment: assignment.dominant_block,
    ):
        chunk: dict[str, Any] = {
            "start": assignments[start_idx - 1].file_name,
            "end": assignments[end_idx - 1].file_name,
            "block": block,
            "count": count,
            "destination": build_destination_path(
                media_set,
                block,
                set_date,
                file_name=assignments[start_idx - 1].file_name,
            ),
        }
        if block == UNKNOWN_BLOCK:
            chunk_assignments = assignments[start_idx - 1 : end_idx]
            nearest_block = _nearest_assignment_block(chunk_assignments)
            if nearest_block is not None:
                chunk.update(
                    _nearest_block_display_payload(
                        nearest_block,
                        include_display=any(
                            assignment.point_count > 0 for assignment in chunk_assignments
                        ),
                    )
                )
        records.append(chunk)
    return records


def build_video_point_chunk_records(assignments: list[FileAssignment]) -> list[dict[str, Any]]:
    """Build video-point chunk records for a set report."""
    if not assignments:
        return []

    nearest_block = None
    if assignments[0].point_count > 0:
        nearest_block = _nearest_assignment_block(assignments[:1])

    records: list[dict[str, Any]] = []
    for start_idx, end_idx, block, count in compress_value_ranges(
        assignments[0].point_blocks,
        get_value=lambda label: label,
    ):
        record: dict[str, Any] = {
            "start": start_idx,
            "end": end_idx,
            "block": block,
            "count": count,
        }
        if block == UNKNOWN_BLOCK and nearest_block is not None:
            record.update(_nearest_block_display_payload(nearest_block))
        records.append(record)
    return records


def build_set_position_records(
    assignments: list[FileAssignment],
    *,
    skip_first_for_start: bool = False,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return start and end position records from the GPS-bearing assignments."""
    gps_assignments = [
        assignment for assignment in assignments if assignment.gps_point is not None
    ]
    if not gps_assignments:
        return None, None

    start_idx = 1 if skip_first_for_start and len(gps_assignments) > 1 else 0
    start_assignment = gps_assignments[start_idx]
    end_assignment = gps_assignments[-1]

    def _position_record(assignment: FileAssignment) -> dict[str, Any]:
        """Build a position record dict from a single file assignment."""
        lon, lat = assignment.gps_point
        return {
            "file": assignment.file_name,
            "lon": lon,
            "lat": lat,
            "block": assignment.dominant_block,
        }

    return _position_record(start_assignment), _position_record(end_assignment)


def empty_set_created_record() -> dict[str, Any]:
    """Build the default nested ``set_created`` payload for set report records."""
    return {
        "date": "",
        "resolved_via": "",
        "metadata_date": "",
        "metadata_source": "",
        "metadata_file": "",
        "filename_date": "",
        "filename_source": "",
        "filename_file": "",
        "last_modified_date": "",
        "last_modified_source": "",
        "last_modified_file": "",
        "discrepancy_note": "",
    }


def build_set_created_record(set_date_info: SetDateInfo) -> dict[str, Any]:
    """Build the resolved nested ``set_created`` payload for one set."""
    return {
        "date": set_date_info.created_date,
        "resolved_via": set_date_info.resolved_via,
        "metadata_date": set_date_info.metadata_date,
        "metadata_source": set_date_info.metadata_source,
        "metadata_file": set_date_info.metadata_file,
        "filename_date": set_date_info.filename_date,
        "filename_source": set_date_info.filename_source,
        "filename_file": set_date_info.filename_file,
        "last_modified_date": set_date_info.last_modified_date,
        "last_modified_source": set_date_info.last_modified_source,
        "last_modified_file": set_date_info.last_modified_file,
        "discrepancy_note": set_date_info.discrepancy_note,
    }


def build_base_set_report_record(unsorted_root: Path, media_set: MediaSet) -> dict[str, Any]:
    """Build the shared default shape for success and failure set reports."""
    set_rel = media_set.set_path.relative_to(unsorted_root).as_posix()
    return {
        "set": set_rel,
        "source": media_set.source,
        "mode": media_set.mode,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "assigned_blocks": UNKNOWN_BLOCK,
        "primary_block": UNKNOWN_BLOCK,
        "files_analyzed": 0,
        "set_date": "",
        "set_created": empty_set_created_record(),
        "destination": "",
        "routing_note": "",
        "gps_seam": None,
        "filename_chunks": [],
        "assignment_stats": {
            "direct_assignments": 0,
            "inferred_assignments": 0,
            "unknown_assignments": 0,
        },
        "inferred_assignments": 0,
        "nearest_unknown_block": None,
        "gps_assignment_version": GPS_ASSIGNMENT_REPORT_VERSION,
    }


def nearest_unknown_block_record(
    assignments: list[FileAssignment],
) -> dict[str, Any] | None:
    """Return the nearest-block payload for unknown assignments, if any."""
    nearest_unknown = _nearest_assignment_block(
        assignment
        for assignment in assignments
        if (
            assignment.dominant_block == UNKNOWN_BLOCK
            and assignment.point_count > 0
            and assignment.nearest_block is not None
            and assignment.nearest_block_dist_m is not None
        )
    )

    if nearest_unknown is None:
        return None
    return {"block": nearest_unknown[0], "dist_m": round(nearest_unknown[1])}
