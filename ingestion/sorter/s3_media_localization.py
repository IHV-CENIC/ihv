"""Localize virtual S3 media files into temporary paths for sorter operations.

This module owns S3 object-key construction, retrying AWS CLI downloads, and the
context-managed staging of one media file plus its per-file GPS sidecars.
"""

from __future__ import annotations

import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Iterator

from common.io.subprocess_helpers import run_text_command
from ingestion.sorter.models import S3Context
from storage.s3.s3_cli import aws_cli_base as _aws_cli_base
from storage.s3.s3_uri import s3_uri as _s3_uri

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
    """Join an S3 prefix and relative path into one object key.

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


def cleanup_local_temp_path(temp_root: Path, target_path: Path) -> None:
    """Delete a staged file and prune now-empty parent directories.

    Args:
        temp_root: Root temporary directory that must be preserved.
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


def s3_download_rel(s3ctx: S3Context, rel_posix: str) -> Path:
    """Download one relative media path into the S3 temporary root.

    Args:
        s3ctx: S3 context describing the source bucket and temporary root.
        rel_posix: Relative path to download.

    Returns:
        The staged local file path.

    Raises:
        RuntimeError: If the AWS CLI copy fails after configured retries.
    """
    rel = rel_posix.strip("/")
    local_path = s3ctx.temp_root / rel
    if local_path.exists():
        return local_path

    key = s3_key_from_rel(s3ctx.prefix, rel)
    source = _s3_uri(s3ctx.bucket, key)
    cmd = [
        *_aws_cli_base(s3ctx.endpoint_url),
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


@contextmanager
def temporary_s3_download(s3ctx: S3Context, rel_posix: str) -> Iterator[Path]:
    """Stage one S3 file and remove it when its consumer finishes or fails."""

    local_path = s3_download_rel(s3ctx, rel_posix)
    try:
        yield local_path
    finally:
        cleanup_local_temp_path(s3ctx.temp_root, local_path)


@contextmanager
def ensure_s3_media_local(s3ctx: S3Context, virtual_media_file: Path) -> Iterator[Path]:
    """Yield a staged virtual media file together with its matching sidecars.

    Args:
        s3ctx: S3 context describing the source bucket and temporary root.
        virtual_media_file: Media file path in the virtual media tree.

    Yields:
        The local media file path inside the temporary download root.
    """
    rel = rel_posix_from_virtual(virtual_media_file, s3ctx.virtual_root)
    stem = virtual_media_file.stem
    parent_rel = str(Path(rel).parent)

    with ExitStack() as downloads:
        local_media = downloads.enter_context(temporary_s3_download(s3ctx, rel))
        for ext in (".gpx", ".csv", ".srt"):
            for candidate_ext in (ext, ext.upper()):
                sidecar_rel = (Path(parent_rel) / f"{stem}{candidate_ext}").as_posix()
                if s3_key_from_rel(s3ctx.prefix, sidecar_rel) in s3ctx.key_set:
                    downloads.enter_context(temporary_s3_download(s3ctx, sidecar_rel))
                    break
        yield local_media


__all__ = [
    "S3_DOWNLOAD_ATTEMPTS",
    "S3_DOWNLOAD_RETRY_DELAYS_SECONDS",
    "cleanup_local_temp_path",
    "ensure_s3_media_local",
    "rel_posix_from_virtual",
    "s3_download_rel",
    "s3_key_from_rel",
    "temporary_s3_download",
]
