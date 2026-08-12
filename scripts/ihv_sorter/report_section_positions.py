"""Plaintext start/end position report-line rendering for sorter set reports."""

from __future__ import annotations

from typing import Any

from scripts.ihv_sorter.field_extraction import as_dict, text_field
from scripts.ihv_sorter.block_hit_summaries import UNKNOWN_BLOCK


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


__all__ = [
    "build_set_position_report_line",
    "build_set_position_report_lines",
]
