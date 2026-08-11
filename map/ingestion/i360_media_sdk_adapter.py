"""Run the repo-owned Insta360 Desktop MediaSDK command adapter.

CLI parsing, environment defaults, source probing, and subprocess execution live here. Pure
command validation and assembly belong to ``i360_media_sdk_command``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess

from map.ingestion import i360_media_sdk_command


DEFAULT_SDK_BINARY = "ins_mediasdk_stitcher"


def run_adapter(argv: list[str] | None = None) -> int:
    """Parse adapter arguments and run the configured SDK stitching binary."""

    args = _parser().parse_args(argv)
    source_size = _source_video_size(args.input[0]) if args.output_size == "auto" else None
    settings = i360_media_sdk_command.MediaSdkCommandSettings(
        inputs=tuple(args.input),
        output=args.output,
        stitch_type=args.stitch_type,
        enable_flowstate=args.enable_flowstate,
        encoding=args.encoding,
        output_bitrate=args.output_bitrate,
        output_size=i360_media_sdk_command.resolve_output_size(
            args.output_size,
            source_size=source_size,
        ),
        sdk_binary=args.sdk_binary,
        model_root_dir=i360_media_sdk_command.resolve_model_root(
            args.model_root_dir,
            args.ai_stitching_model,
        ),
        software_encode=args.software_encode,
        software_decode=args.software_decode,
    )
    command = i360_media_sdk_command.build_mediasdk_command(settings)
    subprocess.run(command, check=True)
    return 0


def _parser() -> argparse.ArgumentParser:
    """Return the stable adapter argument parser."""

    parser = argparse.ArgumentParser(
        description="Run Insta360 Desktop MediaSDK stitching with repo-standard flags."
    )
    parser.add_argument("--input", action="append", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--stitch-type",
        choices=("template", "optflow", "dynamicstitch", "aiflow"),
        default="aiflow",
    )
    parser.add_argument("--enable-flowstate", action="store_true")
    parser.add_argument("--software-encode", action="store_true")
    parser.add_argument("--software-decode", action="store_true")
    parser.add_argument("--encoding", choices=("h264", "h265"), default="h265")
    parser.add_argument("--output-bitrate", default="source")
    parser.add_argument("--output-size", default="auto")
    parser.add_argument(
        "--sdk-binary",
        default=os.environ.get("I360_MEDIASDK_STITCH_BINARY", DEFAULT_SDK_BINARY),
    )
    parser.add_argument(
        "--model-root-dir",
        default=os.environ.get("I360_MEDIASDK_MODEL_ROOT"),
    )
    parser.add_argument(
        "--ai-stitching-model",
        default=os.environ.get("I360_AI_STITCHING_MODEL"),
    )
    return parser


def _source_video_size(source: str, *, ffprobe_binary: str = "ffprobe") -> tuple[int, int]:
    """Probe the first source video stream dimensions.

    Args:
        source: First ordered raw video input.
        ffprobe_binary: Probe executable available in the runtime image.

    Returns:
        Positive source width and height.

    Raises:
        ValueError: If ffprobe returns no object-shaped video-stream dimensions.
    """

    metadata = json.loads(
        subprocess.check_output(
            [
                ffprobe_binary,
                "-v",
                "error",
                "-show_streams",
                "-select_streams",
                "v:0",
                "-of",
                "json",
                source,
            ],
            text=True,
        )
    )
    if not isinstance(metadata, dict):
        raise ValueError(f"could not determine source video size: {source}")
    streams = metadata.get("streams")
    if not isinstance(streams, list):
        raise ValueError(f"could not determine source video size: {source}")
    stream = next(
        (
            item
            for item in streams
            if isinstance(item, dict) and item.get("codec_type") == "video"
        ),
        None,
    )
    if not isinstance(stream, dict):
        raise ValueError(f"could not determine source video size: {source}")
    width = stream.get("width")
    height = stream.get("height")
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("source width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("source height must be a positive integer")
    return width, height


def main() -> int:
    """Console entrypoint for ``ihv-i360-media-sdk-stitch``."""

    return run_adapter()


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_SDK_BINARY",
    "main",
    "run_adapter",
]
