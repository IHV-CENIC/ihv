#!/usr/bin/env python3
"""Own complete local video-frame extraction for COLMAP preprocessing.

This owner validates selection once, probes each source, builds ffmpeg commands, and
reports extraction results. In-cluster jobs invoke their own runtime wrapper.

Examples:
    PYTHONPATH=mcp/src python3 -m splat.scripts.extract_video_frames \
        --input video.mp4 --output frames/ --fps 1
    PYTHONPATH=mcp/src python3 -m splat.scripts.extract_video_frames \
        --input video.mp4 --output frames/ --interval 30
"""

from __future__ import annotations

import argparse
import subprocess
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
from splat.scripts.cli_utils import prefixed_stderr_logger, run_cli as _run_cli


@dataclass(frozen=True)
class _FrameExtractionSettings:
    """Frame-selection and JPEG-output settings for one or more source videos.

    Attributes:
        output_dir: Directory where JPEG frames are written.
        fps: Optional output frame rate. It cannot be combined with ``interval``.
        interval: Optional source-frame interval. It cannot be combined with ``fps``.
        quality: JPEG quality from 1 through 100.
        prefix: Prefix used before the six-digit output frame number.
        frame_indices: Optional ordered source frame selection, excluding fps and interval.
        max_dimension: Optional maximum output dimension, preserving aspect ratio.
    """

    output_dir: Path
    fps: float | None = None
    interval: int | None = None
    quality: int = 95
    prefix: str = "frame"
    frame_indices: tuple[int, ...] | None = None
    max_dimension: int | None = None

    def validation_error(self) -> str | None:
        """Return an operator-facing validation error, or ``None`` when settings are valid.

        Returns:
            A stable CLI error message when settings are invalid, otherwise ``None``.
        """

        if self.frame_indices is not None:
            if self.fps is not None or self.interval is not None:
                return "--frame-indices cannot be combined with --fps or --interval"
            if (
                not self.frame_indices
                or self.frame_indices[0] < 0
                or tuple(sorted(set(self.frame_indices))) != self.frame_indices
            ):
                return "--frame-indices must be ordered unique nonnegative integers"
        if self.max_dimension is not None and self.max_dimension <= 0:
            return "--max-dimension must be positive"
        if self.fps is not None and self.interval is not None:
            return "--fps and --interval are mutually exclusive"
        if not 1 <= self.quality <= 100:
            return "--quality must be between 1 and 100"
        return None


@dataclass(frozen=True)
class _VideoInfo:
    """Metadata parsed from the selected video stream's ffprobe CSV response.

    Attributes:
        fps: Native video frame rate in frames per second.
        duration: Video duration in seconds.
        frame_count: Reported video-frame count, or zero when ffprobe omits it.
    """

    fps: float
    duration: float
    frame_count: int


def _build_frame_extraction_command(
    input_video: Path,
    settings: _FrameExtractionSettings,
) -> list[str]:
    """Build the ffmpeg command for one source video.

    Args:
        input_video: Existing or planned source video path.
        settings: Validated frame-selection and output settings.

    Returns:
        The ffmpeg command, including its JPEG output pattern.
    """

    command = ["ffmpeg", "-i", str(input_video)]
    filters = []
    variable_rate = False
    if settings.frame_indices is not None:
        selection = "+".join(f"eq(n\\,{index})" for index in settings.frame_indices)
        filters.append(f"select='{selection}'")
        variable_rate = True
    elif settings.fps is not None:
        filters.append(f"fps={settings.fps}")
    elif settings.interval is not None:
        filters.append(f"select='not(mod(n\\,{settings.interval}))'")
        variable_rate = True
    if settings.max_dimension is not None:
        size = settings.max_dimension
        filters.append(
            f"scale='min({size},iw)':'min({size},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
        )
    if filters:
        command.extend(["-vf", ",".join(filters)])
    if variable_rate:
        command.extend(["-vsync", "vfr"])
    command.extend(["-q:v", str(101 - settings.quality)])
    command.append(str(settings.output_dir / f"{settings.prefix}_%06d.jpg"))
    return command


def _parse_video_info(payload: str) -> _VideoInfo | None:
    """Parse ffprobe's CSV response into normalized frame metadata.

    Args:
        payload: Stdout from the video-stream ffprobe command.

    Returns:
        Parsed frame metadata, or ``None`` when ffprobe omits the required fps and duration
        fields.

    Raises:
        ValueError: If a present fps, duration, or frame-count field is not numeric.
    """

    parts = payload.strip().split(",")
    if len(parts) < 2:
        return None
    return _VideoInfo(
        fps=_parse_frame_rate(parts[0]),
        duration=float(parts[1]),
        frame_count=int(parts[2]) if len(parts) > 2 else 0,
    )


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


log = prefixed_stderr_logger("extract_frames")


def _extract_frames(input_video: Path, settings: _FrameExtractionSettings) -> bool:
    """Run the documented frame-processing command and report its result for the CLI.

    Args:
        input_video: Existing source video to process.
        settings: Validated frame-selection and JPEG-output settings.

    Returns:
        ``True`` when ffmpeg finishes successfully, otherwise ``False``.
    """

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    log(f"Extracting frames from {input_video.name}")
    try:
        run_text_command(_build_frame_extraction_command(input_video, settings), check=True)
    except subprocess.CalledProcessError as exc:
        log(f"ERROR: Failed to extract frames from {input_video.name}")
        if exc.stderr:
            log(f"stderr: {exc.stderr}")
        return False

    log(f"[OK] Successfully extracted frames from {input_video.name}")
    return True


def _get_video_info(video_path: Path) -> _VideoInfo | None:
    """Run the documented video-info probe and report failures for the CLI.

    Args:
        video_path: Existing source video to inspect before extraction.

    Returns:
        Parsed video metadata when the probe and CSV parsing succeed, otherwise ``None``.
    """

    try:
        result = run_text_command(
            [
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
            ],
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        log(f"WARNING: Could not get video info for {video_path.name}")
        if exc.stderr:
            log(f"stderr: {exc.stderr}")
        return None

    try:
        return _parse_video_info(result.stdout)
    except ValueError as exc:
        log(f"WARNING: Could not parse video info for {video_path.name}: {exc}")
        return None


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for frame extraction."""
    parser = argparse.ArgumentParser(
        description="Extract frames from video files for COLMAP reconstruction"
    )
    parser.add_argument(
        "--input",
        "-i",
        nargs="+",
        required=True,
        help="Input video file(s)",
    )
    parser.add_argument(
        "--output",
        "-o",
        required=True,
        help="Output directory for extracted frames",
    )
    parser.add_argument(
        "--fps",
        type=float,
        help=(
            "Extract frames at this rate (frames per second). "
            "Mutually exclusive with --interval."
        ),
    )
    parser.add_argument(
        "--interval",
        type=int,
        help="Extract every Nth frame. Mutually exclusive with --fps.",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=95,
        help="JPEG quality (1-100, default: 95)",
    )
    parser.add_argument(
        "--prefix",
        type=str,
        default="frame",
        help="Prefix for output frame filenames (default: frame)",
    )

    parser.add_argument(
        "--frame-indices", help="Explicit comma-separated source frame indices"
    )
    parser.add_argument("--max-dimension", type=int, help="Maximum output image dimension")
    parser.add_argument(
        "--skip-probe", action="store_true", help="Use previously verified source metadata"
    )
    return parser


def run_with_args(args: argparse.Namespace) -> int:
    """Execute frame extraction for parsed CLI arguments."""

    output_dir = Path(args.output)
    video_paths = [Path(v) for v in args.input]
    try:
        frame_indices = (
            tuple(int(index) for index in args.frame_indices.split(","))
            if args.frame_indices is not None
            else None
        )
    except ValueError:
        log("ERROR: --frame-indices must be ordered unique nonnegative integers")
        return 1
    settings = _FrameExtractionSettings(
        output_dir=output_dir,
        fps=args.fps,
        interval=args.interval,
        quality=args.quality,
        prefix=args.prefix,
        frame_indices=frame_indices,
        max_dimension=args.max_dimension,
    )
    if error := settings.validation_error():
        log(f"ERROR: {error}")
        return 1

    for video_path in video_paths:
        if not video_path.exists():
            log(f"ERROR: Video file not found: {video_path}")
            return 1

    log(f"Extracting frames from {len(video_paths)} video(s)")
    log(f"Output directory: {output_dir}")
    if args.fps:
        log(f"Frame rate: {args.fps} fps")
    elif args.interval:
        log(f"Frame interval: every {args.interval} frames")
    else:
        log("Frame rate: all frames")
    log(f"Quality: {args.quality}")

    success_count = 0
    for i, video_path in enumerate(video_paths):
        info = None if args.skip_probe else _get_video_info(video_path)
        if info:
            log(f"Video {i + 1}/{len(video_paths)}: {video_path.name}")
            log(f"  Duration: {info.duration:.2f}s")
            log(f"  Native FPS: {info.fps:.2f}")
            log(f"  Total frames: {info.frame_count}")

        success = _extract_frames(
            video_path,
            replace(
                settings,
                prefix=(
                    f"{settings.prefix}_{video_path.stem}_"
                    if len(video_paths) > 1
                    else settings.prefix
                ),
            ),
        )

        if success:
            success_count += 1

    frame_count = len(list(output_dir.glob("*.jpg")))
    log("")
    log("Extraction complete:")
    log(f"  Videos processed: {success_count}/{len(video_paths)}")
    log(f"  Total frames extracted: {frame_count}")
    log(f"  Output directory: {output_dir}")

    if success_count < len(video_paths):
        return 1

    return 0


main = partial(_run_cli, build_parser, run_with_args)


if __name__ == "__main__":
    raise SystemExit(main())
