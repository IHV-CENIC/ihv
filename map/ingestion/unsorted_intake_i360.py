"""Group Insta360 media and associate canonical capture-level LRV sidecars."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

I360_INSV_CAPTURE_RE = re.compile(
    r"^VID_(?P<date>20\d{6})_(?P<time>\d{6})_\d{2}_(?P<seq>\d{3})"
)
I360_LRV_CAPTURE_RE = re.compile(
    r"^LRV_(?P<date>20\d{6})_(?P<time>\d{6})_01_(?P<seq>\d{3})\.lrv$"
)


def annotate_i360_lrv_sidecars(files: Sequence[dict[str, Any]]) -> None:
    """Mark canonical Insta360 LRV proxies as sidecars for matching INSV media.

    Args:
        files: Serialized file records from one grouped unsorted intake set.
    """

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
    """Return the Insta360 capture grouping path for canonical INSV/LRV objects.

    Args:
        relative_path: Object path relative to the unsorted intake prefix.

    Returns:
        Capture-level group path for recognized media, the original INSV path when it does not
        use an Insta360 capture name, or ``None`` for non-I360 media types.

    Raises:
        ValueError: If an LRV object does not use the canonical capture-level proxy name.
    """

    path = Path(relative_path)
    if path.suffix.lower() not in {".insv", ".lrv"}:
        return None
    if path.suffix.lower() == ".lrv":
        match = I360_LRV_CAPTURE_RE.fullmatch(path.name)
        if match is None:
            raise ValueError(
                "Unsupported Insta360 LRV proxy; expected capture-level "
                f"LRV_..._01_NNN.lrv name: {relative_path}"
            )
    else:
        match = I360_INSV_CAPTURE_RE.match(path.name)
    if not match:
        return relative_path
    capture_key = f"{match.group('date')}_{match.group('time')}_{match.group('seq')}"
    return "/".join([*path.parts[:-1], capture_key])


def _i360_lrv_media_relative_path(relative_path: str) -> str | None:
    """Return the matching INSV path for a canonical capture-level LRV proxy.

    Args:
        relative_path: Candidate LRV path relative to the unsorted intake prefix.

    Returns:
        Matching capture-level INSV path, or ``None`` when the proxy name is not canonical.
    """

    path = Path(relative_path)
    match = I360_LRV_CAPTURE_RE.fullmatch(path.name)
    if match is None:
        return None
    media_stem = "VID_{date}_{time}_00_{seq}".format(**match.groupdict())
    return (path.parent / f"{media_stem}.insv").as_posix()


__all__ = ["annotate_i360_lrv_sidecars", "i360_group_path"]
