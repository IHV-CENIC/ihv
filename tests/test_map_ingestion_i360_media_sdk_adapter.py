"""Tests for the Insta360 MediaSDK command adapter."""

from __future__ import annotations

import json
import subprocess

import pytest

from map.ingestion.i360_media_sdk_adapter import build_mediasdk_command


def test_build_mediasdk_command_maps_stable_flags_to_desktop_sample(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The repo adapter emits the official Desktop MediaSDK sample flags."""

    def fake_check_output(command: list[str], *, text: bool) -> str:
        assert command[:3] == ["ffprobe", "-v", "error"]
        assert text is True
        return json.dumps(
            {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}
        )

    monkeypatch.setattr(subprocess, "check_output", fake_check_output)

    command = build_mediasdk_command(
        inputs=["VID_20260107_120100_00_001.insv", "VID_20260107_120100_10_001.insv"],
        output="segment-001.mp4",
        stitch_type="aiflow",
        enable_flowstate=True,
        encoding="h265",
        output_bitrate="source",
        output_size="auto",
        sdk_binary="ins_mediasdk_stitcher",
        model_root_dir="/opt/insta360/models",
        ai_stitching_model="/opt/insta360/models/aistitch.bin",
        software_encode=True,
        software_decode=True,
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
    """Explicit quality controls pass through without probing source dimensions."""

    command = build_mediasdk_command(
        inputs=["single.insv"],
        output="stitched.mp4",
        stitch_type="optflow",
        enable_flowstate=False,
        encoding="h264",
        output_bitrate="50000000",
        output_size="7680x3840",
        sdk_binary="ins_mediasdk_stitcher",
        model_root_dir=None,
        ai_stitching_model=None,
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


def test_build_mediasdk_command_requires_model_for_ai_stitching(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AI stitching cannot silently run without the SDK model file."""

    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *_args, **_kwargs: json.dumps(
            {"streams": [{"codec_type": "video", "width": 3840, "height": 1920}]}
        ),
    )
    monkeypatch.delenv("I360_MEDIASDK_MODEL_ROOT", raising=False)

    with pytest.raises(ValueError, match="AI stitching requires"):
        build_mediasdk_command(
            inputs=["single.insv"],
            output="stitched.mp4",
            stitch_type="aiflow",
            enable_flowstate=True,
            encoding="h265",
            output_bitrate="source",
            output_size="auto",
            sdk_binary="ins_mediasdk_stitcher",
            model_root_dir=None,
            ai_stitching_model=None,
        )
