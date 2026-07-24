"""Own ffmpeg command construction and ffprobe parsing for local frame extraction.

The local :mod:`splat.scripts.extract_video_frames` command owns argument parsing, user-facing
progress, and process execution. This module owns the deterministic processing contract so
other local preprocessing tools can build the same commands without importing CLI behavior.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FrameExtractionSettings:
    """Frame-selection and JPEG-output settings for one or more source videos.

    Attributes:
        output_dir: Directory where JPEG frames are written.
        fps: Optional output frame rate. It cannot be combined with ``interval``.
        interval: Optional source-frame interval. It cannot be combined with ``fps``.
        quality: JPEG quality from 1 through 100.
        prefix: Prefix used before the six-digit output frame number.
    """

    output_dir: Path
    fps: float | None = None
    interval: int | None = None
    quality: int = 95
    prefix: str = "frame"

    def validation_error(self) -> str | None:
        """Return an operator-facing validation error, or ``None`` when settings are valid.

        Returns:
            A stable CLI error message when settings are invalid, otherwise ``None``.
        """

        if self.fps is not None and self.interval is not None:
            return "--fps and --interval are mutually exclusive"
        if not 1 <= self.quality <= 100:
            return "--quality must be between 1 and 100"
        return None


@dataclass(frozen=True)
class VideoInfo:
    """Metadata parsed from the selected video stream's ffprobe CSV response.

    Attributes:
        fps: Native video frame rate in frames per second.
        duration: Video duration in seconds.
        frame_count: Reported video-frame count, or zero when ffprobe omits it.
    """

    fps: float
    duration: float
    frame_count: int


def build_frame_extraction_command(
    input_video: Path,
    settings: FrameExtractionSettings,
) -> list[str]:
    """Build the ffmpeg command for one source video.

    Args:
        input_video: Existing or planned source video path.
        settings: Validated frame-selection and output settings.

    Returns:
        The ffmpeg command, including its JPEG output pattern.

    Raises:
        ValueError: If ``settings`` contains conflicting selection modes or an invalid quality.
    """

    if error := settings.validation_error():
        raise ValueError(error)

    command = ["ffmpeg", "-i", str(input_video)]
    if settings.fps is not None:
        command.extend(["-vf", f"fps={settings.fps}"])
    elif settings.interval is not None:
        command.extend(["-vf", f"select='not(mod(n\\,{settings.interval}))'", "-vsync", "vfr"])
    command.extend(["-q:v", str(101 - settings.quality)])
    command.append(str(settings.output_dir / f"{settings.prefix}_%06d.jpg"))
    return command


def build_video_info_command(video_path: Path) -> list[str]:
    """Build the ffprobe command that reports one video's frame metadata.

    Args:
        video_path: Video path passed to ffprobe.

    Returns:
        The ffprobe command whose stdout is parsed by :func:`parse_video_info`.
    """

    return [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-count_frames",
        "-show_entries",
        "stream=nb_read_frames,r_frame_rate,duration",
        "-of",
        "csv=p=0",
        str(video_path),
    ]


def parse_video_info(payload: str) -> VideoInfo | None:
    """Parse ffprobe's CSV response into normalized frame metadata.

    Args:
        payload: Stdout from :func:`build_video_info_command`.

    Returns:
        Parsed frame metadata, or ``None`` when ffprobe omits the required fps and duration
        fields.

    Raises:
        ValueError: If a present fps, duration, or frame-count field is not numeric.
    """

    parts = payload.strip().split(",")
    if len(parts) < 2:
        return None
    return VideoInfo(
        fps=_parse_frame_rate(parts[0]),
        duration=float(parts[1]),
        frame_count=int(parts[2]) if len(parts) > 2 else 0,
    )


def output_prefix_for_video(
    base_prefix: str,
    video_path: Path,
    *,
    video_count: int,
) -> str:
    """Return the per-video output prefix without colliding in multi-video runs.

    Args:
        base_prefix: User-selected frame filename prefix.
        video_path: Current video being processed.
        video_count: Number of source videos in the command invocation.

    Returns:
        ``base_prefix`` for one video, or a prefix including the current video stem otherwise.
    """

    if video_count > 1:
        return f"{base_prefix}_{video_path.stem}_"
    return base_prefix


def _parse_frame_rate(value: str) -> float:
    """Parse one ffprobe frame-rate field, including fractional frame rates.

    Args:
        value: Decimal or numerator/denominator frame-rate field from ffprobe.

    Returns:
        The numeric frame rate, with a zero denominator represented as ``0.0``.

    Raises:
        ValueError: If the field is not a valid decimal or fraction.
    """

    if "/" not in value:
        return float(value)
    numerator, denominator = map(float, value.split("/"))
    return numerator / denominator if denominator != 0 else 0.0
