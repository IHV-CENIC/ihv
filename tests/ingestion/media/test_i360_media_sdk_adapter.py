"""Tests for the Insta360 MediaSDK command adapter."""

from __future__ import annotations

import json
import subprocess

import pytest

from ingestion.media import i360_media_sdk_adapter as adapter


def test_adapter_maps_stable_settings_to_desktop_sample(monkeypatch) -> None:
    """The direct command owner emits the official Desktop MediaSDK sample flags."""

    commands = []
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *args, **kwargs: json.dumps(
            {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}
        ),
    )
    monkeypatch.setattr(subprocess, "run", lambda command, *, check: commands.append(command))
    assert (
        adapter.run_adapter(
            [
                "--input",
                "VID_20260107_120100_00_001.insv",
                "--input",
                "VID_20260107_120100_10_001.insv",
                "--output",
                "segment-001.mp4",
                "--enable-flowstate",
                "--model-root-dir",
                "/opt/insta360/models",
                "--software-encode",
                "--software-decode",
            ]
        )
        == 0
    )
    (command,) = commands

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
        "/opt/insta360/models/",
        "-enable_flowstate",
        "-enable_soft_encode",
        "-enable_soft_decode",
        "-enable_h265_encoder",
    ]


def test_adapter_preserves_explicit_bitrate_and_size(monkeypatch) -> None:
    """Explicit bitrate and size controls require no source-dimension probe."""

    commands = []
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *args, **kwargs: pytest.fail("Explicit dimensions must skip ffprobe"),
    )
    monkeypatch.setattr(subprocess, "run", lambda command, *, check: commands.append(command))
    assert (
        adapter.run_adapter(
            [
                "--input",
                "single.insv",
                "--output",
                "stitched.mp4",
                "--stitch-type",
                "optflow",
                "--encoding",
                "h264",
                "--output-bitrate",
                "50000000",
                "--output-size",
                "7680x3840",
            ]
        )
        == 0
    )
    (command,) = commands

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
        adapter.run_adapter(
            [
                "--input",
                "single.insv",
                "--output",
                "stitched.mp4",
                "--output-size",
                "3840x1920",
            ]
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


@pytest.mark.parametrize(
    "option,value", [("--stitch-type", "unsupported"), ("--encoding", "unsupported")]
)
def test_adapter_rejects_unsupported_vocabulary_before_processes(
    monkeypatch, option, value
) -> None:
    """Keep unsupported stitch and codec values at parser admission."""
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *args, **kwargs: pytest.fail("Invalid vocabulary must skip ffprobe"),
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("Invalid vocabulary must skip SDK execution"),
    )
    with pytest.raises(SystemExit) as error:
        adapter.run_adapter(
            ["--input", "single.insv", "--output", "stitched.mp4", option, value]
        )
    assert error.value.code == 2


def test_adapter_uses_model_parent_without_overriding_explicit_root(monkeypatch) -> None:
    """Use the model file's parent only when no explicit model root was selected."""
    commands = []
    monkeypatch.setattr(subprocess, "run", lambda command, *, check: commands.append(command))
    args = [
        "--input",
        "single.insv",
        "--output",
        "stitched.mp4",
        "--output-size",
        "3840x1920",
        "--ai-stitching-model",
        "/opt/models/aistitch.bin",
    ]
    assert adapter.run_adapter(args) == 0
    assert adapter.run_adapter([*args, "--model-root-dir", "/explicit"]) == 0
    assert [command[command.index("-model_root_dir") + 1] for command in commands] == [
        "/opt/models/",
        "/explicit/",
    ]


def test_adapter_passes_the_model_root_with_one_trailing_separator(monkeypatch) -> None:
    """MediaSDK 3.2 skips model features when the root lacks its trailing separator."""
    commands = []
    monkeypatch.setattr(subprocess, "run", lambda command, *, check: commands.append(command))
    args = ["--input", "single.insv", "--output", "stitched.mp4", "--output-size", "3840x1920"]
    for root in ("/opt/sdk/bin/models", "/opt/sdk/bin/models/"):
        assert adapter.run_adapter([*args, "--model-root-dir", root]) == 0
    assert [command[command.index("-model_root_dir") + 1] for command in commands] == [
        "/opt/sdk/bin/models/",
        "/opt/sdk/bin/models/",
    ]


def test_adapter_exports_selected_stabilized_panorama_frames(monkeypatch, tmp_path):
    """Frame export asks the SDK for the chosen JPEG frames with FlowState and no video."""
    commands = []

    def export(command, *, check):
        commands.append(command)
        for index in (0, 30, 60):
            (tmp_path / "panoramas" / f"{index}.jpg").write_bytes(f"image-{index}".encode())

    monkeypatch.setattr(subprocess, "run", export)
    monkeypatch.setattr(
        subprocess, "check_output", lambda *args, **kwargs: bytes([20, 200] * 256)
    )
    assert (
        adapter.run_adapter(
            [
                "--input",
                "raw.insv",
                "--image-sequence-dir",
                str(tmp_path / "panoramas"),
                "--frame-indices",
                "0,30,60",
                "--output-size",
                "4096x2048",
                "--stitch-type",
                "optflow",
                "--enable-flowstate",
                "--software-decode",
                "--image-processing-accel",
                "cpu",
            ]
        )
        == 0
    )
    command = commands[0]
    assert command[command.index("-image_sequence_dir") + 1] == str(tmp_path / "panoramas")
    assert command[command.index("-export_frame_index") + 1] == "0-30-60"
    assert command[command.index("-image_type") + 1] == "jpg"
    assert "-enable_flowstate" in command
    assert "-output" not in command
    assert "-disable_cuda" in command


@pytest.mark.parametrize("indices", ["", "-1,30", "30,0", "0,0", "zero"])
def test_frame_exports_reject_invalid_selection_before_sdk(monkeypatch, indices):
    """Invalid frame index lists fail at admission, before the SDK runs."""
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("Invalid selection must not run SDK"),
    )
    with pytest.raises(ValueError, match="frame indices"):
        adapter.run_adapter(
            [
                "--input",
                "raw.insv",
                "--image-sequence-dir",
                "panoramas",
                "--frame-indices",
                indices,
                "--output-size",
                "4096x2048",
                "--stitch-type",
                "optflow",
            ]
        )


def test_frame_exports_reject_zero_exit_without_output(monkeypatch, tmp_path):
    """A frame export that exits zero but writes no frames fails."""
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="frame export"):
        adapter.run_adapter(
            [
                "--input",
                "raw.insv",
                "--image-sequence-dir",
                str(tmp_path / "missing"),
                "--frame-indices",
                "0",
                "--output-size",
                "4096x2048",
                "--stitch-type",
                "optflow",
            ]
        )


def test_frame_exports_reject_blank_images_despite_successful_sdk_exit(monkeypatch, tmp_path):
    """A frame export that writes blank images fails even when the SDK exits zero."""
    directory = tmp_path / "blank"

    def export(command, *, check):
        (directory / "0.jpg").write_bytes(b"blank jpeg")

    monkeypatch.setattr(subprocess, "run", export)
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: bytes([16] * 512))
    with pytest.raises(RuntimeError, match="blank"):
        adapter.run_adapter(
            [
                "--input",
                "raw.insv",
                "--image-sequence-dir",
                str(directory),
                "--frame-indices",
                "0",
                "--output-size",
                "4096x2048",
                "--stitch-type",
                "optflow",
            ]
        )


@pytest.mark.parametrize("missing", [60, 30])
def test_only_the_native_terminal_frame_can_be_omitted_when_explicitly_allowed(
    monkeypatch, tmp_path, missing
):
    """With explicit permission, only the last native frame may be missing from the export."""
    directory = tmp_path / "panoramas"

    def export(command, *, check):
        for index in (0, 30, 60):
            if index != missing:
                (directory / f"{index}.jpg").write_bytes(f"image-{index}".encode())

    monkeypatch.setattr(subprocess, "run", export)
    monkeypatch.setattr(
        subprocess, "check_output", lambda *args, **kwargs: bytes([20, 200] * 256)
    )
    args = [
        "--input",
        "raw.insv",
        "--image-sequence-dir",
        str(directory),
        "--frame-indices",
        "0,30,60",
        "--output-size",
        "4096x2048",
        "--stitch-type",
        "optflow",
        "--source-frame-count",
        "61",
        "--allow-terminal-frame-missing",
    ]
    if missing == 60:
        assert adapter.run_adapter(args) == 0
    else:
        with pytest.raises(RuntimeError, match="all requested"):
            adapter.run_adapter(args)
