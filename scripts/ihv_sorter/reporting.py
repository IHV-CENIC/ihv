"""Plaintext set-report rendering for the unsorted-media sorter.

This module owns complete human-readable set report records. Specialized subsection builders
live in the ``report_section_*`` modules so each plaintext report group has one owner.

Only :func:`build_set_report_lines` is public here; the subsection modules remain private
implementation dependencies.
"""

from __future__ import annotations

from typing import Any

import scripts.ihv_sorter.report_section_chunks as _report_section_chunks
import scripts.ihv_sorter.report_section_failed_set as _report_section_failed_set
import scripts.ihv_sorter.report_section_gps_seam as _report_section_gps_seam
import scripts.ihv_sorter.report_section_positions as _report_section_positions
import scripts.ihv_sorter.report_section_routing_detail as _report_section_routing_detail
import scripts.ihv_sorter.report_section_set_created as _report_section_set_created


def build_set_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the plaintext report lines for a single set.

    Args:
        set_record: Structured set report payload.

    Returns:
        Complete plaintext lines for the set report.
    """
    if str(set_record.get("status") or "").lower() == "failed":
        return _report_section_failed_set.build_failed_set_report_lines(set_record)

    lines = [f"Set: {set_record['set']}"]
    lines.extend(_report_section_set_created.build_set_created_report_lines(set_record))
    lines.append(f"Assigned blocks: {set_record['assigned_blocks']}")
    lines.append(f"Primary block: {set_record['primary_block']}")
    lines.append(f"Files analyzed: {set_record['files_analyzed']}")
    lines.extend(_report_section_routing_detail.build_routing_detail_report_lines(set_record))
    lines.extend(_report_section_positions.build_set_position_report_lines(set_record))

    lines.append(f"Destination: {set_record['destination']}")
    lines.extend(_report_section_chunks.build_filename_chunk_report_lines(set_record))

    gps_seam_line = _report_section_gps_seam.build_gps_seam_report_line(set_record)
    if gps_seam_line is not None:
        lines.append(gps_seam_line)

    lines.extend(_report_section_chunks.build_video_point_chunk_report_lines(set_record))
    return lines


__all__ = [
    "build_set_report_lines",
]
