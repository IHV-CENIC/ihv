#!/usr/bin/env python3
"""
Extract frames from video files for use in COLMAP reconstruction.

Supports:
- Multiple video formats (mp4, mov, avi, etc. - anything ffmpeg can read)
- Configurable frame extraction rate (fps or frame interval)
- Quality control via output format and quality settings
- Parallel processing for multiple videos

This file serves two roles:
- it is the standalone local helper under ``splat/scripts/python/``
- it is copied into the COLMAP runtime image at ``/opt/splat/scripts/extract_video_frames.py``
  so local preprocessing and in-cluster execution share the same frame-selection logic

Usage:
    # Extract 1 frame per second
    python3 extract_video_frames.py --input video.mp4 --output frames/ --fps 1

    # Extract every 30th frame
    python3 extract_video_frames.py --input video.mp4 --output frames/ --interval 30

    # Extract from multiple videos (combine into single frame set)
    python3 extract_video_frames.py --input vid1.mp4 vid2.mp4 --output frames/ --fps 2

    # Extract with quality settings
    python3 extract_video_frames.py --input video.mp4 --output frames/ --fps 1 --quality 95
"""

import argparse
import subprocess
import sys
from pathlib import Path


def log(msg):
    """Log a message to stderr with a consistent prefix."""
    print(f"[extract_frames] {msg}", file=sys.stderr)


def extract_frames_ffmpeg(
    input_video: Path,
    output_dir: Path,
    fps: float | None = None,
    interval: int | None = None,
    quality: int = 95,
    prefix: str = "frame",
) -> bool:
    """
    Extract frames from a video using ffmpeg.

    Args:
        input_video: Path to input video file
        output_dir: Directory to save extracted frames
        fps: Target frame rate (frames per second) - mutually exclusive with interval
        interval: Extract every Nth frame - mutually exclusive with fps
        quality: JPEG quality (1-100, higher is better)
        prefix: Prefix for output frame filenames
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
    log(f"Command: {' '.join(cmd)}")

    try:
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
        )
        log(f"✓ Successfully extracted frames from {input_video.name}")
        return True
    except subprocess.CalledProcessError as e:
        log(f"ERROR: Failed to extract frames from {input_video.name}")
        log(f"stderr: {e.stderr}")
        return False


def get_video_info(video_path: Path):
    """Get video metadata using ffprobe."""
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
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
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
    except Exception as e:
        log(f"WARNING: Could not get video info for {video_path.name}: {e}")

    return None


def main():
    """CLI entrypoint: extract frames from one or more videos using ffmpeg."""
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

    args = parser.parse_args()

    # Validate arguments
    if args.fps is not None and args.interval is not None:
        log("ERROR: --fps and --interval are mutually exclusive")
        sys.exit(1)

    if args.quality < 1 or args.quality > 100:
        log("ERROR: --quality must be between 1 and 100")
        sys.exit(1)

    # Convert paths
    output_dir = Path(args.output)
    video_paths = [Path(v) for v in args.input]

    # Validate input videos
    for video_path in video_paths:
        if not video_path.exists():
            log(f"ERROR: Video file not found: {video_path}")
            sys.exit(1)

    log(f"Extracting frames from {len(video_paths)} video(s)")
    log(f"Output directory: {output_dir}")
    if args.fps:
        log(f"Frame rate: {args.fps} fps")
    elif args.interval:
        log(f"Frame interval: every {args.interval} frames")
    else:
        log("Frame rate: all frames")
    log(f"Quality: {args.quality}")

    # Extract frames from each video
    success_count = 0
    for i, video_path in enumerate(video_paths):
        # Get video info
        info = get_video_info(video_path)
        if info:
            log(f"Video {i + 1}/{len(video_paths)}: {video_path.name}")
            log(f"  Duration: {info['duration']:.2f}s")
            log(f"  Native FPS: {info['fps']:.2f}")
            log(f"  Total frames: {info['frame_count']}")

        # Use video name as prefix if multiple videos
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

    # Summary
    frame_count = len(list(output_dir.glob("*.jpg")))
    log("")
    log("Extraction complete:")
    log(f"  Videos processed: {success_count}/{len(video_paths)}")
    log(f"  Total frames extracted: {frame_count}")
    log(f"  Output directory: {output_dir}")

    if success_count < len(video_paths):
        sys.exit(1)


if __name__ == "__main__":
    main()
