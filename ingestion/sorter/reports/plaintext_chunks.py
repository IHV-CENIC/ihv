"""Plaintext chunk-range report rendering for sorter set reports."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ingestion.sorter.field_extraction import as_dict, int_field, text_field
from ingestion.spatial.blocks.hit_summaries import UNKNOWN_BLOCK
from common.values.summary_values import format_count as _format_count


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
        start: First file name, sample index, or other display value in the range.
        end: Last file name, sample index, or other display value in the range.
        block: Block label to display for the range.
        count: Number of files or samples represented by the range.
        single_range_prefix: Prefix for single-value ranges.
        multi_range_prefix: Prefix for multi-value ranges.
        singular_unit: Count unit when ``count`` is one.
        plural_unit: Count unit when ``count`` is not one.
        range_separator: Separator used between distinct start and end values.
        destination: Optional destination suffix.

    Returns:
        One indented plaintext range line.
    """
    start_text = str(start)
    end_text = str(end)
    count_text = _format_count(count, singular_unit, plural_unit)
    single_prefix = f"{single_range_prefix} " if single_range_prefix else ""
    multi_prefix = f"{multi_range_prefix} " if multi_range_prefix else ""
    if start_text == end_text:
        line = f"  - {single_prefix}{start_text} -> {block} ({count_text})"
    else:
        line = (
            f"  - {multi_prefix}{start_text}{range_separator}{end_text} -> {block} "
            f"({count_text})"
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
        title: Section heading to emit before range lines.
        ranges: Structured range records for filename chunks or video point chunks.
        start_value: Callback that extracts the display start value from a range.
        end_value: Callback that extracts the display end value from a range.
        single_range_prefix: Prefix for single-value range lines.
        multi_range_prefix: Prefix for multi-value range lines.
        singular_unit: Count unit when a range contains one item.
        plural_unit: Count unit when a range contains multiple items.
        include_when_empty: Whether to emit ``title`` when no range records are present.
        range_separator: Separator used between distinct start and end values.
        destination_value: Optional callback that extracts a destination suffix.

    Returns:
        Section heading plus formatted range lines, or an empty list when the section is empty
        and ``include_when_empty`` is false.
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


def build_filename_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the filename-chunk section for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Filename chunk section lines with destination suffixes.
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


def build_video_point_chunk_report_lines(set_record: dict[str, Any]) -> list[str]:
    """Build the video-point chunk section for one set report.

    Args:
        set_record: Structured set report payload.

    Returns:
        Video point chunk section lines, or an empty list when no point chunks are present.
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


__all__ = [
    "build_filename_chunk_report_lines",
    "build_report_range_section_lines",
    "build_video_point_chunk_report_lines",
    "format_report_range_line",
]
