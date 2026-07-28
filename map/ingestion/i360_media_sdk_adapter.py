"""Command adapter for Insta360 Desktop MediaSDK stitching binaries."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any


DEFAULT_SDK_BINARY = "ins_mediasdk_stitcher"


def build_mediasdk_command(
    *,
    inputs: list[str],
    output: str,
    stitch_type: str,
    enable_flowstate: bool,
    encoding: str,
    output_bitrate: str,
    output_size: str,
    sdk_binary: str,
    model_root_dir: str | None,
    ai_stitching_model: str | None,
    ffprobe_binary: str = "ffprobe",
    software_encode: bool = False,
    software_decode: bool = False,
) -> list[str]:
    """Build the official Desktop MediaSDK sample command line."""

    if not inputs:
        raise ValueError("at least one --input is required")
    if not output.endswith(".mp4"):
        raise ValueError("--output must end with .mp4 for video stitching")
    resolved_size = _resolve_output_size(
        output_size,
        inputs=inputs,
        ffprobe_binary=ffprobe_binary,
    )
    command = [
        sdk_binary,
        "-inputs",
        *inputs,
        "-output",
        output,
        "-stitch_type",
        _sdk_stitch_type(stitch_type),
        "-output_size",
        resolved_size,
    ]
    resolved_model_root = (
        model_root_dir
        or _model_root_from_model(ai_stitching_model)
        or _find_ai_stitching_model_root()
    )
    if resolved_model_root:
        command.extend(["-model_root_dir", resolved_model_root])
    if enable_flowstate:
        command.append("-enable_flowstate")
    if software_encode:
        command.append("-enable_soft_encode")
    if software_decode:
        command.append("-enable_soft_decode")
    if encoding == "h265":
        command.append("-enable_h265_encoder")
    elif encoding != "h264":
        raise ValueError(f"unsupported encoding: {encoding}")
    if output_bitrate != "source":
        command.extend(["-bitrate", str(_positive_int(output_bitrate, "--output-bitrate"))])
    if _sdk_stitch_type(stitch_type) == "aistitch":
        if not resolved_model_root:
            raise ValueError(
                "AI stitching requires --model-root-dir, --ai-stitching-model, "
                "or I360_MEDIASDK_MODEL_ROOT"
            )
    return command


def run_adapter(argv: list[str] | None = None) -> int:
    """Parse adapter arguments and run the configured SDK stitching binary."""

    args = _parser().parse_args(argv)
    command = build_mediasdk_command(
        inputs=args.input,
        output=args.output,
        stitch_type=args.stitch_type,
        enable_flowstate=args.enable_flowstate,
        encoding=args.encoding,
        output_bitrate=args.output_bitrate,
        output_size=args.output_size,
        sdk_binary=args.sdk_binary,
        model_root_dir=args.model_root_dir,
        ai_stitching_model=args.ai_stitching_model,
        software_encode=args.software_encode,
        software_decode=args.software_decode,
    )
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
        "--projection", choices=("equirectangular",), default="equirectangular"
    )
    parser.add_argument(
        "--stitch-type",
        choices=("template", "optflow", "dynamicstitch", "aiflow"),
        default="aiflow",
    )
    parser.add_argument("--enable-flowstate", action="store_true")
    parser.add_argument("--preserve-metadata", action="store_true")
    parser.add_argument("--quality", default="mezzanine")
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


def _resolve_output_size(
    value: str,
    *,
    inputs: list[str],
    ffprobe_binary: str,
) -> str:
    """Resolve ``auto`` output size from the first source video stream."""

    if value != "auto":
        width, height = _parse_size(value)
        return f"{width}x{height}"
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
                inputs[0],
            ],
            text=True,
        )
    )
    stream = next(
        (item for item in metadata.get("streams", []) if item.get("codec_type") == "video"),
        None,
    )
    if stream is None:
        raise ValueError(f"could not determine source video size: {inputs[0]}")
    width = _positive_int(stream.get("width"), "source width")
    height = _positive_int(stream.get("height"), "source height")
    if width >= height * 1.8:
        output_width, output_height = width, height
    else:
        output_width, output_height = width * 2, height
    return _even_2_to_1_size(output_width, output_height)


def _parse_size(value: str) -> tuple[int, int]:
    """Parse and validate a 2:1 output size string."""

    try:
        width_text, height_text = value.lower().split("x", 1)
    except ValueError as error:
        raise ValueError(f"invalid --output-size: {value}") from error
    return (
        _positive_int(width_text, "output width"),
        _positive_int(height_text, "output height"),
    )


def _even_2_to_1_size(width: int, height: int) -> str:
    """Return an even 2:1 size accepted by MediaSDK."""

    width -= width % 2
    height -= height % 2
    if width != height * 2:
        height = width // 2
        height -= height % 2
        width = height * 2
    if width <= 0 or height <= 0:
        raise ValueError("resolved output size must be positive")
    return f"{width}x{height}"


def _positive_int(value: Any, label: str) -> int:
    """Return a positive integer value or raise a labeled error."""

    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be an integer") from error
    if parsed <= 0:
        raise ValueError(f"{label} must be positive")
    return parsed


def _sdk_stitch_type(value: str) -> str:
    """Map stable adapter names to Desktop MediaSDK sample names."""

    if value == "aiflow":
        return "aistitch"
    if value in {"template", "optflow", "dynamicstitch"}:
        return value
    raise ValueError(f"unsupported stitch type: {value}")


def _model_root_from_model(value: str | None) -> str | None:
    """Return the parent model root when a single model path is configured."""

    if not value:
        return None
    return str(Path(value).parent)


def _find_ai_stitching_model_root() -> str | None:
    """Return the configured model root when it contains an AI stitch model."""

    root = os.environ.get("I360_MEDIASDK_MODEL_ROOT")
    if not root:
        return None
    candidates = sorted(Path(root).glob("**/*"))
    for candidate in candidates:
        if candidate.is_file() and "stitch" in candidate.name.lower():
            return str(Path(root))
    return None


def main() -> int:
    """Console entrypoint for ``ihv-i360-media-sdk-stitch``."""

    return run_adapter()


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_SDK_BINARY",
    "build_mediasdk_command",
    "main",
    "run_adapter",
]
