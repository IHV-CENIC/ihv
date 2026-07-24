#!/usr/bin/env python3
"""Extract video frames for local COLMAP preprocessing.

This package entrypoint handles local video inputs; in-cluster jobs invoke their own runtime
wrapper.

Examples:
    PYTHONPATH=mcp/src python3 -m splat.scripts.extract_video_frames \
        --input video.mp4 --output frames/ --fps 1
    PYTHONPATH=mcp/src python3 -m splat.scripts.extract_video_frames \
        --input video.mp4 --output frames/ --interval 30
"""

from __future__ import annotations

import argparse
import subprocess
from collections.abc import Sequence
from pathlib import Path

from ihv.subprocess_helpers import run_text_command
from splat.scripts.cli_utils import prefixed_stderr_logger, run_cli
from splat.scripts.video_frame_processing import (
    FrameExtractionSettings,
    VideoInfo,
    build_frame_extraction_command,
    build_video_info_command,
    output_prefix_for_video,
    parse_video_info,
)


log = prefixed_stderr_logger("extract_frames")


def _extract_frames(input_video: Path, settings: FrameExtractionSettings) -> bool:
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
        run_text_command(build_frame_extraction_command(input_video, settings), check=True)
    except subprocess.CalledProcessError as exc:
        log(f"ERROR: Failed to extract frames from {input_video.name}")
        if exc.stderr:
            log(f"stderr: {exc.stderr}")
        return False

    log(f"[OK] Successfully extracted frames from {input_video.name}")
    return True


def _get_video_info(video_path: Path) -> VideoInfo | None:
    """Run the documented video-info probe and report failures for the CLI.

    Args:
        video_path: Existing source video to inspect before extraction.

    Returns:
        Parsed video metadata when the probe and CSV parsing succeed, otherwise ``None``.
    """

    try:
        result = run_text_command(build_video_info_command(video_path), check=True)
    except subprocess.CalledProcessError as exc:
        log(f"WARNING: Could not get video info for {video_path.name}")
        if exc.stderr:
            log(f"stderr: {exc.stderr}")
        return None

    try:
        return parse_video_info(result.stdout)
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

    return parser


def run_with_args(args: argparse.Namespace) -> int:
    """Execute frame extraction for parsed CLI arguments."""

    output_dir = Path(args.output)
    video_paths = [Path(v) for v in args.input]
    settings = FrameExtractionSettings(
        output_dir=output_dir,
        fps=args.fps,
        interval=args.interval,
        quality=args.quality,
        prefix=args.prefix,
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
        info = _get_video_info(video_path)
        if info:
            log(f"Video {i + 1}/{len(video_paths)}: {video_path.name}")
            log(f"  Duration: {info.duration:.2f}s")
            log(f"  Native FPS: {info.fps:.2f}")
            log(f"  Total frames: {info.frame_count}")

        success = _extract_frames(
            video_path,
            FrameExtractionSettings(
                output_dir=settings.output_dir,
                fps=settings.fps,
                interval=settings.interval,
                quality=settings.quality,
                prefix=output_prefix_for_video(
                    settings.prefix,
                    video_path,
                    video_count=len(video_paths),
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI entrypoint for frame extraction."""
    return run_cli(build_parser, run_with_args, argv)


if __name__ == "__main__":
    raise SystemExit(main())
