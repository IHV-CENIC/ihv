"""Keep GPS evidence within one physical capture's date without moving source files."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
import re
from typing import Any, TypeVar


_DJI_CAPTURE_FOLDER = re.compile(r"^DJI_(20\d{6})\d{4}(?:\d{2})?_\d{3}$")
_DATE_FOLDER = re.compile(r"^20\d{2}[-_]\d{2}[-_]\d{2}$")
_File = TypeVar("_File", bound=Mapping[str, Any])


def _folder_date(segment: str) -> str | None:
    """Return a validated capture date encoded by one directory name."""

    match = _DJI_CAPTURE_FOLDER.fullmatch(segment)
    raw = match.group(1) if match else segment.replace("_", "-")
    if match:
        raw = f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    elif not _DATE_FOLDER.fullmatch(segment):
        return None
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError:
        return None


def capture_date_from_prefix(prefix: str) -> str | None:
    """Read the nearest explicit capture date in an S3 set prefix."""

    for part in reversed(prefix.strip("/").split("/")):
        if value := _folder_date(part):
            return value
    return None


def same_date_capture_files(
    files: Sequence[_File],
    set_prefix: str,
    *,
    capture_date: str | None = None,
) -> list[_File]:
    """Exclude files below nested directories marked with another capture date.

    The report's full file inventory remains unchanged. Only GPS evidence and gallery
    tracks use this scoped view. Direct files and unmarked child directories stay.
    """

    expected_date = capture_date_from_prefix(set_prefix) or capture_date
    if not expected_date:
        return list(files)
    root = set_prefix.strip("/") + "/"
    selected: list[_File] = []
    for item in files:
        path = next(
            (
                value
                for field in ("key", "relative_path")
                if (value := str(item.get(field) or "")).startswith(root)
            ),
            "",
        )
        if path:
            nested_folders = path[len(root) :].split("/")[:-1]
            if any(
                (folder_date := _folder_date(folder)) is not None
                and folder_date != expected_date
                for folder in nested_folders
            ):
                continue
        selected.append(item)
    return selected


__all__ = ["capture_date_from_prefix", "same_date_capture_files"]
