"""Validate and normalize bounded media uploads for the internal STT adapter."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import BinaryIO, Protocol


class SttInputError(ValueError):
    """Raised when an uploaded media file cannot be prepared for transcription."""


class _AudioPreparationSettings(Protocol):
    """Settings consumed while bounding and segmenting one media upload.

    Attributes:
        max_upload_bytes: Maximum accepted source size.
        max_duration_seconds: Maximum accepted media duration.
        segment_seconds: Target duration for normalized WAV segments.
    """

    @property
    def max_upload_bytes(self) -> int:
        """Return the maximum upload size in bytes."""
        ...

    @property
    def max_duration_seconds(self) -> int:
        """Return the maximum duration in seconds."""
        ...

    @property
    def segment_seconds(self) -> int:
        """Return the segment duration in seconds."""
        ...


def prepare_upload_audio(
    source: BinaryIO,
    work_dir: Path,
    settings: _AudioPreparationSettings,
) -> list[Path]:
    """Persist, bound, normalize, and segment one validated media upload.

    Args:
        source: Binary upload stream positioned at its first byte.
        work_dir: Empty request-local directory for the source and WAV segments.
        settings: Upload, duration, and segment bounds.

    Returns:
        Normalized 16 kHz mono WAV segment paths in filename order.

    Raises:
        SttInputError: If the byte count, duration, decode, or media tools fail.
    """

    source_path = work_dir / "upload"
    _write_upload(source, source_path, settings.max_upload_bytes)
    return _prepare_audio(source_path, work_dir, settings)


def validate_media_content_type(content_type: str | None) -> None:
    """Require an audio or video MIME type before model-readiness checks.

    Args:
        content_type: Declared upload MIME type.

    Raises:
        SttInputError: If the upload does not declare audio or video media.
    """

    if not content_type or not content_type.startswith(("audio/", "video/")):
        raise SttInputError("file must have an audio or video content type")


def _write_upload(source: BinaryIO, target: Path, maximum_bytes: int) -> None:
    """Copy a non-empty upload to disk without exceeding its byte limit.

    Args:
        source: Binary upload stream.
        target: Request-local destination path.
        maximum_bytes: Maximum accepted upload size.

    Raises:
        SttInputError: If the upload is empty or exceeds ``maximum_bytes``.
    """

    written = 0
    with target.open("wb") as destination:
        while chunk := source.read(1024 * 1024):
            written += len(chunk)
            if written > maximum_bytes:
                raise SttInputError("file exceeds FIELD_CAPTURE_STT_MAX_UPLOAD_BYTES")
            destination.write(chunk)
    if written == 0:
        raise SttInputError("file must not be empty")


def _prepare_audio(
    source: Path,
    work_dir: Path,
    settings: _AudioPreparationSettings,
) -> list[Path]:
    """Normalize one bounded media file into duration-safe WAV segments.

    Args:
        source: Request-local uploaded media path.
        work_dir: Directory receiving normalized segments.
        settings: Duration and segment bounds.

    Returns:
        Normalized WAV segment paths in filename order.

    Raises:
        SttInputError: If duration exceeds policy or ffmpeg emits no segments.
    """

    duration_seconds = _duration_seconds(source)
    if duration_seconds > settings.max_duration_seconds:
        raise SttInputError("audio exceeds FIELD_CAPTURE_STT_MAX_DURATION_SECONDS")
    segment_pattern = work_dir / "segment-%04d.wav"
    _run_media_tool(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "segment",
            "-segment_time",
            str(settings.segment_seconds),
            "-reset_timestamps",
            "1",
            str(segment_pattern),
        ]
    )
    segments = sorted(work_dir.glob("segment-*.wav"))
    if not segments:
        raise SttInputError("file did not contain decodable audio")
    return segments


def _duration_seconds(source: Path) -> float:
    """Return the positive ffprobe duration for one media file.

    Args:
        source: Request-local uploaded media path.

    Returns:
        Positive media duration in seconds.

    Raises:
        SttInputError: If ffprobe output is not a positive number.
    """

    completed = _run_media_tool(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(source),
        ]
    )
    try:
        duration = float(completed.stdout.strip())
    except ValueError as exc:
        raise SttInputError("could not determine audio duration") from exc
    if duration <= 0:
        raise SttInputError("audio duration must be positive")
    return duration


def _run_media_tool(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run one bounded ffprobe or ffmpeg command and normalize failures.

    Args:
        command: Complete media-tool command and arguments.

    Returns:
        Successful text-mode subprocess result.

    Raises:
        SttInputError: If the tool is missing, fails, or exceeds five minutes.
    """

    try:
        return subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SttInputError("file could not be prepared for transcription") from exc


__all__ = ["SttInputError", "prepare_upload_audio", "validate_media_content_type"]
