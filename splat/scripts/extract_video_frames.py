#!/usr/bin/env python3
"""Extract video frames for COLMAP preprocessing.

This helper is used both as a checked-in script and as the copy baked into the COLMAP runtime
image so local preprocessing and in-cluster execution share the same frame selection behavior.

Typical usage:
        python3 extract_video_frames.py --input video.mp4 --output frames/ --fps 1
        python3 extract_video_frames.py --input video.mp4 --output frames/ --interval 30
        python3 extract_video_frames.py --input vid1.mp4 vid2.mp4 --output frames/ --fps 2
"""

from __future__ import annotations

import argparse
import subprocess
from collections.abc import Sequence
from pathlib import Path
from runpy import run_path
from typing import Any


def _load_cli_support() -> tuple[dict[str, Any], Any]:
    """Load CLI bootstrap state and the shared subprocess helper."""
    cli_bootstrap = run_path(str(Path(__file__).resolve().with_name("cli_bootstrap.py")))
    cli_utils = cli_bootstrap["load_cli_utils"](__file__)
    from ihv.subprocess_helpers import run_text_command as imported_run_text_command

    return cli_utils, imported_run_text_command


_cli_utils, run_text_command = _load_cli_support()
run_cli = _cli_utils["run_cli"]
log = _cli_utils["prefixed_stderr_logger"]("extract_frames")


def extract_frames_ffmpeg(
    input_video: Path,
    output_dir: Path,
    fps: float | None = None,
    interval: int | None = None,
    quality: int = 95,
    prefix: str = "frame",
) -> bool:
    """Extract frames from a video using ffmpeg.

    Args:
        input_video: Path to the source video file.
        output_dir: Directory where extracted frames should be written.
        fps: Target frame rate in frames per second.
        interval: Extract every Nth frame instead of using fps.
        quality: JPEG quality from 1 to 100.
        prefix: Prefix for output frame filenames.

    Returns:
        True when frame extraction succeeds, otherwise False.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    # Build ffmpeg command
    cmd = ["ffmpeg", "-i", str(input_video)]

    # Frame selection filter
    if fps is not None:
        # Extract at specified fps
        cmd.extend(["-vf", f"fps={fps}"])
    elif interval is not None:
        # Extract every Nth frame
        cmd.extend(["-vf", f"select='not(mod(n\\,{interval}))'", "-vsync", "vfr"])
    else:
        # Default: extract all frames
        pass

    # Quality settings
    # ffmpeg quality scale is inverse (2=high, 31=low)
    cmd.extend(["-q:v", str(101 - quality)])

    # Output pattern
    output_pattern = str(output_dir / f"{prefix}_%06d.jpg")
    cmd.append(output_pattern)

    log(f"Extracting frames from {input_video.name}")
    try:
        run_text_command(cmd, check=True)
    except subprocess.CalledProcessError as exc:
        log(f"ERROR: Failed to extract frames from {input_video.name}")
        if exc.stderr:
            log(f"stderr: {exc.stderr}")
        return False

    log(f"[OK] Successfully extracted frames from {input_video.name}")
    return True


def get_video_info(video_path: Path) -> dict[str, float | int] | None:
    """Get video metadata using ffprobe.

    Args:
        video_path: Path to the video file to inspect.

    Returns:
        A dictionary with fps, duration, and frame_count values when probing succeeds,
        otherwise ``None``.
    """
    cmd = [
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

    try:
        result = run_text_command(cmd, check=True)
    except subprocess.CalledProcessError as exc:
        log(f"WARNING: Could not get video info for {video_path.name}")
        if exc.stderr:
            log(f"stderr: {exc.stderr}")
        return None

    try:
        parts = result.stdout.strip().split(",")
        if len(parts) >= 2:
            fps_str = parts[0]
            if "/" in fps_str:
                num, den = map(float, fps_str.split("/"))
                fps = num / den if den != 0 else 0
            else:
                fps = float(fps_str)

            duration = float(parts[1]) if len(parts) > 1 else 0
            frame_count = int(parts[2]) if len(parts) > 2 else 0

            return {
                "fps": fps,
                "duration": duration,
                "frame_count": frame_count,
            }
    except (TypeError, ValueError) as exc:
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

    # Validate arguments
    if args.fps is not None and args.interval is not None:
        log("ERROR: --fps and --interval are mutually exclusive")
        return 1

    if args.quality < 1 or args.quality > 100:
        log("ERROR: --quality must be between 1 and 100")
        return 1

    output_dir = Path(args.output)
    video_paths = [Path(v) for v in args.input]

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
        info = get_video_info(video_path)
        if info:
            log(f"Video {i + 1}/{len(video_paths)}: {video_path.name}")
            log(f"  Duration: {info['duration']:.2f}s")
            log(f"  Native FPS: {info['fps']:.2f}")
            log(f"  Total frames: {info['frame_count']}")

        if len(video_paths) > 1:
            prefix = f"{args.prefix}_{video_path.stem}_"
        else:
            prefix = args.prefix

        success = extract_frames_ffmpeg(
            video_path,
            output_dir,
            fps=args.fps,
            interval=args.interval,
            quality=args.quality,
            prefix=prefix,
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
