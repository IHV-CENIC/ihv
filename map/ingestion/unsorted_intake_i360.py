"""Insta360-specific helpers for unsorted media intake grouping."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

I360_CAPTURE_RE = re.compile(
    r"^(?:VID|LRV)_(?P<date>20\d{6})_(?P<time>\d{6})_\d{2}_(?P<seq>\d{3})"
)


def annotate_i360_lrv_sidecars(files: Sequence[dict[str, Any]]) -> None:
    """Mark Insta360 LRV proxy files as sidecars for their matching INSV media."""

    by_relative_path = {str(item.get("relative_path")): item for item in files}
    for item in files:
        if str(item.get("extension") or "").lower() != ".lrv":
            continue
        media_relative_path = _i360_lrv_media_relative_path(
            str(item.get("relative_path") or "")
        )
        if media_relative_path is None:
            continue
        media = by_relative_path.get(media_relative_path)
        if media is None:
            continue
        item["sidecar_role"] = "insta360_lrv_proxy"
        item["sidecar_for_key"] = media.get("key")
        item["sidecar_for_file_name"] = media.get("file_name")
        media.setdefault("sidecar_keys", [])
        if item.get("key") not in media["sidecar_keys"]:
            media["sidecar_keys"].append(item.get("key"))


def i360_group_path(relative_path: str) -> str | None:
    """Return the Insta360 capture grouping path for INSV/LRV objects."""

    path = Path(relative_path)
    if path.suffix.lower() not in {".insv", ".lrv"}:
        return None
    match = I360_CAPTURE_RE.match(path.name)
    if not match:
        return relative_path
    capture_key = f"{match.group('date')}_{match.group('time')}_{match.group('seq')}"
    return "/".join([*path.parts[:-1], capture_key])


def _i360_lrv_media_relative_path(relative_path: str) -> str | None:
    """Return the matching INSV relative path for a conventional LRV proxy name."""

    path = Path(relative_path)
    stem = path.stem
    if path.suffix.lower() != ".lrv" or not stem.startswith("LRV_"):
        return None
    media_stem = "VID_" + stem[4:].replace("_01_", "_00_", 1)
    return (path.parent / f"{media_stem}.insv").as_posix()


__all__ = ["annotate_i360_lrv_sidecars", "i360_group_path"]
