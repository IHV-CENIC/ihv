"""Plaintext set-created report-line rendering for sorter set reports."""

from __future__ import annotations

from typing import Any

from scripts.ihv_sorter.field_extraction import as_dict, text_field


def build_set_created_hint_line(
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


def build_set_created_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the report lines for the resolved set-created date.

    Args:
        set_record: Structured set report payload with ``set_date`` and optional
            ``set_created`` provenance fields.

    Returns:
        Set-created summary lines in report order, including provenance hints and a discrepancy
        note when present.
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


__all__ = [
    "build_set_created_hint_line",
    "build_set_created_report_lines",
]
