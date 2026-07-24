"""Read checked-in i360 evidence files for field-capture schedule calibration.

The planner-facing :mod:`GIS.field_capture.i360_calibration` module consumes these normalized
report and ffprobe records with its manual overrides and acreage policy. This module owns only
the file formats and the optional checked-in source locations.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any


FIELD_CAPTURE_DIR = Path(__file__).resolve().parent
I360_REPORT_CANDIDATES = (
    FIELD_CAPTURE_DIR / "SORTED-i360-25-2026-03-06.txt",
    FIELD_CAPTURE_DIR / "SORTED-interval-check.txt",
)
I360_METADATA_DUMPS = FIELD_CAPTURE_DIR / "metadata_dumps"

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

        current: dict[str, Any] | None = None
        section: str | None = None
        for raw_line in report_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.rstrip()
            if line.startswith("Set: "):
                set_path = line.removeprefix("Set: ").strip()
                file_name = Path(set_path).name
                current = {
                    "set": set_path,
                    "file_name": file_name,
                    "assigned_blocks": "UNKNOWN",
                    "video_point_chunks": [],
                    "report_path": report_path.name,
                }
                section = None
                records.setdefault(file_name, current)
                continue

            if current is None:
                continue

            if line.startswith("Assigned blocks: "):
                current["assigned_blocks"] = line.removeprefix("Assigned blocks: ").strip()
                section = None
                continue

            if line == "Video point chunks:":
                section = "video_point_chunks"
                continue

            if line == "Filename chunks:":
                section = "filename_chunks"
                continue

            if section != "video_point_chunks":
                continue

            match = POINT_CHUNK_RE.match(line)
            if match is None:
                if line and not line.startswith("  -"):
                    section = None
                continue

            start = int(match.group("start"))
            end = int(match.group("end") or start)
            current["video_point_chunks"].append(
                {
                    "start": start,
                    "end": end,
                    "block": match.group("block").strip(),
                    "count": int(match.group("count")),
                }
            )
    return records


def parse_i360_duration_dumps(
    metadata_dumps: Path = I360_METADATA_DUMPS,
) -> dict[str, float]:
    """Load ffprobe-derived i360 clip durations keyed by source filename.

    Args:
        metadata_dumps: Directory containing ``*.ffprobe.json`` metadata dumps.

    Returns:
        Valid duration seconds keyed by the source basename. A missing dump directory and
        malformed or incomplete duration records are ignored.
    """
    durations: dict[str, float] = {}
    if not metadata_dumps.exists():
        return durations

    for dump_path in sorted(metadata_dumps.glob("*.ffprobe.json")):
        payload = json.loads(dump_path.read_text(encoding="utf-8"))
        format_info = payload.get("format") or {}
        source_name = Path(str(format_info.get("filename") or "")).name
        duration_text = format_info.get("duration")
        if not duration_text or not source_name:
            continue
        try:
            duration_seconds = float(duration_text)
        except (TypeError, ValueError):
            continue
        durations[source_name] = duration_seconds
    return durations


__all__ = [
    "I360_METADATA_DUMPS",
    "I360_REPORT_CANDIDATES",
    "parse_i360_duration_dumps",
    "parse_i360_report_candidates",
]
