"""Aggregate metadata-extractor status records for report payloads."""

from __future__ import annotations

from collections.abc import Mapping as _Mapping, Sequence as _Sequence
from typing import Any as _Any


def extractor_output_summary(
    files: _Sequence[_Mapping[str, _Any]],
) -> dict[str, _Any]:
    """Aggregate extractor-output statuses across file records.

    Args:
        files: Intake or sorted-report file records with optional extractor output lists.

    Returns:
        Stable counts by status and tool, with the total derived from status counts.
    """

    by_tool: dict[str, dict[str, int]] = {}
    by_status: dict[str, int] = {}
    for item in files:
        for output in item.get("extractor_outputs", []):
            if not isinstance(output, _Mapping):
                continue
            tool = str(output.get("tool") or "unknown")
            status = str(output.get("status") or "unknown")
            by_status[status] = by_status.get(status, 0) + 1
            tool_counts = by_tool.setdefault(tool, {})
            tool_counts[status] = tool_counts.get(status, 0) + 1
    return {
        "output_count": sum(by_status.values()),
        "by_status": dict(sorted(by_status.items())),
        "by_tool": {
            tool: dict(sorted(counts.items())) for tool, counts in sorted(by_tool.items())
        },
    }


__all__ = ["extractor_output_summary"]
