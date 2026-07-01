"""Plaintext subsection builders for sorter report rendering."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ihv_sorter.field_extraction import as_dict, int_field, text_field
from ihv_sorter.kml_blocks import UNKNOWN_BLOCK


def build_set_created_hint_line(
    label: str,
    value: str,
    *,
    file_name: str = "",
    source: str = "",
) -> str | None:
    """Build a single hint line for a resolved set-created value."""
    if not value:
        return None

    parts = [value]
    if file_name:
        parts.append(f"from {file_name}")
    if source:
        parts.append(f"via {source}")
    return f"{label}: {' | '.join(parts)}"


def build_set_created_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for the resolved set-created date."""
    set_created_info = as_dict(set_record.get("set_created"))
    resolved_via = text_field(set_created_info, "resolved_via")
    if resolved_via:
        lines = [f"Set created: {set_record['set_date']} | via {resolved_via}"]
    else:
        lines = [f"Set created: {set_record['set_date']}"]

    metadata_line = build_set_created_hint_line(
        "Set created metadata",
        text_field(set_created_info, "metadata_date"),
        file_name=text_field(set_created_info, "metadata_file"),
        source=text_field(set_created_info, "metadata_source"),
    )
    if metadata_line is not None:
        lines.append(metadata_line)

    filename_line = build_set_created_hint_line(
        "Set created filename hint",
        text_field(set_created_info, "filename_date"),
        file_name=text_field(set_created_info, "filename_file"),
    )
    if filename_line is not None:
        lines.append(filename_line)

    last_modified_line = build_set_created_hint_line(
        "Set created last-modified hint",
        text_field(set_created_info, "last_modified_date"),
        file_name=text_field(set_created_info, "last_modified_file"),
        source=text_field(set_created_info, "last_modified_source"),
    )
    if last_modified_line is not None:
        lines.append(last_modified_line)

    discrepancy_note = text_field(set_created_info, "discrepancy_note")
    if discrepancy_note:
        lines.append(f"Date discrepancy: {discrepancy_note}")
    return lines


def format_report_range_line(
    *,
    start: object,
    end: object,
    block: str,
    count: int,
    single_range_prefix: str,
    multi_range_prefix: str,
    singular_unit: str,
    plural_unit: str,
    range_separator: str = "..",
    destination: str = "",
) -> str:
    """Format one range line while preserving singular and plural wording."""
    start_text = str(start)
    end_text = str(end)
    count_unit = singular_unit if count == 1 else plural_unit
    single_prefix = f"{single_range_prefix} " if single_range_prefix else ""
    multi_prefix = f"{multi_range_prefix} " if multi_range_prefix else ""
    if start_text == end_text:
        line = f"  - {single_prefix}{start_text} -> {block} ({count} {count_unit})"
    else:
        line = (
            f"  - {multi_prefix}{start_text}{range_separator}{end_text} -> {block} "
            f"({count} {count_unit})"
        )
    if destination:
        line += f" | {destination}"
    return line


def build_report_range_section_lines(
    title: str,
    ranges: list[dict[str, Any]] | None,
    *,
    start_value: Callable[[dict[str, Any]], object],
    end_value: Callable[[dict[str, Any]], object],
    single_range_prefix: str,
    multi_range_prefix: str,
    singular_unit: str,
    plural_unit: str,
    include_when_empty: bool = True,
    range_separator: str = "..",
    destination_value: Callable[[dict[str, Any]], str] | None = None,
) -> list[str]:
    """Build one report section from a sequence of contiguous range records."""
    section_ranges = ranges or []
    if not section_ranges and not include_when_empty:
        return []

    lines = [title]
    for raw_range in section_ranges:
        range_record = as_dict(raw_range)
        destination = ""
        if destination_value is not None:
            destination = destination_value(range_record)
        block_label = text_field(range_record, "block_display") or text_field(
            range_record,
            "block",
            default=UNKNOWN_BLOCK,
        )
        lines.append(
            format_report_range_line(
                start=start_value(range_record),
                end=end_value(range_record),
                block=block_label,
                count=int_field(range_record, "count"),
                single_range_prefix=single_range_prefix,
                multi_range_prefix=multi_range_prefix,
                singular_unit=singular_unit,
                plural_unit=plural_unit,
                range_separator=range_separator,
                destination=destination,
            )
        )
    return lines


def build_assignment_evidence_line(set_record: dict[str, Any]) -> str | None:
    """Build the assignment-evidence summary line."""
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


def build_set_position_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build start and end position lines for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Position lines in report order, omitting missing position payloads.
    """
    lines: list[str] = []
    start_line = build_set_position_report_line(
        "Start position",
        set_record.get("start_position"),
    )
    if start_line is not None:
        lines.append(start_line)

    end_line = build_set_position_report_line("End position", set_record.get("end_position"))
    if end_line is not None:
        lines.append(end_line)
    return lines


def build_set_position_report_line(label: str, position: object) -> str | None:
    """Build one start or end position line.

    Args:
        label: Prefix for the report line.
        position: Position payload with ``lon``, ``lat``, ``block``, and optional ``file``.

    Returns:
        A formatted position line, or ``None`` when the payload is absent.
    """
    position_info = as_dict(position)
    if not position_info:
        return None

    lon = position_info.get("lon")
    lat = position_info.get("lat")
    block = text_field(position_info, "block", default=UNKNOWN_BLOCK)
    file_name = text_field(position_info, "file")
    file_suffix = f" [{file_name}]" if file_name else ""
    return f"{label}: {lon}, {lat} ({block}){file_suffix}"


def build_filename_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the filename-chunk section for one set report."""
    return build_report_range_section_lines(
        "Filename chunks:",
        set_record.get("filename_chunks"),
        start_value=lambda chunk: text_field(chunk, "start"),
        end_value=lambda chunk: text_field(chunk, "end"),
        single_range_prefix="",
        multi_range_prefix="",
        singular_unit="file",
        plural_unit="files",
        range_separator=" .. ",
        destination_value=lambda chunk: text_field(chunk, "destination"),
    )


def build_gps_seam_report_line(set_record: dict[str, Any]) -> str | None:
    """Build the GPS seam summary line when a seam is detected."""
    gps_seam_info = as_dict(set_record.get("gps_seam"))
    if not gps_seam_info.get("detected"):
        return None

    seam = as_dict(gps_seam_info.get("seam_transition"))
    before_block = text_field(seam, "before_block", default=UNKNOWN_BLOCK)
    after_block = text_field(seam, "after_block", default=UNKNOWN_BLOCK)
    before_end = text_field(seam, "before_end")
    after_start = text_field(seam, "after_start")
    line = f"GPS seam detected: {before_block} -> {after_block}"
    if before_end or after_start:
        line += f" between {before_end} and {after_start}"

    analysis = as_dict(gps_seam_info.get("seam_analysis"))
    ts_before = text_field(analysis, "timestamp_seam_before")
    ts_after = text_field(analysis, "timestamp_seam_after")
    ts_gap = analysis.get("timestamp_gap_s")
    gps_before = text_field(analysis, "gps_seam_before")
    gps_after = text_field(analysis, "gps_seam_after")
    gps_dist = analysis.get("gps_distance_m")
    if ts_gap is not None and ts_before and ts_after:
        line += f"; timestamp seam {ts_before} -> {ts_after} ({ts_gap}s)"
    if gps_dist is not None and gps_before and gps_after:
        line += f"; GPS seam {gps_before} -> {gps_after} ({gps_dist}m)"
    return line


def build_video_point_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the video-point chunk section for one set report."""
    return build_report_range_section_lines(
        "Video point chunks:",
        set_record.get("video_point_chunks"),
        start_value=lambda point_range: int_field(point_range, "start"),
        end_value=lambda point_range: int_field(point_range, "end"),
        single_range_prefix="sample",
        multi_range_prefix="samples",
        singular_unit="sample",
        plural_unit="samples",
        include_when_empty=False,
    )
