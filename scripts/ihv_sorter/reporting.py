"""Plaintext report formatting helpers for the unsorted-media sorter.

The helpers in this module build the human-readable report text for each set and its
range-based summaries.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ihv_sorter.field_extraction import as_dict, int_field, text_field


def build_set_created_hint_line(
    label: str,
    value: str,
    *,
    file_name: str = "",
    source: str = "",
) -> str | None:
    """Build a single hint line for a resolved set-created value.

    Args:
        label: Label for the line.
        value: Resolved value to display.
        file_name: Optional source file name.
        source: Optional source label.

    Returns:
        A formatted hint line or ``None`` when ``value`` is empty.
    """
    if not value:
        return None

    parts = [value]
    if file_name:
        parts.append(f"from {file_name}")
    if source:
        parts.append(f"via {source}")
    return f"{label}: {' | '.join(parts)}"


def build_set_created_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for the resolved set-created date.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines describing how the set-created date was resolved.
    """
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
    """Format one range line while preserving singular and plural wording.

    Args:
        start: Range start value.
        end: Range end value.
        block: Block label for the range.
        count: Number of items in the range.
        single_range_prefix: Prefix when the range collapses to one value.
        multi_range_prefix: Prefix when the range spans multiple values.
        singular_unit: Unit label when count is one.
        plural_unit: Unit label when count is plural.
        range_separator: Text used between start and end when they differ.
        destination: Optional destination suffix.

    Returns:
        A formatted plaintext report line.
    """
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
    """Build one report section from a sequence of contiguous range records.

    Args:
        title: Section heading for the report block.
        ranges: Structured range records to format.
        start_value: Callback that extracts the start value from one range record.
        end_value: Callback that extracts the end value from one range record.
        single_range_prefix: Prefix used when the range collapses to one value.
        multi_range_prefix: Prefix used when the range spans multiple values.
        singular_unit: Singular unit label for the count.
        plural_unit: Plural unit label for the count.
        include_when_empty: Whether to emit the section title when there are no ranges.
        range_separator: Text used between start and end when they differ.
        destination_value: Optional callback that extracts a destination suffix.

    Returns:
        Plaintext lines for the section, or an empty list when omitted.
    """
    section_ranges = ranges or []
    if not section_ranges and not include_when_empty:
        return []

    lines = [title]
    for raw_range in section_ranges:
        range_record = as_dict(raw_range)
        destination = ""
        if destination_value is not None:
            destination = destination_value(range_record)
        lines.append(
            format_report_range_line(
                start=start_value(range_record),
                end=end_value(range_record),
                block=text_field(range_record, "block", default="UNKNOWN"),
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
    """Build the assignment-evidence summary line.

    Args:
        set_record: Structured set report payload.

    Returns:
        A summary line or ``None`` when no assignment stats exist.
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


def build_filename_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the filename-chunk section for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines for filename-derived chunks.
    """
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
    """Build the GPS seam summary line when a seam is detected.

    Args:
        set_record: Structured set report payload.

    Returns:
        A seam summary line or ``None`` when no seam was detected.
    """
    gps_seam_info = as_dict(set_record.get("gps_seam"))
    if not gps_seam_info.get("detected"):
        return None

    seam = as_dict(gps_seam_info.get("seam_transition"))
    before_block = text_field(seam, "before_block", default="UNKNOWN")
    after_block = text_field(seam, "after_block", default="UNKNOWN")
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
    """Build the video-point chunk section for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Plaintext lines for video point chunks, or an empty list.
    """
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
        sp_block = start_pos.get("block") or "UNKNOWN"
        sp_file = start_pos.get("file") or ""
        sp_file_suffix = f" [{sp_file}]" if sp_file else ""
        lines.append(
            f"Start position: {sp_lon}, {sp_lat} ({sp_block}){sp_file_suffix}"
        )

    end_pos = set_record.get("end_position")
    if isinstance(end_pos, dict):
        ep_lon = end_pos.get("lon")
        ep_lat = end_pos.get("lat")
        ep_block = end_pos.get("block") or "UNKNOWN"
        ep_file = end_pos.get("file") or ""
        ep_file_suffix = f" [{ep_file}]" if ep_file else ""
        lines.append(
            f"End position: {ep_lon}, {ep_lat} ({ep_block}){ep_file_suffix}"
        )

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
