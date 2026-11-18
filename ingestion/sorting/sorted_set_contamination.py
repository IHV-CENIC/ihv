"""Find capture folders and media whose identity conflicts with a sorted set path."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import PurePosixPath
import re
from typing import Any


_DJI_SET = re.compile(r"^DJI_(20\d{10}(?:\d{2})?)_\d{3,4}(?:\b.*)?$", re.I)
_I360_SET = re.compile(r"^(20\d{6}_\d{6})_\d{3}$", re.I)
_DJI_MEDIA = re.compile(r"^DJI_(20\d{6})(\d{6})_\d{4}(?:_|\.)", re.I)
_I360_MEDIA = re.compile(r"^(?:VID|LRV)_(20\d{6})_(\d{6})_", re.I)
_MEDIA_SUFFIXES = {".jpg", ".jpeg", ".tif", ".tiff", ".mp4", ".mov", ".insv", ".lrv"}


def sorted_set_contamination_findings(
    relative_parent: str,
    members: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Flag path conflicts that need a physical set split or file review.

    Timestamps are used only for contradictions: a media file before its named set
    start, or on a different date. Later media may legitimately belong to a flight.
    """

    parts = relative_parent.strip("/").split("/")
    source_index = next(
        (i for i, part in enumerate(parts) if part.lower() in {"m3m", "mini", "i360"}), None
    )
    if source_index is None or source_index == 0 or source_index + 1 >= len(parts):
        return []
    source = parts[source_index].lower()
    folder_date = parts[source_index - 1]
    set_name = parts[source_index + 1]
    nested = parts[source_index + 2 :]
    findings: list[dict[str, str]] = []
    capture_pattern = _I360_SET if source == "i360" else _DJI_SET
    if capture_pattern.match(set_name) and any(capture_pattern.match(part) for part in nested):
        findings.append(
            {
                "category": "nested_capture_set",
                "priority": "high",
                "message": (
                    f"capture folder {relative_parent} is nested inside another set; "
                    "separate its source files"
                ),
            }
        )

    root_match = capture_pattern.match(set_name)
    root_stamp = root_match.group(1).replace("_", "") if root_match else None
    for member in members:
        if member.get("role") != "media":
            continue
        key = str(member.get("key") or "")
        name = PurePosixPath(key).name
        if PurePosixPath(name).suffix.lower() not in _MEDIA_SUFFIXES:
            continue
        match = (_I360_MEDIA if source == "i360" else _DJI_MEDIA).match(name)
        if not match:
            continue
        media_stamp = "".join(match.groups())
        try:
            media_date = datetime.strptime(media_stamp[:8], "%Y%m%d").date().isoformat()
        except ValueError:
            continue
        reason = None
        if media_date != folder_date:
            reason = f"media date {media_date} differs from sorted date {folder_date}"
        elif root_stamp and not nested and media_stamp < root_stamp:
            reason = f"media timestamp precedes named set start {root_stamp}"
        elif (
            source == "mini"
            and root_stamp
            and not nested
            and not media_stamp.startswith(root_stamp)
        ):
            reason = f"media capture identity differs from set {set_name}"
        elif (
            source == "i360"
            and root_stamp
            and not nested
            and not media_stamp.startswith(root_stamp)
        ):
            reason = f"media capture identity differs from set {set_name}"
        if reason:
            findings.append(
                {
                    "category": "extraneous_media_candidate",
                    "priority": "high",
                    "message": f"{key}: {reason}",
                }
            )
    return findings


__all__ = ["sorted_set_contamination_findings"]
