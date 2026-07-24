"""Media-discovery entrypoints for the unsorted-media sorter.

The helpers in this module scan local or S3-backed media roots and group files into the set
structures consumed by the sorter. Low-level file collection lives in
:mod:`scripts.ihv_sorter.scan_discovery_media`.
"""

from __future__ import annotations

from pathlib import Path

from .models import MediaSet, S3Context
from .scan_discovery_media import (
    collect_media_files_via_find as _collect_media_files_via_find,
    folder_media_files,
    media_paths_from_s3_keys,
    source_media_groups,
)
from .scan_discovery_i360 import build_i360_video_sets
from .scan_discovery_sources import (
    VIDEO_EXTS,
    build_generic_folder_sets,
    build_m3m_folder_sets,
    build_mini_timestamp_sets,
)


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
            else [rel for rel in rel_keys if rel == source_name or rel.startswith(src_prefix)]
        )
        source_root = (
            s3ctx.virtual_root if source_is_root else s3ctx.virtual_root / source_name
        )
        source_media_files = media_paths_from_s3_keys(s3ctx, src_keys)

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
            groups = source_media_groups(
                source_root, source_media_files, recursive_child_folders=True
            )
            if _extend_sets(
                sets,
                build_mini_timestamp_sets(
                    src_lower,
                    source_root=groups.source_root,
                    child_media_files=groups.child_media_files,
                    loose_media=groups.loose_media,
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower == "m3m":
            groups = source_media_groups(
                source_root, source_media_files, recursive_child_folders=False
            )
            if _extend_sets(
                sets,
                build_m3m_folder_sets(
                    src_lower,
                    source_root=groups.source_root,
                    child_media_files=groups.child_media_files,
                    loose_media=groups.loose_media,
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        folders = folder_media_files(source_media_files)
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
            media_files = _collect_media_files_via_find(source_dir, recursive=True)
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
            groups = source_media_groups(
                source_dir,
                _collect_media_files_via_find(source_dir, recursive=True),
                recursive_child_folders=True,
            )
            if _extend_sets(
                sets,
                build_mini_timestamp_sets(
                    src_lower,
                    source_root=groups.source_root,
                    child_media_files=groups.child_media_files,
                    loose_media=groups.loose_media,
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        if src_lower == "m3m":
            groups = source_media_groups(
                source_dir,
                _collect_media_files_via_find(source_dir, recursive=True),
                recursive_child_folders=False,
            )
            if _extend_sets(
                sets,
                build_m3m_folder_sets(
                    src_lower,
                    source_root=groups.source_root,
                    child_media_files=groups.child_media_files,
                    loose_media=groups.loose_media,
                ),
                max_sets=max_sets,
            ):
                return sets
            continue

        folders = folder_media_files(_collect_media_files_via_find(source_dir, recursive=True))
        if _extend_sets(
            sets,
            build_generic_folder_sets(source_dir.name, folders),
            max_sets=max_sets,
        ):
            return sets

    return sets


__all__ = [
    "discover_sets",
    "discover_sets_from_s3",
]
