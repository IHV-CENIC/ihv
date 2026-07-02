"""Plaintext failed-set report-line rendering for sorter set reports."""

from __future__ import annotations

from typing import Any


def build_failed_set_report_lines(set_record: dict[str, Any]) -> list[str]:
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


__all__ = ["build_failed_set_report_lines"]
