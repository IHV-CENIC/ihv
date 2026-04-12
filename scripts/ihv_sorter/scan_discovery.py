"""Media-discovery helpers for the unsorted-media sorter."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from ihv_sorter.models import MediaSet, S3Context

IMAGE_EXTS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".dng",
    ".tif",
    ".tiff",
}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".insv", ".avi", ".mkv"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS
VID_KEY_RE = re.compile(r"^(VID_\d{8}_\d{6}_\d{2}_\d{3})", re.IGNORECASE)


def canonical_i360_video_key(name: str) -> str:
    """Return canonical capture key like VID_YYYYMMDD_HHMMSS_00_NNN if present."""

    base = Path(name).stem
    match = VID_KEY_RE.match(base)
    if not match:
        return ""
    return match.group(1).upper()


def collect_media_files(root: Path, recursive: bool = True) -> list[Path]:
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


def discover_sets_from_s3(
    s3ctx: S3Context,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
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
            videos = [
                s3ctx.virtual_root / rel
                for rel in src_keys
                if Path(rel).suffix.lower() in VIDEO_EXTS
            ]
            videos.sort(
                key=lambda path: (
                    0 if path.suffix.lower() == ".insv" else 1,
                    0 if path.name.upper().startswith("VID_") else 1,
                    path.name,
                )
            )

            chosen_by_key: dict[str, Path] = {}
            passthrough: list[Path] = []
            for video in videos:
                key = canonical_i360_video_key(video.name)
                if not key:
                    passthrough.append(video)
                    continue
                existing = chosen_by_key.get(key)
                if existing is None:
                    chosen_by_key[key] = video
                    continue
                if existing.suffix.lower() != ".insv" and video.suffix.lower() == ".insv":
                    chosen_by_key[key] = video

            videos = sorted(chosen_by_key.values(), key=lambda path: path.name) + passthrough
            for video in videos:
                sets.append(
                    MediaSet(
                        source=source_name,
                        mode="i360-video-set",
                        set_path=video,
                        media_files=[video],
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        if src_lower in {"m3m", "mini"}:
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
                if not child_root_media:
                    continue
                child_root_media.sort(key=lambda path: path.name)
                videos = [
                    path for path in child_root_media if path.suffix.lower() in VIDEO_EXTS
                ]
                images = [
                    path for path in child_root_media if path.suffix.lower() in IMAGE_EXTS
                ]

                for video in videos:
                    sets.append(
                        MediaSet(
                            source=source_name,
                            mode="i360-video-set",
                            set_path=video,
                            media_files=[video],
                        )
                    )
                    if max_sets > 0 and len(sets) >= max_sets:
                        return sets

                if images:
                    sets.append(
                        MediaSet(
                            source=source_name,
                            mode="folder-set",
                            set_path=s3ctx.virtual_root / source_name / child,
                            media_files=images,
                        )
                    )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets

            loose_media = [
                s3ctx.virtual_root / rel
                for rel in rel_keys
                if rel.startswith(src_prefix)
                and rel.count("/") == 1
                and Path(rel).suffix.lower() in MEDIA_EXTS
            ]
            if loose_media:
                loose_media.sort(key=lambda path: path.name)
                sets.append(
                    MediaSet(
                        source=source_name,
                        mode="folder-set",
                        set_path=s3ctx.virtual_root / source_name,
                        media_files=loose_media,
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        folders: dict[str, list[Path]] = {}
        for rel in src_keys:
            if Path(rel).suffix.lower() not in MEDIA_EXTS:
                continue
            folder_rel = str(Path(rel).parent)
            folders.setdefault(folder_rel, []).append(s3ctx.virtual_root / rel)
        for folder_rel in sorted(folders):
            media_files = sorted(folders[folder_rel], key=lambda path: path.name)
            sets.append(
                MediaSet(
                    source=source_name,
                    mode="folder-set",
                    set_path=s3ctx.virtual_root / folder_rel,
                    media_files=media_files,
                )
            )
            if max_sets > 0 and len(sets) >= max_sets:
                return sets

    return sets


def discover_sets(
    unsorted_root: Path,
    max_sets: int = 0,
    include_sources: set[str] | None = None,
) -> list[MediaSet]:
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
            videos = [
                path
                for path in collect_media_files_via_find(source_dir, recursive=True)
                if path.suffix.lower() in VIDEO_EXTS
            ]
            videos.sort(
                key=lambda path: (
                    0 if path.suffix.lower() == ".insv" else 1,
                    0 if path.name.upper().startswith("VID_") else 1,
                    path.name,
                )
            )

            chosen_by_key: dict[str, Path] = {}
            passthrough: list[Path] = []
            for video in videos:
                key = canonical_i360_video_key(video.name)
                if not key:
                    passthrough.append(video)
                    continue
                existing = chosen_by_key.get(key)
                if existing is None:
                    chosen_by_key[key] = video
                    continue
                if existing.suffix.lower() != ".insv" and video.suffix.lower() == ".insv":
                    chosen_by_key[key] = video

            videos = sorted(chosen_by_key.values(), key=lambda path: path.name) + passthrough
            for video in videos:
                sets.append(
                    MediaSet(
                        source=source_dir.name,
                        mode="i360-video-set",
                        set_path=video,
                        media_files=[video],
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        if src_lower in {"m3m", "mini"}:
            child_dirs = [path for path in sorted(source_dir.iterdir()) if path.is_dir()]
            for child_dir in child_dirs:
                folder_media_files = collect_media_files_via_find(child_dir, recursive=False)
                if not folder_media_files:
                    continue
                videos = [
                    path for path in folder_media_files if path.suffix.lower() in VIDEO_EXTS
                ]
                images = [
                    path for path in folder_media_files if path.suffix.lower() in IMAGE_EXTS
                ]

                for video in videos:
                    sets.append(
                        MediaSet(
                            source=source_dir.name,
                            mode="i360-video-set",
                            set_path=video,
                            media_files=[video],
                        )
                    )
                    if max_sets > 0 and len(sets) >= max_sets:
                        return sets

                if images:
                    sets.append(
                        MediaSet(
                            source=source_dir.name,
                            mode="folder-set",
                            set_path=child_dir,
                            media_files=images,
                        )
                    )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets

            loose_media = collect_media_files_via_find(source_dir, recursive=False)
            if loose_media:
                sets.append(
                    MediaSet(
                        source=source_dir.name,
                        mode="folder-set",
                        set_path=source_dir,
                        media_files=loose_media,
                    )
                )
                if max_sets > 0 and len(sets) >= max_sets:
                    return sets
            continue

        for dirpath, _, filenames in os.walk(source_dir):
            media_files = [
                Path(dirpath) / name
                for name in filenames
                if (Path(dirpath) / name).suffix.lower() in MEDIA_EXTS
            ]
            if not media_files:
                continue
            media_files.sort(key=lambda path: path.name)
            sets.append(
                MediaSet(
                    source=source_dir.name,
                    mode="folder-set",
                    set_path=Path(dirpath),
                    media_files=media_files,
                )
            )
            if max_sets > 0 and len(sets) >= max_sets:
                return sets

    return sets
