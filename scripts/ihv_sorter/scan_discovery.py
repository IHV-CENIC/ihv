"""Media-discovery entrypoints for the unsorted-media sorter.

The helpers in this module scan local or S3-backed media roots and group files into the set
structures consumed by the sorter.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
from .models import MediaSet, S3Context
from .scan_discovery_sources import (
    MEDIA_EXTS,
    VIDEO_EXTS,
    build_drone_source_sets,
    build_generic_folder_sets,
    build_i360_video_sets,
)


@dataclass(frozen=True)
class _SourceMediaGroups:
    """Media files partitioned into set-builder inputs for one source."""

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


def _extend_sets(
    sets: list[MediaSet],
    discovered_sets: list[MediaSet],
    *,
    max_sets: int,
) -> bool:
    """Append discovered sets while respecting the requested maximum count.

    Args:
        sets: Accumulator holding sets already accepted for the run.
        discovered_sets: Newly discovered sets to append.
        max_sets: Maximum allowed set count, or ``0`` for no limit.

    Returns:
        ``True`` when the caller has reached the requested set limit.
    """

    if max_sets <= 0:
        sets.extend(discovered_sets)
        return False

    remaining = max_sets - len(sets)
    if remaining <= 0:
        return True

    sets.extend(discovered_sets[:remaining])
    return len(sets) >= max_sets


def _media_paths_from_s3_keys(s3ctx: S3Context, rel_keys: list[str]) -> list[Path]:
    """Return media paths for relative S3 keys under the virtual root."""
    return [
        s3ctx.virtual_root / rel
        for rel in rel_keys
        if Path(rel).suffix.lower() in MEDIA_EXTS
    ]


def _folder_media_files(media_files: list[Path]) -> dict[Path, list[Path]]:
    """Group media files by their parent folder for folder-set discovery."""
    folders: dict[Path, list[Path]] = {}
    for media_file in media_files:
        folders.setdefault(media_file.parent, []).append(media_file)
    return folders


def _source_media_groups(
    source_root: Path,
    media_files: list[Path],
    *,
    recursive_child_folders: bool,
) -> _SourceMediaGroups:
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

    return _SourceMediaGroups(
        source_root=source_root,
        child_media_files=child_media_files,
        loose_media=loose_media,
    )


def _build_drone_sets_from_groups(
    source_name: str,
    groups: _SourceMediaGroups,
) -> list[MediaSet]:
    """Build drone source sets from pre-grouped local or S3 media."""
    return build_drone_source_sets(
        source_name,
        source_root=groups.source_root,
        child_media_files=groups.child_media_files,
        loose_media=groups.loose_media,
    )


def discover_sets_from_s3(
    s3ctx: S3Context,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    """Discover media sets from an S3 context.

    Args:
        s3ctx: S3-backed discovery context.
        max_sets: Maximum number of sets to return, or ``0`` for no limit.
        include_sources: Optional lowercase source-name filter.

    Returns:
        Discovered media sets in source order.
    """
    sets: list[MediaSet] = []

    rel_keys: list[str] = []
    prefix = s3ctx.prefix
    prefix_with_slash = f"{prefix}/" if prefix else ""
    for key in s3ctx.keys:
        if prefix_with_slash and key.startswith(prefix_with_slash):
            rel = key[len(prefix_with_slash) :]
        else:
            rel = key
        rel = rel.strip("/")
        if rel:
            rel_keys.append(rel)

    source_dirs = sorted({rel.split("/", 1)[0] for rel in rel_keys if "/" in rel or rel})
    root_name_lower = s3ctx.virtual_root.name.lower()
    if root_name_lower in {"i360", "m3m", "mini"}:
        source_dirs = [s3ctx.virtual_root.name]

    for source_name in source_dirs:
        src_lower = source_name.lower()
        if include_sources and src_lower not in include_sources:
            continue

        source_is_root = root_name_lower == src_lower
        src_prefix = "" if source_is_root else f"{source_name}/"
        src_keys = (
            rel_keys
            if source_is_root
            else [
                rel
                for rel in rel_keys
                if rel == source_name or rel.startswith(src_prefix)
            ]
        )
        source_root = (
            s3ctx.virtual_root
            if source_is_root
            else s3ctx.virtual_root / source_name
        )
        source_media_files = _media_paths_from_s3_keys(s3ctx, src_keys)

        if src_lower == "i360":
            if _extend_sets(
                sets,
                build_i360_video_sets(
                    source_name,
                    [path for path in source_media_files if path.suffix.lower() in VIDEO_EXTS],
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower == "mini":
            if _extend_sets(
                sets,
                _build_drone_sets_from_groups(
                    src_lower,
                    _source_media_groups(
                        source_root,
                        source_media_files,
                        recursive_child_folders=True,
                    ),
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower == "m3m":
            if _extend_sets(
                sets,
                _build_drone_sets_from_groups(
                    src_lower,
                    _source_media_groups(
                        source_root,
                        source_media_files,
                        recursive_child_folders=False,
                    ),
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        folders = _folder_media_files(source_media_files)
        if _extend_sets(
            sets,
            build_generic_folder_sets(source_name, folders),
            max_sets=max_sets,
        ):
            return sets

    return sets


def discover_sets(
    unsorted_root: Path,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
    """Discover media sets from a local unsorted-media tree.

    Args:
        unsorted_root: Root directory to scan.
        max_sets: Maximum number of sets to return, or ``0`` for no limit.
        include_sources: Optional lowercase source-name filter.

    Returns:
        Discovered media sets in source order.
    """
    sets: list[MediaSet] = []
    source_dirs = [path for path in sorted(unsorted_root.iterdir()) if path.is_dir()]

    root_name_lower = unsorted_root.name.lower()
    if root_name_lower in {"i360", "m3m", "mini"}:
        source_dirs = [unsorted_root]

    for source_dir in source_dirs:
        src_lower = source_dir.name.lower()
        if include_sources and src_lower not in include_sources:
            continue

        if src_lower == "i360":
            media_files = collect_media_files_via_find(source_dir, recursive=True)
            if _extend_sets(
                sets,
                build_i360_video_sets(
                    source_dir.name,
                    [path for path in media_files if path.suffix.lower() in VIDEO_EXTS],
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower == "mini":
            if _extend_sets(
                sets,
                _build_drone_sets_from_groups(
                    src_lower,
                    _source_media_groups(
                        source_dir,
                        collect_media_files_via_find(source_dir, recursive=True),
                        recursive_child_folders=True,
                    ),
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower == "m3m":
            if _extend_sets(
                sets,
                _build_drone_sets_from_groups(
                    src_lower,
                    _source_media_groups(
                        source_dir,
                        collect_media_files_via_find(source_dir, recursive=True),
                        recursive_child_folders=False,
                    ),
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        folders = _folder_media_files(
            collect_media_files_via_find(source_dir, recursive=True)
        )
        if _extend_sets(
            sets,
            build_generic_folder_sets(source_dir.name, folders),
            max_sets=max_sets,
        ):
            return sets

    return sets


__all__ = [
    "collect_media_files_via_find",
    "discover_sets",
    "discover_sets_from_s3",
]
