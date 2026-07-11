"""Normalize values used by sorted-media tag-mismatch report cells.

The row builder owns report traversal and review-action decisions. This module owns the
side-effect-free coercion, percentage, block-count, and split-detail formatting shared by the
JSON, CSV, Markdown, and correction artifact paths.
"""

from __future__ import annotations

from typing import Any, Mapping


def mapping_value(value: Any) -> Mapping[str, Any]:
    """Return ``value`` when it is a mapping, otherwise an empty mapping."""

    return value if isinstance(value, Mapping) else {}


def text_value(value: Any) -> str:
    """Return a stripped string representation suitable for report cells."""

    return str(value or "").strip()


def format_percent(value: Any) -> str:
    """Return a one-decimal percentage string for a numeric report value."""

    if value == "":
        return ""
    return f"{float(value):.1f}%"


def block_counts(value: Any) -> dict[str, int]:
    """Return non-negative integer point counts keyed by normalized block name."""

    if not isinstance(value, Mapping):
        return {}
    counts: dict[str, int] = {}
    for key, count in value.items():
        block = text_value(key)
        parsed = positive_int(count)
        if block and parsed is not None:
            counts[block] = parsed
    return counts


def split_candidate_blocks(split_candidate: Mapping[str, Any]) -> str:
    """Render split-candidate block IDs as a comma-separated report cell."""

    blocks = split_candidate.get("blocks")
    if not isinstance(blocks, list):
        return ""
    return ", ".join(str(block) for block in blocks if str(block).strip())


def split_candidate_sections(split_candidate: Mapping[str, Any]) -> str:
    """Render split-candidate section counts and percentages as one report cell."""

    sections = split_candidate.get("sections")
    if not isinstance(sections, list):
        return ""
    cells: list[str] = []
    for section in sections:
        if not isinstance(section, Mapping):
            continue
        block = text_value(section.get("block_id"))
        count = positive_int(section.get("point_count"))
        percent = section.get("percent")
        if block and count is not None:
            cells.append(f"{block}: {count} pts ({percent}%)")
    return "; ".join(cells)


def positive_int(value: Any) -> int | None:
    """Return a non-negative integer, or ``None`` when ``value`` is not numeric."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def count_for_block(block_counts_value: Mapping[str, int], block: str) -> int | str:
    """Return the count for one block, or an empty cell when no block is selected."""

    return block_counts_value.get(block, "") if block else ""


def percent_for_block(
    block_counts_value: Mapping[str, int],
    block: str,
    total: int | None,
) -> float | str:
    """Return one block's percentage of the total point count."""

    if not block:
        return ""
    return percent(block_counts_value.get(block, 0), total)


def percent(count: int, total: int | None) -> float | str:
    """Return a rounded percentage, or an empty cell when the total is unavailable."""

    if not total:
        return ""
    return round((count / total) * 100, 1)


def ratio_percent(value: Any) -> float | str:
    """Convert a fractional ratio to a rounded percentage, or an empty cell if invalid."""

    try:
        ratio = float(value)
    except (TypeError, ValueError):
        return ""
    return round(ratio * 100, 1)


def block_percentages(
    block_counts_value: Mapping[str, int],
    point_count: int | None,
    unmatched_count: int,
) -> str:
    """Render sorted per-block and unmatched point percentages for a report cell."""

    if not point_count:
        return ""
    segments = [
        f"{block}: {count}/{point_count} ({format_percent(percent(count, point_count))})"
        for block, count in sorted(
            block_counts_value.items(),
            key=lambda item: (-item[1], item[0]),
        )
    ]
    if unmatched_count:
        segments.append(
            "unmatched: "
            f"{unmatched_count}/{point_count} "
            f"({format_percent(percent(unmatched_count, point_count))})"
        )
    return "; ".join(segments)


__all__ = [
    "block_counts",
    "block_percentages",
    "count_for_block",
    "format_percent",
    "mapping_value",
    "percent",
    "percent_for_block",
    "positive_int",
    "ratio_percent",
    "split_candidate_blocks",
    "split_candidate_sections",
    "text_value",
]
