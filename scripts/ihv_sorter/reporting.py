"""Plaintext report formatting helpers for the unsorted-media sorter.

The helpers in this module build the human-readable report text for each set and its
range-based summaries.
"""

from __future__ import annotations

from typing import Any

from ihv_sorter.kml_blocks import UNKNOWN_BLOCK
from ihv_sorter.report_sections import (
    build_assignment_evidence_line,
    build_filename_chunk_report_lines,
    build_gps_seam_report_line,
    build_report_range_section_lines,
    build_set_created_hint_line,
    build_set_created_report_lines,
    build_video_point_chunk_report_lines,
    format_report_range_line,
)


def build_failed_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for a set that failed during processing."""
    error_text = " ".join(str(set_record.get("error") or "").split()) or "unknown error"
    lines = [f"Set: {set_record['set']}", "Status: failed"]

    timestamp = str(set_record.get("timestamp") or "")
    if timestamp:
        lines.append(f"Timestamp: {timestamp}")

    source = str(set_record.get("source") or "")
    if source:
        lines.append(f"Source: {source}")

    mode = str(set_record.get("mode") or "")
    if mode:
        lines.append(f"Mode: {mode}")

    lines.append(f"Error: {error_text}")
    return lines


def build_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the plaintext report lines for a single set.

    Args:
        set_record: Structured set report payload.

    Returns:
        Complete plaintext lines for the set report.
    """
    if str(set_record.get("status") or "").lower() == "failed":
        return build_failed_set_report_lines(set_record)

    lines = [f"Set: {set_record['set']}"]
    lines.extend(build_set_created_report_lines(set_record))
    lines.append(f"Assigned blocks: {set_record['assigned_blocks']}")
    lines.append(f"Primary block: {set_record['primary_block']}")
    lines.append(f"Files analyzed: {set_record['files_analyzed']}")

    routing_note = str(set_record.get("routing_note") or "")
    if routing_note:
        lines.append(f"Routing note: {routing_note}")

    gps_warnings = set_record.get("gps_warnings")
    if isinstance(gps_warnings, list):
        for warning in gps_warnings:
            warning_text = " ".join(str(warning).split())
            if warning_text:
                lines.append(f"GPS warning: {warning_text}")

    assignment_evidence = build_assignment_evidence_line(set_record)
    if assignment_evidence is not None:
        lines.append(assignment_evidence)

    nearest_unknown_block = set_record.get("nearest_unknown_block")
    if isinstance(nearest_unknown_block, dict):
        nb_block = nearest_unknown_block.get("block") or "?"
        nb_dist = nearest_unknown_block.get("dist_m")
        if nb_dist is not None:
            lines.append(f"Nearest block for unknown GPS: {nb_block} (~{nb_dist} m)")

    waypoint_1 = set_record.get("waypoint_1")
    if isinstance(waypoint_1, dict):
        has_gps = bool(waypoint_1.get("has_gps"))
        in_zone = waypoint_1.get("in_zone")
        if not has_gps:
            lines.append("Waypoint 1?: false (no GPS)")
        elif in_zone:
            lines.append("Waypoint 1?: true")
        else:
            lines.append("Waypoint 1?: false")

    start_pos = set_record.get("start_position")
    if isinstance(start_pos, dict):
        sp_lon = start_pos.get("lon")
        sp_lat = start_pos.get("lat")
        sp_block = start_pos.get("block") or UNKNOWN_BLOCK
        sp_file = start_pos.get("file") or ""
        sp_file_suffix = f" [{sp_file}]" if sp_file else ""
        lines.append(f"Start position: {sp_lon}, {sp_lat} ({sp_block}){sp_file_suffix}")

    end_pos = set_record.get("end_position")
    if isinstance(end_pos, dict):
        ep_lon = end_pos.get("lon")
        ep_lat = end_pos.get("lat")
        ep_block = end_pos.get("block") or UNKNOWN_BLOCK
        ep_file = end_pos.get("file") or ""
        ep_file_suffix = f" [{ep_file}]" if ep_file else ""
        lines.append(f"End position: {ep_lon}, {ep_lat} ({ep_block}){ep_file_suffix}")

    lines.append(f"Destination: {set_record['destination']}")
    lines.extend(build_filename_chunk_report_lines(set_record))

    gps_seam_line = build_gps_seam_report_line(set_record)
    if gps_seam_line is not None:
        lines.append(gps_seam_line)

    lines.extend(build_video_point_chunk_report_lines(set_record))
    return lines


__all__ = [
    "build_assignment_evidence_line",
    "build_filename_chunk_report_lines",
    "build_gps_seam_report_line",
    "build_report_range_section_lines",
    "build_failed_set_report_lines",
    "build_set_created_hint_line",
    "build_set_created_report_lines",
    "build_set_report_lines",
    "build_video_point_chunk_report_lines",
    "format_report_range_line",
]
