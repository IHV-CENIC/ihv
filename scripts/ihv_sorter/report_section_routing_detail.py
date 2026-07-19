"""Plaintext routing-detail report-line rendering for sorter set reports."""

from __future__ import annotations

from typing import Any

from scripts.ihv_sorter.field_extraction import as_dict, int_field, text_field


def build_assignment_evidence_line(set_record: dict[str, Any]) -> str | None:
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

    direct_assignments = int_field(assignment_stats, "direct_assignments")
    inferred_assignments = int_field(assignment_stats, "inferred_assignments")
    unknown_assignments = int_field(assignment_stats, "unknown_assignments")
    return (
        "Assignment evidence: "
        f"{direct_assignments} direct, "
        f"{inferred_assignments} inferred, "
        f"{unknown_assignments} unknown"
    )


def build_routing_detail_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build routing, GPS-warning, assignment, and waypoint detail lines.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines that describe routing context before destination output.
    """
    lines: list[str] = []

    routing_note = text_field(set_record, "routing_note")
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

    nearest_unknown_line = build_nearest_unknown_block_report_line(set_record)
    if nearest_unknown_line is not None:
        lines.append(nearest_unknown_line)

    waypoint_line = build_waypoint_1_report_line(set_record)
    if waypoint_line is not None:
        lines.append(waypoint_line)

    return lines


def build_nearest_unknown_block_report_line(set_record: dict[str, Any]) -> str | None:
    """Build the nearest-block hint for unknown GPS assignments.

    Args:
        set_record: Structured set report payload.

    Returns:
        A nearest-block line, or ``None`` when no distance payload is present.
    """
    nearest_unknown_block = as_dict(set_record.get("nearest_unknown_block"))
    nb_dist = nearest_unknown_block.get("dist_m")
    if nb_dist is None:
        return None

    nb_block = text_field(nearest_unknown_block, "block", default="?")
    return f"Nearest block for unknown GPS: {nb_block} (~{nb_dist} m)"


def build_waypoint_1_report_line(set_record: dict[str, Any]) -> str | None:
    """Build the waypoint-1 status line for M3M records.

    Args:
        set_record: Structured set report payload.

    Returns:
        The waypoint-1 status line, or ``None`` when the payload is absent.
    """
    waypoint_1 = as_dict(set_record.get("waypoint_1"))
    if not waypoint_1:
        return None

    if not bool(waypoint_1.get("has_gps")):
        return "Waypoint 1?: false (no GPS)"
    if waypoint_1.get("in_zone"):
        return "Waypoint 1?: true"
    return "Waypoint 1?: false"


__all__ = [
    "build_assignment_evidence_line",
    "build_nearest_unknown_block_report_line",
    "build_routing_detail_report_lines",
    "build_waypoint_1_report_line",
]
