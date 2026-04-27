"""GPS S3 localization and download helpers for the sorter.

These helpers translate virtual media paths into S3 downloads, clean up temporary copies,
and parse folder-sidecar GPS points from S3-backed media sets.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ihv_sorter.gps_sidecar import (
    SIDECAR_POINT_EXTS,
    extract_sidecar_points,
    parse_folder_sidecar_points,
)
from ihv_sorter.gps_parsing import parse_points_file
from ihv_sorter.models import S3Context
from ihv_sorter.runtime import aws_cli_base_cmd
from ihv_sorter.subprocess_helpers import run_text_command

S3_DOWNLOAD_ATTEMPTS = 5
S3_DOWNLOAD_RETRY_DELAYS_SECONDS = (1.0, 2.0, 4.0, 8.0)


def rel_posix_from_virtual(path: Path, virtual_root: Path) -> str:
    """Convert a virtual media path into a relative POSIX path.

    Args:
        path: Path inside the virtual media tree.
        virtual_root: Root path used for the virtual media tree.

    Returns:
        The relative path expressed with POSIX separators.
    """
    return path.relative_to(virtual_root).as_posix()


def s3_key_from_rel(prefix: str, rel_posix: str) -> str:
    """Join an S3 prefix and relative path into a single object key.

    Args:
        prefix: S3 prefix that anchors the media tree.
        rel_posix: Relative path expressed with POSIX separators.

    Returns:
        The normalized S3 object key.
    """
    rel = rel_posix.strip("/")
    if prefix:
        return f"{prefix.rstrip('/')}/{rel}" if rel else prefix.rstrip("/")
    return rel


def s3_download_rel(s3ctx: S3Context, rel_posix: str) -> Path:
    """Download one relative media path into the S3 temp root.

    Args:
        s3ctx: S3 context describing the source bucket and temp root.
        rel_posix: Relative path to download.

    Returns:
        The local path to the downloaded file.

    Raises:
        RuntimeError: If the AWS CLI copy fails after the configured retries.
    """
    rel = rel_posix.strip("/")
    local_path = s3ctx.temp_root / rel
    if local_path.exists():
        return local_path

    key = s3_key_from_rel(s3ctx.prefix, rel)
    source = f"s3://{s3ctx.bucket}/{key}"
    cmd = [
        *aws_cli_base_cmd(s3ctx.endpoint_url),
        "s3",
        "cp",
        "--no-progress",
        source,
        str(local_path),
    ]

    for attempt in range(1, S3_DOWNLOAD_ATTEMPTS + 1):
        local_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            proc = run_text_command(cmd)
        except OSError as exc:
            raise RuntimeError(f"Failed to execute AWS CLI copy: {exc}") from exc
        if proc.returncode == 0:
            return local_path

        msg = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cp failure"
        cleanup_local_temp_path(s3ctx.temp_root, local_path)
        if attempt == S3_DOWNLOAD_ATTEMPTS:
            raise RuntimeError(
                f"Failed to download {source} after {S3_DOWNLOAD_ATTEMPTS} attempts: {msg}"
            )
        time.sleep(S3_DOWNLOAD_RETRY_DELAYS_SECONDS[attempt - 1])

    raise RuntimeError(f"Failed to download {source}: retry loop exited unexpectedly")


def cleanup_local_temp_path(temp_root: Path, target_path: Path) -> None:
    """Delete a temporary file and prune now-empty parent directories.

    Args:
        temp_root: Root temporary directory that should be preserved.
        target_path: File path to delete.
    """
    if target_path.exists():
        target_path.unlink()

    current = target_path.parent
    while current != temp_root and current.exists():
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent


@contextmanager
def ensure_s3_media_local(s3ctx: S3Context, virtual_media_file: Path) -> Iterator[Path]:
    """Yield a local copy of a virtual media file and its sidecars.

    Args:
        s3ctx: S3 context describing the source bucket and temp root.
        virtual_media_file: Media file path in the virtual tree.

    Yields:
        The local media file path inside the temporary download root.
    """
    rel = rel_posix_from_virtual(virtual_media_file, s3ctx.virtual_root)
    local_media = s3_download_rel(s3ctx, rel)
    downloaded_paths = [local_media]

    stem = virtual_media_file.stem
    parent_rel = str(Path(rel).parent)
    for ext in (".gpx", ".csv", ".srt"):
        for candidate_ext in (ext, ext.upper()):
            sidecar_rel = (Path(parent_rel) / f"{stem}{candidate_ext}").as_posix()
            if s3_key_from_rel(s3ctx.prefix, sidecar_rel) in s3ctx.key_set:
                downloaded_paths.append(s3_download_rel(s3ctx, sidecar_rel))
                break

    try:
        yield local_media
    finally:
        for local_path in sorted(
            set(downloaded_paths),
            key=lambda path: len(path.parts),
            reverse=True,
        ):
            cleanup_local_temp_path(s3ctx.temp_root, local_path)


def first_file_gps_point(
    media_file: Path,
    *,
    s3ctx: S3Context | None,
) -> tuple[float, float] | None:
    """Extract the first GPS point from a media file's per-file sidecar.

    Checks supported sidecar extensions in order. Returns the first GPS
    point found, or ``None`` when no sidecar yields parseable GPS data.
    Does not invoke exiftool.

    Args:
        media_file: Path to the media file (local path or virtual path for S3
            runs).
        s3ctx: Optional S3 context for remote media.

    Returns:
        The first ``(lon, lat)`` point from the sidecar, or ``None``.
    """
    if s3ctx is None:
        points = extract_sidecar_points(media_file)
        return points[0] if points else None

    rel = rel_posix_from_virtual(media_file, s3ctx.virtual_root)
    stem = media_file.stem
    parent_rel = str(Path(rel).parent)

    for ext in (".srt", ".csv", ".gpx"):
        for candidate_ext in (ext, ext.upper()):
            sidecar_rel = (Path(parent_rel) / f"{stem}{candidate_ext}").as_posix()
            if s3_key_from_rel(s3ctx.prefix, sidecar_rel) not in s3ctx.key_set:
                continue
            local_path = s3_download_rel(s3ctx, sidecar_rel)
            try:
                points = parse_points_file(local_path)
                if points:
                    return points[0]
            finally:
                cleanup_local_temp_path(s3ctx.temp_root, local_path)

    return None


def folder_sidecar_rel_paths(
    s3ctx: S3Context,
    virtual_folder: Path,
) -> list[str]:
    """Collect supported folder-sidecar relative paths for one S3-backed folder.

    Args:
        s3ctx: S3 context describing the source bucket and temp root.
        virtual_folder: Folder path in the virtual tree.

    Returns:
        Relative object paths for supported sidecar files in the folder.
    """
    folder_rel = rel_posix_from_virtual(virtual_folder, s3ctx.virtual_root).strip("/")
    folder_prefix = f"{folder_rel}/" if folder_rel else ""

    candidates: list[str] = []
    for key in s3ctx.keys:
        if s3ctx.prefix and key.startswith(f"{s3ctx.prefix}/"):
            rel = key[len(s3ctx.prefix) + 1 :]
        else:
            rel = key
        if folder_prefix and not rel.startswith(folder_prefix):
            continue
        tail = rel[len(folder_prefix) :] if folder_prefix else rel
        if "/" in tail:
            continue
        if Path(tail).suffix.lower() in SIDECAR_POINT_EXTS:
            candidates.append(rel)
    return candidates


def parse_folder_sidecar_points_s3(
    s3ctx: S3Context,
    virtual_folder: Path,
) -> list[tuple[float, float]]:
    """Parse folder-sidecar GPS points from media that lives in S3.

    Args:
        s3ctx: S3 context describing the source bucket and temp root.
        virtual_folder: Folder path in the virtual tree.

    Returns:
        Parsed longitude/latitude points from the first usable sidecar file, or an empty list.
    """

    def parse_candidate(rel_posix: str) -> list[tuple[float, float]]:
        """Download one S3 sidecar candidate and parse its GPS points."""
        local_path = s3_download_rel(s3ctx, rel_posix)
        try:
            return parse_points_file(local_path)
        finally:
            cleanup_local_temp_path(s3ctx.temp_root, local_path)

    return parse_folder_sidecar_points(
        virtual_folder,
        candidates=folder_sidecar_rel_paths(s3ctx, virtual_folder),
        parse_candidate=parse_candidate,
    )


__all__ = [
    "S3_DOWNLOAD_ATTEMPTS",
    "S3_DOWNLOAD_RETRY_DELAYS_SECONDS",
    "cleanup_local_temp_path",
    "ensure_s3_media_local",
    "first_file_gps_point",
    "parse_folder_sidecar_points_s3",
    "rel_posix_from_virtual",
    "s3_download_rel",
    "s3_key_from_rel",
]
