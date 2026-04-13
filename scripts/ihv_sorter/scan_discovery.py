"""Media-discovery entrypoints for the unsorted-media sorter.

The helpers in this module scan local or S3-backed media roots and group files into the set
structures consumed by the sorter.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from importlib import import_module

from .models import MediaSet, S3Context

# Load the sibling discovery helpers through the package loader so this module remains
# importable under the path-based test harness used in this repository.
SCAN_DISCOVERY_SOURCES = import_module("scripts.ihv_sorter.scan_discovery_sources")

IMAGE_EXTS = SCAN_DISCOVERY_SOURCES.IMAGE_EXTS
MEDIA_EXTS = SCAN_DISCOVERY_SOURCES.MEDIA_EXTS
VIDEO_EXTS = SCAN_DISCOVERY_SOURCES.VIDEO_EXTS
build_drone_source_sets = SCAN_DISCOVERY_SOURCES.build_drone_source_sets
build_generic_folder_sets = SCAN_DISCOVERY_SOURCES.build_generic_folder_sets
build_i360_video_sets = SCAN_DISCOVERY_SOURCES.build_i360_video_sets
canonical_i360_video_key = SCAN_DISCOVERY_SOURCES.canonical_i360_video_key


def collect_media_files(root: Path, recursive: bool = True) -> list[Path]:
    """Collect media files from a local tree.

    Args:
        root: Directory to scan.
        recursive: Whether to recurse into subdirectories.

    Returns:
        Media files sorted by file name.
    """
    files: list[Path] = []
    iterator = root.rglob("*") if recursive else root.glob("*")

    for path in iterator:
        if path.is_file() and path.suffix.lower() in MEDIA_EXTS:
            files.append(path)

    files.sort(key=lambda path: path.name)
    return files


def collect_media_files_via_find(root: Path, recursive: bool) -> list[Path]:
    """Collect media files using `find` with no subprocess timeout."""

    cmd = ["find", str(root)]
    if not recursive:
        cmd.extend(["-maxdepth", "1"])
    cmd.extend(["-type", "f"])
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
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
    """Append discovered sets while respecting the requested maximum count."""
    if max_sets <= 0:
        sets.extend(discovered_sets)
        return False

    remaining = max_sets - len(sets)
    if remaining <= 0:
        return True

    sets.extend(discovered_sets[:remaining])
    return len(sets) >= max_sets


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
            rel = key[len(prefix_with_slash):]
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

        src_prefix = f"{source_name}/"
        src_keys = [
            rel for rel in rel_keys if rel == source_name or rel.startswith(src_prefix)
        ]

        if src_lower == "i360":
            if _extend_sets(
                sets,
                build_i360_video_sets(
                    source_name,
                    [
                        s3ctx.virtual_root / rel
                        for rel in src_keys
                        if Path(rel).suffix.lower() in VIDEO_EXTS
                    ],
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower in {"m3m", "mini"}:
            child_media_files: dict[Path, list[Path]] = {}
            child_dirs = sorted(
                {
                    rel.split("/", 2)[1]
                    for rel in src_keys
                    if rel.count("/") >= 2 and rel.startswith(src_prefix)
                }
            )

            for child in child_dirs:
                child_prefix = f"{source_name}/{child}/"
                child_root_media = [
                    s3ctx.virtual_root / rel
                    for rel in rel_keys
                    if rel.startswith(child_prefix)
                    and rel.count("/") == 2
                    and Path(rel).suffix.lower() in MEDIA_EXTS
                ]
                if child_root_media:
                    child_media_files[
                        s3ctx.virtual_root / source_name / child
                    ] = child_root_media

            loose_media = [
                s3ctx.virtual_root / rel
                for rel in src_keys
                if rel.startswith(src_prefix)
                and rel.count("/") == 1
                and Path(rel).suffix.lower() in MEDIA_EXTS
            ]
            if _extend_sets(
                sets,
                build_drone_source_sets(
                    source_name,
                    source_root=s3ctx.virtual_root / source_name,
                    child_media_files=child_media_files,
                    loose_media=loose_media,
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        folders: dict[Path, list[Path]] = {}
        for rel in src_keys:
            if Path(rel).suffix.lower() not in MEDIA_EXTS:
                continue
            folder_path = s3ctx.virtual_root / Path(rel).parent
            folders.setdefault(folder_path, []).append(s3ctx.virtual_root / rel)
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
            if _extend_sets(
                sets,
                build_i360_video_sets(
                    source_dir.name,
                    [
                        path
                        for path in collect_media_files_via_find(source_dir, recursive=True)
                        if path.suffix.lower() in VIDEO_EXTS
                    ],
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower in {"m3m", "mini"}:
            child_media_files: dict[Path, list[Path]] = {}
            child_dirs = [path for path in sorted(source_dir.iterdir()) if path.is_dir()]
            for child_dir in child_dirs:
                folder_media_files = collect_media_files_via_find(child_dir, recursive=False)
                if folder_media_files:
                    child_media_files[child_dir] = folder_media_files

            loose_media = collect_media_files_via_find(source_dir, recursive=False)
            if _extend_sets(
                sets,
                build_drone_source_sets(
                    source_dir.name,
                    source_root=source_dir,
                    child_media_files=child_media_files,
                    loose_media=loose_media,
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        folders: dict[Path, list[Path]] = {}
        for dirpath, _, filenames in os.walk(source_dir):
            media_files = [
                Path(dirpath) / name
                for name in filenames
                if (Path(dirpath) / name).suffix.lower() in MEDIA_EXTS
            ]
            if media_files:
                folders[Path(dirpath)] = media_files
        if _extend_sets(
            sets,
            build_generic_folder_sets(source_dir.name, folders),
            max_sets=max_sets,
        ):
            return sets

    return sets


__all__ = [
    "IMAGE_EXTS",
    "MEDIA_EXTS",
    "VIDEO_EXTS",
    "canonical_i360_video_key",
    "collect_media_files",
    "collect_media_files_via_find",
    "discover_sets",
    "discover_sets_from_s3",
]
