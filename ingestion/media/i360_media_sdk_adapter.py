"""Run the repo-owned Insta360 Desktop MediaSDK command adapter.

CLI admission, environment defaults, source probing, private sizing and model policy,
and subprocess execution share this complete operation. Parsed stitch choices and SDK
names use one vocabulary. Image delivery packages this owner directly.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_SDK_BINARY = "ins_mediasdk_stitcher"
_SDK_STITCH_TYPES = {
    "template": "template",
    "optflow": "optflow",
    "dynamicstitch": "dynamicstitch",
    "aiflow": "aistitch",
}


@dataclass(frozen=True)
class _MediaSdkCommandSettings:
    """Describe one resolved Desktop MediaSDK stitching invocation.

    Attributes:
        inputs: Ordered raw Insta360 source paths for one segment.
        output: Destination MP4 path, empty for image sequence export.
        image_sequence_dir: Destination directory for sampled JPEG panoramas.
        frame_indices: Ordered source frame indices for sparse image export.
        image_processing_accel: Optional native image-processing accelerator selection.
        stitch_type: Stable repository stitch strategy name.
        enable_flowstate: Whether to apply camera stabilization.
        encoding: Requested H.264 or H.265 output codec.
        output_bitrate: ``source`` or a positive numeric bitrate.
        output_size: Explicit validated output dimensions.
        sdk_binary: Desktop MediaSDK sample executable.
        model_root_dir: Resolved AI stitching model directory, when available.
        software_encode: Whether MediaSDK must use software encoding.
        software_decode: Whether MediaSDK must use software decoding.
    """

    inputs: tuple[str, ...]
    output: str
    stitch_type: str
    enable_flowstate: bool
    encoding: str
    output_bitrate: str
    output_size: str
    sdk_binary: str
    model_root_dir: str | None
    software_encode: bool = False
    software_decode: bool = False
    image_sequence_dir: str | None = None
    frame_indices: tuple[int, ...] = ()
    image_processing_accel: str | None = None


def _resolve_output_size(
    value: str,
    *,
    source_size: tuple[int, int] | None = None,
) -> str:
    """Resolve an explicit or source-derived MediaSDK output size.

    Args:
        value: ``auto`` or an explicit ``WIDTHxHEIGHT`` value.
        source_size: Probed source width and height, required for ``auto``.

    Returns:
        Validated dimensions, with automatic results normalized to an even 2:1 frame.

    Raises:
        ValueError: If dimensions are absent, malformed, or non-positive.
    """

    if value != "auto":
        width, height = _parse_size(value)
        return f"{width}x{height}"
    if source_size is None:
        raise ValueError("automatic output size requires source dimensions")
    width = _positive_int(source_size[0], "source width")
    height = _positive_int(source_size[1], "source height")
    if width >= height * 1.8:
        output_width, output_height = width, height
    else:
        output_width, output_height = width * 2, height
    return _even_2_to_1_size(output_width, output_height)


def _build_mediasdk_command(settings: _MediaSdkCommandSettings) -> list[str]:
    """Build the official Desktop MediaSDK sample command line.

    Args:
        settings: Settings admitted by the adapter parser with normalized output dimensions.

    Returns:
        Executable and ordered argument vector for ``subprocess``.

    Raises:
        ValueError: If an output, bitrate, or model contract is invalid.
    """

    if settings.image_sequence_dir:
        if settings.output or not settings.frame_indices:
            raise ValueError("image sequence export requires frame indices and no MP4 output")
        output_args = [
            "-image_sequence_dir",
            settings.image_sequence_dir,
            "-image_type",
            "jpg",
            "-export_frame_index",
            "-".join(str(i) for i in settings.frame_indices),
        ]
    else:
        if not settings.output.endswith(".mp4"):
            raise ValueError("--output must end with .mp4 for video stitching")
        if settings.frame_indices:
            raise ValueError("frame indices require --image-sequence-dir")
        output_args = ["-output", settings.output]
    stitch_type = _SDK_STITCH_TYPES[settings.stitch_type]
    output_size = settings.output_size
    command = [
        settings.sdk_binary,
        "-inputs",
        *settings.inputs,
        *output_args,
        "-stitch_type",
        stitch_type,
        "-output_size",
        output_size,
    ]
    if settings.image_processing_accel:
        command.extend(["-image_processing_accel", settings.image_processing_accel])
        if settings.image_processing_accel == "cpu":
            command.append("-disable_cuda")
    command.extend(_model_args(settings.model_root_dir, stitch_type=stitch_type))
    if settings.enable_flowstate:
        command.append("-enable_flowstate")
    command.extend(_codec_args(settings))
    command.extend(_bitrate_args(settings.output_bitrate))
    return command


def _model_args(model_root_dir: str | None, *, stitch_type: str) -> list[str]:
    """Return model flags or reject AI stitching without a model root.

    MediaSDK 3.2 reads the root as a prefix of each model file name. Without a trailing
    separator it finds no model and skips each model feature, such as AI stitching, with only
    a warning.
    """

    if model_root_dir:
        return ["-model_root_dir", model_root_dir.rstrip("/") + "/"]
    if stitch_type == "aistitch":
        raise ValueError(
            "AI stitching requires --model-root-dir, --ai-stitching-model, "
            "or I360_MEDIASDK_MODEL_ROOT"
        )
    return []


def _codec_args(settings: _MediaSdkCommandSettings) -> list[str]:
    """Return validated MediaSDK codec-selection flags."""

    args: list[str] = []
    if settings.software_encode:
        args.append("-enable_soft_encode")
    if settings.software_decode:
        args.append("-enable_soft_decode")
    if settings.encoding == "h265":
        args.append("-enable_h265_encoder")
    return args


def _bitrate_args(output_bitrate: str) -> list[str]:
    """Return a validated explicit bitrate or preserve the source bitrate."""

    if output_bitrate == "source":
        return []
    return ["-bitrate", str(_positive_int(output_bitrate, "--output-bitrate"))]


def _parse_size(value: str) -> tuple[int, int]:
    """Parse and validate an explicit output size string."""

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


def run_adapter(argv: list[str] | None = None) -> int:
    """Parse adapter arguments and run the configured SDK stitching binary."""

    args = _parser().parse_args(argv)
    frame_indices: tuple[int, ...] = ()
    if args.image_sequence_dir or args.frame_indices is not None:
        try:
            frame_indices = tuple(int(i) for i in (args.frame_indices or "").split(","))
        except ValueError as error:
            raise ValueError(
                "frame indices must be ordered unique nonnegative integers"
            ) from error
        if (
            not frame_indices
            or frame_indices[0] < 0
            or tuple(sorted(set(frame_indices))) != frame_indices
        ):
            raise ValueError("frame indices must be ordered unique nonnegative integers")
        if not args.image_sequence_dir:
            raise ValueError("frame indices require --image-sequence-dir")
    if args.allow_terminal_frame_missing and (
        not args.image_sequence_dir or not args.source_frame_count
    ):
        raise ValueError(
            "terminal frame omission requires image export and source frame count"
        )
    if args.source_frame_count is not None and (
        args.source_frame_count <= 0
        or any(index >= args.source_frame_count for index in frame_indices)
    ):
        raise ValueError("frame indices must be within the source frame count")
    source_size = _source_video_size(args.input[0]) if args.output_size == "auto" else None
    settings = _MediaSdkCommandSettings(
        inputs=tuple(args.input),
        output=args.output or "",
        image_sequence_dir=args.image_sequence_dir,
        frame_indices=frame_indices,
        image_processing_accel=args.image_processing_accel,
        stitch_type=args.stitch_type,
        enable_flowstate=args.enable_flowstate,
        encoding=args.encoding,
        output_bitrate=args.output_bitrate,
        output_size=_resolve_output_size(
            args.output_size,
            source_size=source_size,
        ),
        sdk_binary=args.sdk_binary,
        model_root_dir=(
            args.model_root_dir
            or (str(Path(args.ai_stitching_model).parent) if args.ai_stitching_model else None)
        ),
        software_encode=args.software_encode,
        software_decode=args.software_decode,
    )
    command = _build_mediasdk_command(settings)
    if args.image_sequence_dir:
        directory = Path(args.image_sequence_dir)
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise ValueError("frame export directory must be empty")
    subprocess.run(command, check=True)
    if args.image_sequence_dir:
        validate_mediasdk_frame_export(
            directory,
            frame_indices,
            source_frame_count=args.source_frame_count,
            allow_terminal_frame_missing=args.allow_terminal_frame_missing,
        )
    return 0


def validate_mediasdk_frame_export(
    directory: Path,
    frame_indices: tuple[int, ...] | list[int],
    *,
    source_frame_count: int | None = None,
    allow_terminal_frame_missing: bool = False,
) -> list[int]:
    """Verify requested samples, permitting only an explicit native end-frame omission.

    MediaSDK 3.1.1 can omit the final indexed frame of an otherwise valid source.
    All interior samples remain required. Return actual indices for accurate provenance.
    """
    expected = {f"{index}.jpg" for index in frame_indices}
    files = list(directory.iterdir())
    actual = {path.name for path in files}
    missing = expected - actual
    terminal = f"{source_frame_count - 1}.jpg" if source_frame_count else None
    allowed_tail = allow_terminal_frame_missing and missing == {terminal} and bool(actual)
    if (
        actual - expected
        or (missing and not allowed_tail)
        or any(not path.is_file() or path.stat().st_size == 0 for path in files)
    ):
        raise RuntimeError("MediaSDK frame export did not produce all requested images")
    indices = [index for index in frame_indices if f"{index}.jpg" in actual]
    _verify_frame_export([directory / f"{index}.jpg" for index in indices])
    return indices


def _verify_frame_export(files: list[Path]) -> None:
    """Reject blank or frozen native output even when the SDK returns zero.

    Decode the first, middle and last samples with the runtime's FFmpeg. A native
    inference failure can emit valid, identical black JPEGs with a successful exit.
    """
    # The legacy MP4 command adapter remains usable as a standalone stdlib module.
    from common.io.file_hashes import sha256_file

    samples = [files[i] for i in sorted({0, len(files) // 2, len(files) - 1})]
    for path in samples:
        pixels = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-vf",
                "scale=32:16,format=gray",
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-",
            ],
            timeout=30,
        )
        if len(pixels) != 512 or max(pixels) - min(pixels) <= 8:
            raise RuntimeError("MediaSDK frame export contains a blank image")
    if len(samples) > 1 and len({sha256_file(path) for path in samples}) == 1:
        raise RuntimeError("MediaSDK frame export contains identical sampled images")


def _parser() -> argparse.ArgumentParser:
    """Return the stable adapter argument parser."""

    parser = argparse.ArgumentParser(
        description="Run Insta360 Desktop MediaSDK stitching with repo-standard flags."
    )
    parser.add_argument("--input", action="append", required=True)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--output")
    output.add_argument("--image-sequence-dir")
    parser.add_argument("--source-frame-count", type=int)
    parser.add_argument("--allow-terminal-frame-missing", action="store_true")
    parser.add_argument(
        "--frame-indices", help="Ordered zero-based source frame indices, separated by commas"
    )
    parser.add_argument(
        "--stitch-type",
        choices=tuple(_SDK_STITCH_TYPES),
        default="aiflow",
    )
    parser.add_argument("--image-processing-accel", choices=("auto", "cpu"))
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
    "validate_mediasdk_frame_export",
]
