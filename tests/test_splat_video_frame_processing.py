"""Regression coverage for local Splat video-frame processing mechanics."""

from __future__ import annotations

from argparse import Namespace
from importlib import import_module
from pathlib import Path

import pytest

from splat.scripts.video_frame_processing import (
    FrameExtractionSettings,
    VideoInfo,
    build_frame_extraction_command,
    build_video_info_command,
    output_prefix_for_video,
    parse_video_info,
)


def test_frame_extraction_command_uses_fps_and_jpeg_quality() -> None:
    """The direct owner builds the existing fps selection and JPEG output arguments."""

    command = build_frame_extraction_command(
        Path("source.mp4"),
        FrameExtractionSettings(
            output_dir=Path("frames"),
            fps=2.5,
            quality=95,
            prefix="capture",
        ),
    )

    assert command == [
        "ffmpeg",
        "-i",
        "source.mp4",
        "-vf",
        "fps=2.5",
        "-q:v",
        "6",
        "frames/capture_%06d.jpg",
    ]


def test_frame_extraction_command_uses_interval_selection() -> None:
    """Interval extraction retains the prior select filter and variable-frame-rate mode."""

    command = build_frame_extraction_command(
        Path("source.mp4"),
        FrameExtractionSettings(output_dir=Path("frames"), interval=30),
    )

    assert command[3:7] == [
        "-vf",
        "select='not(mod(n\\,30))'",
        "-vsync",
        "vfr",
    ]


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        (
            FrameExtractionSettings(output_dir=Path("frames"), fps=1, interval=30),
            "--fps and --interval are mutually exclusive",
        ),
        (
            FrameExtractionSettings(output_dir=Path("frames"), quality=101),
            "--quality must be between 1 and 100",
        ),
    ],
)
def test_frame_extraction_settings_reject_invalid_cli_values(
    settings: FrameExtractionSettings,
    message: str,
) -> None:
    """The shared validation contract protects direct callers as well as the CLI."""

    assert settings.validation_error() == message
    with pytest.raises(ValueError, match=message):
        build_frame_extraction_command(Path("source.mp4"), settings)


def test_video_info_command_and_parser_preserve_fractional_rates() -> None:
    """The ffprobe command and parser retain the established stream CSV protocol."""

    assert build_video_info_command(Path("source.mp4"))[-1] == "source.mp4"
    assert parse_video_info("30000/1001,12.5,375\n") == VideoInfo(
        fps=30000 / 1001,
        duration=12.5,
        frame_count=375,
    )


def test_video_info_parser_handles_empty_and_malformed_payloads() -> None:
    """Missing fields return no metadata while invalid numeric fields remain observable."""

    assert parse_video_info("") is None
    with pytest.raises(ValueError):
        parse_video_info("not-a-rate,12.5,375")


def test_multi_video_prefix_includes_the_source_stem() -> None:
    """Multiple inputs retain distinct prefixes while one input keeps its requested prefix."""

    video = Path("capture-01.mp4")

    assert output_prefix_for_video("frame", video, video_count=1) == "frame"
    assert output_prefix_for_video("frame", video, video_count=2) == "frame_capture-01_"


def test_cli_keeps_processing_contract_in_the_direct_owner() -> None:
    """Prevent the old ffmpeg and ffprobe helpers from returning to the CLI module."""

    module = import_module("splat.scripts.extract_video_frames")

    for name in ("extract_frames_ffmpeg", "get_video_info"):
        assert not hasattr(module, name)


def test_cli_uses_shared_validation_before_inspecting_input_paths() -> None:
    """Conflicting modes retain the prior nonzero CLI result without invoking ffmpeg."""

    module = import_module("splat.scripts.extract_video_frames")

    assert (
        module.run_with_args(
            Namespace(
                input=["missing.mp4"],
                output="frames",
                fps=1.0,
                interval=30,
                quality=95,
                prefix="frame",
            )
        )
        == 1
    )
