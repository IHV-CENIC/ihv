"""Render complete plaintext set records for the unsorted-media sorter.

Own failure records, date provenance, routing evidence, waypoint status, positions,
and GPS seam text. The range formatter retains filename and video-point sections.
Only build_set_report_lines is public.
"""

from __future__ import annotations

from typing import Any

from ingestion.sorter.field_extraction import (
    as_dict as _as_dict,
    int_field as _int_field,
    text_field as _text_field,
)
from ingestion.spatial.blocks.hit_summaries import UNKNOWN_BLOCK as _UNKNOWN_BLOCK

import ingestion.sorter.reports.plaintext_chunks as _report_section_chunks


def build_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the plaintext report lines for a single set.

    Args:
        set_record: Structured set report payload.

    Returns:
        Complete plaintext lines for the set report.
    """
    if str(set_record.get("status") or "").lower() == "failed":
        return _build_failed_set_report_lines(set_record)

    lines = [f"Set: {set_record['set']}"]
    lines.extend(_build_set_created_report_lines(set_record))
    lines.append(f"Assigned blocks: {set_record['assigned_blocks']}")
    lines.append(f"Primary block: {set_record['primary_block']}")
    lines.append(f"Files analyzed: {set_record['files_analyzed']}")
    lines.extend(_build_routing_detail_report_lines(set_record))
    lines.extend(_build_set_position_report_lines(set_record))

    lines.append(f"Destination: {set_record['destination']}")
    lines.extend(_report_section_chunks.build_filename_chunk_report_lines(set_record))

    gps_seam_line = _build_gps_seam_report_line(set_record)
    if gps_seam_line is not None:
        lines.append(gps_seam_line)

    lines.extend(_report_section_chunks.build_video_point_chunk_report_lines(set_record))
    return lines


def _build_failed_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for a set that failed during processing.

    Args:
        set_record: Structured failed set report payload with ``set`` and ``error`` fields,
            plus optional timestamp, source, and mode context.

    Returns:
        Complete plaintext lines for the failed set record.
    """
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


def _build_gps_seam_report_line(set_record: dict[str, Any]) -> str | None:
    """Format seam blocks and available timestamp and GPS transition details.

    Args:
        set_record: Set report carrying optional seam and transition metadata.

    Returns:
        One plaintext seam line, or None when the report has no detected seam."""
    gps_seam_info = _as_dict(set_record.get("gps_seam"))
    if not gps_seam_info.get("detected"):
        return None

    seam = _as_dict(gps_seam_info.get("seam_transition"))
    before_block = _text_field(seam, "before_block", default=_UNKNOWN_BLOCK)
    after_block = _text_field(seam, "after_block", default=_UNKNOWN_BLOCK)
    before_end = _text_field(seam, "before_end")
    after_start = _text_field(seam, "after_start")
    line = f"GPS seam detected: {before_block} -> {after_block}"
    if before_end or after_start:
        line += f" between {before_end} and {after_start}"

    analysis = _as_dict(gps_seam_info.get("seam_analysis"))
    ts_before = _text_field(analysis, "timestamp_seam_before")
    ts_after = _text_field(analysis, "timestamp_seam_after")
    ts_gap = analysis.get("timestamp_gap_s")
    gps_before = _text_field(analysis, "gps_seam_before")
    gps_after = _text_field(analysis, "gps_seam_after")
    gps_dist = analysis.get("gps_distance_m")
    if ts_gap is not None and ts_before and ts_after:
        line += f"; timestamp seam {ts_before} -> {ts_after} ({ts_gap}s)"
    if gps_dist is not None and gps_before and gps_after:
        line += f"; GPS seam {gps_before} -> {gps_after} ({gps_dist}m)"
    return line


def _build_set_position_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build start and end position lines for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Position lines in report order, omitting missing position payloads.
    """
    lines: list[str] = []
    start_line = _build_set_position_report_line(
        "Start position",
        set_record.get("start_position"),
    )
    if start_line is not None:
        lines.append(start_line)

    end_line = _build_set_position_report_line("End position", set_record.get("end_position"))
    if end_line is not None:
        lines.append(end_line)
    return lines


def _build_set_position_report_line(label: str, position: object) -> str | None:
    """Build one start or end position line.

    Args:
        label: Prefix for the report line.
        position: Position payload with ``lon``, ``lat``, ``block``, and optional ``file``.

    Returns:
        A formatted position line, or ``None`` when the payload is absent.
    """
    position_info = _as_dict(position)
    if not position_info:
        return None

    lon = position_info.get("lon")
    lat = position_info.get("lat")
    block = _text_field(position_info, "block", default=_UNKNOWN_BLOCK)
    file_name = _text_field(position_info, "file")
    file_suffix = f" [{file_name}]" if file_name else ""
    return f"{label}: {lon}, {lat} ({block}){file_suffix}"


def _build_assignment_evidence_line(set_record: dict[str, Any]) -> str | None:
    """Build the assignment-evidence summary line.

    Args:
        set_record: Structured set report payload that may contain an ``assignment_stats``
            dictionary.

    Returns:
        A summary line with direct, inferred, and unknown assignment counts, or ``None`` when
        assignment statistics are absent.
    """
    assignment_stats = set_record.get("assignment_stats")
    if not isinstance(assignment_stats, dict):
        return None

    direct_assignments = _int_field(assignment_stats, "direct_assignments")
    inferred_assignments = _int_field(assignment_stats, "inferred_assignments")
    unknown_assignments = _int_field(assignment_stats, "unknown_assignments")
    return (
        "Assignment evidence: "
        f"{direct_assignments} direct, "
        f"{inferred_assignments} inferred, "
        f"{unknown_assignments} unknown"
    )


def _build_routing_detail_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build routing, GPS-warning, assignment, and waypoint detail lines.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines that describe routing context before destination output.
    """
    lines: list[str] = []

    routing_note = _text_field(set_record, "routing_note")
    if routing_note:
        lines.append(f"Routing note: {routing_note}")

    gps_warnings = set_record.get("gps_warnings")
    if isinstance(gps_warnings, list):
        for warning in gps_warnings:
            warning_text = " ".join(str(warning).split())
            if warning_text:
                lines.append(f"GPS warning: {warning_text}")

    assignment_evidence = _build_assignment_evidence_line(set_record)
    if assignment_evidence is not None:
        lines.append(assignment_evidence)

    nearest_unknown_line = _build_nearest_unknown_block_report_line(set_record)
    if nearest_unknown_line is not None:
        lines.append(nearest_unknown_line)

    waypoint_line = _build_waypoint_1_report_line(set_record)
    if waypoint_line is not None:
        lines.append(waypoint_line)

    return lines


def _build_nearest_unknown_block_report_line(set_record: dict[str, Any]) -> str | None:
    """Build the nearest-block hint for unknown GPS assignments.

    Args:
        set_record: Structured set report payload.

    Returns:
        A nearest-block line, or ``None`` when no distance payload is present.
    """
    nearest_unknown_block = _as_dict(set_record.get("nearest_unknown_block"))
    nb_dist = nearest_unknown_block.get("dist_m")
    if nb_dist is None:
        return None

    nb_block = _text_field(nearest_unknown_block, "block", default="?")
    return f"Nearest block for unknown GPS: {nb_block} (~{nb_dist} m)"


def _build_waypoint_1_report_line(set_record: dict[str, Any]) -> str | None:
    """Build the waypoint-1 status line for M3M records.

    Args:
        set_record: Structured set report payload.

    Returns:
        The waypoint-1 status line, or ``None`` when the payload is absent.
    """
    waypoint_1 = _as_dict(set_record.get("waypoint_1"))
    if not waypoint_1:
        return None

    if not bool(waypoint_1.get("has_gps")):
        return "Waypoint 1?: false (no GPS)"
    if waypoint_1.get("in_zone"):
        return "Waypoint 1?: true"
    return "Waypoint 1?: false"


def _build_set_created_hint_line(
    label: str,
    value: str,
    *,
    file_name: str = "",
    source: str = "",
) -> str | None:
    """Build a single hint line for a resolved set-created value.

    Args:
        label: Report label for the hint source.
        value: Resolved date value to display.
        file_name: Optional source file that supplied the hint.
        source: Optional metadata or storage source label.

    Returns:
        One plaintext hint line, or ``None`` when ``value`` is empty.
    """
    if not value:
        return None

    parts = [value]
    if file_name:
        parts.append(f"from {file_name}")
    if source:
        parts.append(f"via {source}")
    return f"{label}: {' | '.join(parts)}"


def _build_set_created_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for the resolved set-created date.

    Args:
        set_record: Structured set report payload with ``set_date`` and optional
            ``set_created`` provenance fields.

    Returns:
        Set-created summary lines in report order, including provenance hints and a discrepancy
        note when present.
    """
    set_created_info = _as_dict(set_record.get("set_created"))
    resolved_via = _text_field(set_created_info, "resolved_via")
    if resolved_via:
        lines = [f"Set created: {set_record['set_date']} | via {resolved_via}"]
    else:
        lines = [f"Set created: {set_record['set_date']}"]

    metadata_line = _build_set_created_hint_line(
        "Set created metadata",
        _text_field(set_created_info, "metadata_date"),
        file_name=_text_field(set_created_info, "metadata_file"),
        source=_text_field(set_created_info, "metadata_source"),
    )
    if metadata_line is not None:
        lines.append(metadata_line)

    filename_line = _build_set_created_hint_line(
        "Set created filename hint",
        _text_field(set_created_info, "filename_date"),
        file_name=_text_field(set_created_info, "filename_file"),
    )
    if filename_line is not None:
        lines.append(filename_line)

    last_modified_line = _build_set_created_hint_line(
        "Set created last-modified hint",
        _text_field(set_created_info, "last_modified_date"),
        file_name=_text_field(set_created_info, "last_modified_file"),
        source=_text_field(set_created_info, "last_modified_source"),
    )
    if last_modified_line is not None:
        lines.append(last_modified_line)

    discrepancy_note = _text_field(set_created_info, "discrepancy_note")
    if discrepancy_note:
        lines.append(f"Date discrepancy: {discrepancy_note}")
    return lines


__all__ = ["build_set_report_lines"]
