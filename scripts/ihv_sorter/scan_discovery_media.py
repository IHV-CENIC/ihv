"""Media collection and grouping helpers for sorter discovery entrypoints."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
from scripts.ihv_sorter.models import S3Context
from scripts.ihv_sorter.scan_discovery_sources import (
    MEDIA_EXTS,
)


@dataclass(frozen=True)
class SourceMediaGroups:
    """Media files partitioned into direct source-specific set-builder inputs.

    Attributes:
        source_root: Local or virtual root for the discovered source.
        child_media_files: Child folders mapped to their discovered media files.
        loose_media: Media files found directly under ``source_root``.
    """

    source_root: Path
    child_media_files: dict[Path, list[Path]]
    loose_media: list[Path]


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


def folder_media_files(media_files: list[Path]) -> dict[Path, list[Path]]:
    """Group media files by their parent folder for folder-set discovery.

    Args:
        media_files: Media paths to group.

    Returns:
        Mapping of parent folder to media files in that folder.
    """

    folders: dict[Path, list[Path]] = {}
    for media_file in media_files:
        folders.setdefault(media_file.parent, []).append(media_file)
    return folders


def source_media_groups(
    source_root: Path,
    media_files: list[Path],
    *,
    recursive_child_folders: bool,
) -> SourceMediaGroups:
    """Partition source media into child-folder and loose media groups.

    Args:
        source_root: Local or virtual root for one source such as ``Mini`` or ``M3M``.
        media_files: Media paths already filtered to the source tree.
        recursive_child_folders: When true, any nested parent folder can become a child group.
            When false, only media directly inside an immediate child folder is grouped.

    Returns:
        Source media grouped into the shape consumed by drone set builders.
    """

    child_media_files: dict[Path, list[Path]] = {}
    loose_media: list[Path] = []

    for media_file in media_files:
        if media_file.parent == source_root:
            loose_media.append(media_file)
        elif recursive_child_folders or media_file.parent.parent == source_root:
            child_media_files.setdefault(media_file.parent, []).append(media_file)

    return SourceMediaGroups(
        source_root=source_root,
        child_media_files=child_media_files,
        loose_media=loose_media,
    )


__all__ = [
    "SourceMediaGroups",
    "collect_media_files_via_find",
    "folder_media_files",
    "media_paths_from_s3_keys",
    "source_media_groups",
]
