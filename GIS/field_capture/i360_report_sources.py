"""Read optional i360 block-assignment reports for schedule calibration."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any


FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
I360_REPORT_CANDIDATES = (
    FIELD_CAPTURE_DIR / "SORTED-i360-25-2026-03-06.txt",
    FIELD_CAPTURE_DIR / "SORTED-interval-check.txt",
)

POINT_CHUNK_RE = re.compile(
    r"^\s*-\s+sample(?:s)?\s+(?P<start>\d+)(?:\.\.(?P<end>\d+))?\s+->\s+"
    r"(?P<block>.+?)\s+\((?P<count>\d+)\s+sample[s]?\)$"
)


def parse_i360_report_candidates(
    report_candidates: Sequence[Path] = I360_REPORT_CANDIDATES,
) -> dict[str, dict[str, Any]]:
    """Parse optional i360 block-assignment reports keyed by source filename.

    Args:
        report_candidates: Checked-in report paths to read when present.

    Returns:
        Per-source report records containing the assigned block and video point chunks. Missing
        report files are skipped, and the first record wins for duplicate source filenames.
    """

    records: dict[str, dict[str, Any]] = {}
    for report_path in report_candidates:
        if not report_path.exists():
            continue
        for record in _parse_report_records(report_path):
            records.setdefault(record["file_name"], record)
    return records


def _parse_report_records(report_path: Path) -> Iterator[dict[str, Any]]:
    """Yield normalized set records from one sorter report.

    Args:
        report_path: Existing sorter report to parse.

    Yields:
        One normalized record for each ``Set:`` section.
    """

    lines = report_path.read_text(encoding="utf-8").splitlines()
    for section_lines in _set_sections(lines):
        yield _parse_set_section(report_path, section_lines)


def _set_sections(lines: Sequence[str]) -> Iterator[list[str]]:
    """Split report lines into sections beginning with ``Set:``.

    Args:
        lines: Raw report lines without newline terminators.

    Yields:
        Consecutive lines for each set section, excluding any report preamble.
    """

    section: list[str] = []
    for raw_line in lines:
        line = raw_line.rstrip()
        if line.startswith("Set: "):
            if section:
                yield section
            section = [line]
        elif section:
            section.append(line)
    if section:
        yield section


def _parse_set_section(report_path: Path, lines: Sequence[str]) -> dict[str, Any]:
    """Parse one ``Set:`` section into its stable calibration-source record.

    Args:
        report_path: Source report used to populate record provenance.
        lines: Section lines beginning with the set declaration.

    Returns:
        Normalized source record with assignment and video point-chunk evidence.
    """

    set_path = lines[0].removeprefix("Set: ").strip()
    record: dict[str, Any] = {
        "set": set_path,
        "file_name": Path(set_path).name,
        "assigned_blocks": "UNKNOWN",
        "video_point_chunks": [],
        "report_path": report_path.name,
    }
    section: str | None = None
    for line in lines[1:]:
        if line.startswith("Assigned blocks: "):
            record["assigned_blocks"] = line.removeprefix("Assigned blocks: ").strip()
            section = None
        elif line == "Video point chunks:":
            section = "video_point_chunks"
        elif line == "Filename chunks:":
            section = "filename_chunks"
        elif section == "video_point_chunks":
            section = _append_video_point_chunk(record, line)
    return record


def _append_video_point_chunk(record: dict[str, Any], line: str) -> str | None:
    """Append one valid point-chunk line and return the next active section.

    Args:
        record: Mutable report record receiving parsed point chunks.
        line: Candidate line from the video point-chunk section.

    Returns:
        ``video_point_chunks`` while parsing should continue, otherwise ``None``.
    """

    match = POINT_CHUNK_RE.match(line)
    if match is not None:
        start = int(match.group("start"))
        record["video_point_chunks"].append(
            {
                "start": start,
                "end": int(match.group("end") or start),
                "block": match.group("block").strip(),
                "count": int(match.group("count")),
            }
        )
        return "video_point_chunks"
    if line and not line.startswith("  -"):
        return None
    return "video_point_chunks"


__all__ = ["I360_REPORT_CANDIDATES", "parse_i360_report_candidates"]
