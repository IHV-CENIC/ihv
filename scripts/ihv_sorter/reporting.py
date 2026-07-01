"""Plaintext set-report rendering for the unsorted-media sorter.

This module owns complete human-readable set report records. Lower-level subsection builders
live in :mod:`ihv_sorter.report_sections`.
"""

from __future__ import annotations

from typing import Any

from ihv_sorter import report_sections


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
    lines.extend(report_sections.build_set_created_report_lines(set_record))
    lines.append(f"Assigned blocks: {set_record['assigned_blocks']}")
    lines.append(f"Primary block: {set_record['primary_block']}")
    lines.append(f"Files analyzed: {set_record['files_analyzed']}")
    lines.extend(report_sections.build_routing_detail_report_lines(set_record))
    lines.extend(report_sections.build_set_position_report_lines(set_record))

    lines.append(f"Destination: {set_record['destination']}")
    lines.extend(report_sections.build_filename_chunk_report_lines(set_record))

    gps_seam_line = report_sections.build_gps_seam_report_line(set_record)
    if gps_seam_line is not None:
        lines.append(gps_seam_line)

    lines.extend(report_sections.build_video_point_chunk_report_lines(set_record))
    return lines


__all__ = [
    "build_failed_set_report_lines",
    "build_set_report_lines",
]
