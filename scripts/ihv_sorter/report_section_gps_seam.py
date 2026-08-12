"""Plaintext GPS seam report-line rendering."""

from __future__ import annotations

from typing import Any

from scripts.ihv_sorter.field_extraction import as_dict, text_field
from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK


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


__all__ = ["build_gps_seam_report_line"]
