"""Build validated Insta360 Desktop MediaSDK sample commands.

This module owns the pure command, sizing, codec, and model-selection contracts. Source
probing, environment defaults, subprocess execution, and CLI behavior belong to
``i360_media_sdk_adapter``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MediaSdkCommandSettings:
    """Describe one resolved Desktop MediaSDK stitching invocation.

    Attributes:
        inputs: Ordered raw Insta360 source paths for one segment.
        output: Destination MP4 path.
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


def resolve_output_size(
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


def resolve_model_root(
    model_root_dir: str | None,
    ai_stitching_model: str | None,
) -> str | None:
    """Resolve an explicit model root or the parent of one configured model.

    Args:
        model_root_dir: Preferred model directory from CLI or environment configuration.
        ai_stitching_model: Optional path to one AI stitching model.

    Returns:
        The configured root, the model's parent directory, or ``None``.
    """

    if model_root_dir:
        return model_root_dir
    if ai_stitching_model:
        return str(Path(ai_stitching_model).parent)
    return None


def build_mediasdk_command(settings: MediaSdkCommandSettings) -> list[str]:
    """Build the official Desktop MediaSDK sample command line.

    Args:
        settings: Fully resolved command settings.

    Returns:
        Executable and ordered argument vector for ``subprocess``.

    Raises:
        ValueError: If an input, output, stitch, codec, bitrate, or model contract is invalid.
    """

    _validate_settings(settings)
    stitch_type = _sdk_stitch_type(settings.stitch_type)
    output_size = resolve_output_size(settings.output_size)
    command = [
        settings.sdk_binary,
        "-inputs",
        *settings.inputs,
        "-output",
        settings.output,
        "-stitch_type",
        stitch_type,
        "-output_size",
        output_size,
    ]
    command.extend(_model_args(settings.model_root_dir, stitch_type=stitch_type))
    if settings.enable_flowstate:
        command.append("-enable_flowstate")
    command.extend(_codec_args(settings))
    command.extend(_bitrate_args(settings.output_bitrate))
    return command


def _validate_settings(settings: MediaSdkCommandSettings) -> None:
    """Reject incomplete source, destination, and resolved-size settings."""

    if not settings.inputs:
        raise ValueError("at least one --input is required")
    if not settings.output.endswith(".mp4"):
        raise ValueError("--output must end with .mp4 for video stitching")
    if settings.output_size == "auto":
        raise ValueError("MediaSDK command settings require a resolved output size")


def _model_args(model_root_dir: str | None, *, stitch_type: str) -> list[str]:
    """Return model flags or reject AI stitching without a model root."""

    if model_root_dir:
        return ["-model_root_dir", model_root_dir]
    if stitch_type == "aistitch":
        raise ValueError(
            "AI stitching requires --model-root-dir, --ai-stitching-model, "
            "or I360_MEDIASDK_MODEL_ROOT"
        )
    return []


def _codec_args(settings: MediaSdkCommandSettings) -> list[str]:
    """Return validated MediaSDK codec-selection flags."""

    args: list[str] = []
    if settings.software_encode:
        args.append("-enable_soft_encode")
    if settings.software_decode:
        args.append("-enable_soft_decode")
    if settings.encoding == "h265":
        args.append("-enable_h265_encoder")
    elif settings.encoding != "h264":
        raise ValueError(f"unsupported encoding: {settings.encoding}")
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


def _sdk_stitch_type(value: str) -> str:
    """Map stable adapter names to Desktop MediaSDK sample names."""

    if value == "aiflow":
        return "aistitch"
    if value in {"template", "optflow", "dynamicstitch"}:
        return value
    raise ValueError(f"unsupported stitch type: {value}")


__all__ = [
    "MediaSdkCommandSettings",
    "build_mediasdk_command",
    "resolve_model_root",
    "resolve_output_size",
]
