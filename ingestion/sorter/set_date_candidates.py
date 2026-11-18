"""Candidate and parsing helpers for sorter set-date resolution."""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from common.io.subprocess_helpers import run_text_command
from ingestion.sorter.field_extraction import as_dict

METADATA_DATE_TAGS = (
    "DateTimeOriginal",
    "CreateDate",
    "MediaCreateDate",
    "TrackCreateDate",
    "ContentCreateDate",
    "CreationDate",
    "FileCreateDate",
)


@dataclass(frozen=True)
class SetDateCandidate:
    """A date candidate paired with the media file and source that produced it.

    Attributes:
        date: Candidate calendar date.
        media_file: Media file that produced the candidate.
        source: Filename, metadata tag, or timestamp source behind the candidate.
    """

    date: dt.date
    media_file: Path
    source: str


def infer_date_from_name(text: str) -> str | None:
    """Infer a YYYY-MM-DD date string from a text fragment.

    Args:
        text: Text that may contain a compact date.

    Returns:
        A normalized date string or ``None`` when no date is found.
    """
    match = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if not match:
        return None
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def parse_date_text(value: str | None) -> dt.date | None:
    """Parse a date string into a ``datetime.date``.

    Args:
        value: Date text in ``YYYY-MM-DD`` or ``YYYY:MM:DD`` form.

    Returns:
        The parsed date or ``None`` when the value is empty or invalid.
    """
    if not value:
        return None
    match = re.search(r"(20\d{2})[:\-](\d{2})[:\-](\d{2})", value)
    if not match:
        return None
    try:
        return dt.date(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3)),
        )
    except ValueError:
        return None


def infer_filename_date_for_path(path: Path) -> tuple[dt.date | None, str | None]:
    """Infer a date candidate from a file path and its parent directory.

    Args:
        path: Path to the media file being inspected.

    Returns:
        A tuple of parsed date and the text fragment that produced it.
    """
    candidates = [path.name]
    if path.parent != path:
        candidates.append(path.parent.name)
    candidates.append(path.as_posix())
    for candidate in candidates:
        inferred = infer_date_from_name(candidate)
        parsed = parse_date_text(inferred)
        if parsed is not None:
            return parsed, candidate
    return None, None


def extract_metadata_capture_date(
    media_file: Path,
    use_exiftool: bool,
    exiftool_cmd: str,
) -> tuple[dt.date | None, str | None]:
    """Extract the first usable capture date from embedded metadata.

    Args:
        media_file: Media file to inspect.
        use_exiftool: Whether embedded metadata extraction is enabled.
        exiftool_cmd: Exiftool command to invoke.

    Returns:
        A tuple of parsed date and the metadata tag that produced it.
    """
    if not use_exiftool:
        return None, None

    cmd = [
        exiftool_cmd,
        "-json",
        *(f"-{tag}" for tag in METADATA_DATE_TAGS),
        str(media_file),
    ]
    try:
        proc = run_text_command(cmd)
    except (OSError, subprocess.SubprocessError):
        return None, None

    if proc.returncode not in (0, 1):
        return None, None

    try:
        payload = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return None, None

    if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
        return None, None

    metadata = as_dict(payload[0])
    for tag in METADATA_DATE_TAGS:
        parsed = parse_date_text(str(metadata.get(tag) or ""))
        if parsed is not None:
            return parsed, tag
    return None, None


__all__ = [
    "METADATA_DATE_TAGS",
    "SetDateCandidate",
    "extract_metadata_capture_date",
    "infer_date_from_name",
    "infer_filename_date_for_path",
    "parse_date_text",
]
