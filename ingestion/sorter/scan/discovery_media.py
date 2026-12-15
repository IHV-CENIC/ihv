"""Supported media suffixes and transport collection for sorter discovery."""

from __future__ import annotations

import subprocess
from pathlib import Path

from common.io.subprocess_helpers import run_text_command
from ingestion.sorter.models import S3Context

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".dng",
    ".tif",
    ".tiff",
}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv", ".lrf"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS


def collect_media_files_via_find(root: Path, recursive: bool) -> list[Path]:
    """Collect media files under a root by delegating to ``find``.

    Args:
        root: Root directory to scan for media files.
        recursive: Whether nested directories should be included.

    Returns:
        Media files discovered under the root, sorted by filename.
    """

    cmd = ["find", str(root)]
    if not recursive:
        cmd.extend(["-maxdepth", "1"])
    cmd.extend(["-type", "f"])
    try:
        proc = run_text_command(cmd)
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode not in (0, 1):
        return []

    files = [
        path
        for raw in proc.stdout.splitlines()
        if (path := Path(raw.strip())).suffix.lower() in MEDIA_EXTS
    ]
    files.sort(key=lambda path: path.name)
    return files


def media_paths_from_s3_keys(s3ctx: S3Context, rel_keys: list[str]) -> list[Path]:
    """Return media paths for relative S3 keys under the virtual root.

    Args:
        s3ctx: S3 context whose virtual root anchors returned paths.
        rel_keys: S3 keys relative to the sorter source root.

    Returns:
        Virtual media paths for keys with supported media suffixes.
    """

    return [
        s3ctx.virtual_root / rel for rel in rel_keys if Path(rel).suffix.lower() in MEDIA_EXTS
    ]


__all__ = [
    "IMAGE_EXTS",
    "VIDEO_EXTS",
    "MEDIA_EXTS",
    "collect_media_files_via_find",
    "media_paths_from_s3_keys",
]
