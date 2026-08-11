"""Tests for the Insta360 MediaSDK command adapter."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from map.ingestion import i360_media_sdk_adapter as adapter
from map.ingestion.i360_media_sdk_command import (
    MediaSdkCommandSettings,
    build_mediasdk_command,
    resolve_model_root,
    resolve_output_size,
)


def test_build_mediasdk_command_maps_stable_settings_to_desktop_sample() -> None:
    """The direct command owner emits the official Desktop MediaSDK sample flags."""

    command = build_mediasdk_command(
        MediaSdkCommandSettings(
            inputs=(
                "VID_20260107_120100_00_001.insv",
                "VID_20260107_120100_10_001.insv",
            ),
            output="segment-001.mp4",
            stitch_type="aiflow",
            enable_flowstate=True,
            encoding="h265",
            output_bitrate="source",
            output_size=resolve_output_size("auto", source_size=(1920, 1080)),
            sdk_binary="ins_mediasdk_stitcher",
            model_root_dir="/opt/insta360/models",
            software_encode=True,
            software_decode=True,
        )
    )

    assert command == [
        "ins_mediasdk_stitcher",
        "-inputs",
        "VID_20260107_120100_00_001.insv",
        "VID_20260107_120100_10_001.insv",
        "-output",
        "segment-001.mp4",
        "-stitch_type",
        "aistitch",
        "-output_size",
        "3840x1920",
        "-model_root_dir",
        "/opt/insta360/models",
        "-enable_flowstate",
        "-enable_soft_encode",
        "-enable_soft_decode",
        "-enable_h265_encoder",
    ]


def test_build_mediasdk_command_preserves_explicit_bitrate_and_size() -> None:
    """Explicit bitrate and size controls require no source-dimension probe."""

    command = build_mediasdk_command(
        MediaSdkCommandSettings(
            inputs=("single.insv",),
            output="stitched.mp4",
            stitch_type="optflow",
            enable_flowstate=False,
            encoding="h264",
            output_bitrate="50000000",
            output_size=resolve_output_size("7680x3840"),
            sdk_binary="ins_mediasdk_stitcher",
            model_root_dir=None,
        )
    )

    assert command == [
        "ins_mediasdk_stitcher",
        "-inputs",
        "single.insv",
        "-output",
        "stitched.mp4",
        "-stitch_type",
        "optflow",
        "-output_size",
        "7680x3840",
        "-bitrate",
        "50000000",
    ]
    assert "-enable_soft_encode" not in command
    assert "-enable_soft_decode" not in command


def test_build_mediasdk_command_requires_model_for_ai_stitching() -> None:
    """AI stitching cannot silently run without the SDK model file."""

    with pytest.raises(ValueError, match="AI stitching requires"):
        build_mediasdk_command(
            MediaSdkCommandSettings(
                inputs=("single.insv",),
                output="stitched.mp4",
                stitch_type="aiflow",
                enable_flowstate=True,
                encoding="h265",
                output_bitrate="source",
                output_size="3840x1920",
                sdk_binary="ins_mediasdk_stitcher",
                model_root_dir=None,
            )
        )


def test_adapter_probes_source_size_and_executes_the_direct_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep ffprobe and subprocess ownership in the runtime adapter."""

    def fake_check_output(command: list[str], *, text: bool) -> str:
        assert command[:3] == ["ffprobe", "-v", "error"]
        assert command[-1] == "single.insv"
        assert text is True
        return json.dumps(
            {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}
        )

    commands: list[list[str]] = []
    monkeypatch.setattr(subprocess, "check_output", fake_check_output)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda command, *, check: commands.append(command) if check else None,
    )

    assert (
        adapter.run_adapter(
            [
                "--input",
                "single.insv",
                "--output",
                "stitched.mp4",
                "--output-size",
                "auto",
                "--model-root-dir",
                "/opt/insta360/models",
            ]
        )
        == 0
    )
    assert commands[0][commands[0].index("-output_size") + 1] == "3840x1920"


@pytest.mark.parametrize(
    "removed_option",
    (
        ("--projection", "equirectangular"),
        ("--preserve-metadata",),
        ("--quality", "mezzanine"),
    ),
)
def test_adapter_rejects_removed_noop_options(removed_option: tuple[str, ...]) -> None:
    """Do not retain ignored compatibility options in the active adapter contract."""

    with pytest.raises(SystemExit) as error:
        adapter.run_adapter(
            [
                "--input",
                "single.insv",
                "--output",
                "stitched.mp4",
                *removed_option,
            ]
        )
    assert error.value.code == 2


def test_mediasdk_command_has_direct_ownership_without_adapter_exports() -> None:
    """Keep moved command and sizing policy out of runtime orchestration."""

    adapter_source = Path(adapter.__file__).read_text(encoding="utf-8")

    assert adapter.__all__ == ["DEFAULT_SDK_BINARY", "main", "run_adapter"]
    assert "def build_mediasdk_command(" not in adapter_source
    assert "def resolve_output_size(" not in adapter_source
    assert "i360_media_sdk_command.build_mediasdk_command(" in adapter_source
    assert resolve_model_root(None, "/opt/insta360/models/aistitch.bin") == (
        "/opt/insta360/models"
    )
