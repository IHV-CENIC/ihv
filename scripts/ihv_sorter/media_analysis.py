"""Shared helpers for analyzing local and S3-backed media files.

These helpers let callers run one local-file analysis callback against either a local media
path or an S3-backed media path that must be localized first.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

R = TypeVar("R")


def analyze_localized_media_file(
    media_file: Path,
    *,
    s3ctx: Any,
    analyze_local_file: Callable[[Path], R],
    ensure_s3_media_local: Callable[[Any, Path], Any] | None = None,
    missing_s3_helper_message: str = "ensure_s3_media_local is required for S3 media analysis",
) -> R:
    """Run a local-file analysis callback for a local or S3-backed media file.

    Args:
        media_file: Media file path in the local tree or virtual S3 tree.
        s3ctx: Optional S3 context used to localize remote media files.
        analyze_local_file: Callback that consumes a local file path and returns a result.
        ensure_s3_media_local: Optional helper for localizing S3 media files.
        missing_s3_helper_message: Error text used when S3 analysis lacks a localizer.

    Returns:
        The value returned by ``analyze_local_file``.

    Raises:
        ValueError: If ``s3ctx`` is present but no S3 localization helper is supplied.
    """
    if s3ctx is None:
        return analyze_local_file(media_file)

    if ensure_s3_media_local is None:
        raise ValueError(missing_s3_helper_message)

    with ensure_s3_media_local(s3ctx, media_file) as local_media:
        return analyze_local_file(local_media)


__all__ = ["analyze_localized_media_file"]
