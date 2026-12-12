"""Exercise frame selection and probe policy through the complete extraction command."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from splat.scripts import extract_video_frames as command


@pytest.fixture
def extraction(tmp_path, monkeypatch):
    """Capture command vectors and progress without launching media processes."""
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "frames"
    calls = []
    progress = []

    def run(argv, *, check):
        """Return representative ffprobe metadata and record every checked invocation."""
        assert check is True
        calls.append(argv)
        return SimpleNamespace(stdout="30000/1001,12.5,375\n")

    monkeypatch.setattr(command, "run_text_command", run)
    monkeypatch.setattr(command, "log", progress.append)
    return source, output, calls, progress


def test_frame_extraction_command_uses_fps_and_jpeg_quality(extraction) -> None:
    """Select fps and JPEG quality through the complete source extraction operation."""
    source, output, calls, _ = extraction
    assert (
        command.main(
            [
                "--input",
                str(source),
                "--output",
                str(output),
                "--fps",
                "2.5",
                "--quality",
                "95",
                "--prefix",
                "capture",
            ]
        )
        == 0
    )
    assert calls[0] == [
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
        str(source),
    ]
    assert calls[1] == [
        "ffmpeg",
        "-i",
        str(source),
        "-vf",
        "fps=2.5",
        "-q:v",
        "6",
        str(output / "capture_%06d.jpg"),
    ]


def test_frame_extraction_command_uses_interval_selection(extraction) -> None:
    """Retain the select filter and variable-frame-rate mode through complete extraction."""
    source, output, calls, _ = extraction
    assert (
        command.main(["--input", str(source), "--output", str(output), "--interval", "30"])
        == 0
    )
    assert calls[1][3:7] == ["-vf", "select='not(mod(n\\,30))'", "-vsync", "vfr"]


@pytest.mark.parametrize(
    "options, message",
    [
        (["--fps", "1", "--interval", "30"], "--fps and --interval are mutually exclusive"),
        (["--quality", "101"], "--quality must be between 1 and 100"),
    ],
)
def test_frame_extraction_rejects_invalid_values_before_source_admission(
    extraction, options, message
) -> None:
    """Validate modes and quality before checking source paths or starting processes."""
    source, output, calls, progress = extraction
    source.unlink()
    assert command.main(["--input", str(source), "--output", str(output), *options]) == 1
    assert calls == []
    assert progress == [f"ERROR: {message}"]
    assert not output.exists()


@pytest.mark.parametrize(
    "payload, expected",
    [
        ("30000/1001,12.5,375\n", "  Native FPS: 29.97"),
        ("", None),
        ("not-a-rate,12.5,375", "WARNING: Could not parse video info"),
    ],
)
def test_video_info_preserves_fractional_rates_and_nonfatal_errors(
    extraction, monkeypatch, payload, expected
) -> None:
    """Keep source metadata advisory when ffprobe omits or malforms numeric fields."""
    source, output, calls, progress = extraction
    original = command.run_text_command

    def run(argv, *, check):
        result = original(argv, check=check)
        return SimpleNamespace(stdout=payload) if argv[0] == "ffprobe" else result

    monkeypatch.setattr(command, "run_text_command", run)
    assert command.main(["--input", str(source), "--output", str(output)]) == 0
    assert [argv[0] for argv in calls] == ["ffprobe", "ffmpeg"]
    if expected is not None:
        assert any(expected in line for line in progress)
    else:
        assert not any("Native FPS:" in line for line in progress)


def test_multiple_video_prefixes_reuse_selection_settings(extraction) -> None:
    """Keep every selection setting while adding each source stem to the prefix."""
    source, output, calls, _ = extraction
    second = source.with_name("capture-02.mp4")
    second.write_bytes(b"second")
    assert (
        command.main(
            [
                "--input",
                str(source),
                str(second),
                "--output",
                str(output),
                "--fps",
                "2.5",
                "--quality",
                "80",
                "--prefix",
                "shot",
            ]
        )
        == 0
    )
    ffmpeg = [argv for argv in calls if argv[0] == "ffmpeg"]
    assert [argv[-1] for argv in ffmpeg] == [
        str(output / "shot_source__%06d.jpg"),
        str(output / "shot_capture-02__%06d.jpg"),
    ]
    assert all(argv[3:7] == ["-vf", "fps=2.5", "-q:v", "21"] for argv in ffmpeg)


def test_failed_extraction_continues_later_sources_and_reports_partial_success(
    extraction, monkeypatch
) -> None:
    """Continue the batch after ffmpeg failure while retaining the failed exit status."""
    source, output, calls, progress = extraction
    second = source.with_name("second.mp4")
    second.write_bytes(b"second")
    original = command.run_text_command

    def run(argv, *, check):
        result = original(argv, check=check)
        if argv[0] == "ffmpeg" and argv[2] == str(source):
            raise subprocess.CalledProcessError(2, argv, stderr="fixture failure")
        return result

    monkeypatch.setattr(command, "run_text_command", run)
    assert command.main(["--input", str(source), str(second), "--output", str(output)]) == 1
    assert len(calls) == 4
    assert "stderr: fixture failure" in progress
    assert "  Videos processed: 1/2" in progress


def test_explicit_frame_selection_can_isolate_a_variant_without_reprobing(extraction):
    """Extract exactly the listed frame indices at the size cap without running ffprobe."""
    source, output, calls, _ = extraction
    assert (
        command.main(
            [
                "--input",
                str(source),
                "--output",
                str(output),
                "--frame-indices",
                "0,30,60",
                "--max-dimension",
                "1920",
                "--skip-probe",
            ]
        )
        == 0
    )
    assert len(calls) == 1
    ffmpeg = calls[0]
    filters = ffmpeg[ffmpeg.index("-vf") + 1]
    assert "eq(n\\,0)+eq(n\\,30)+eq(n\\,60)" in filters
    assert "1920" in filters and "force_original_aspect_ratio=decrease" in filters
    assert ffmpeg[ffmpeg.index("-vsync") + 1] == "vfr"


@pytest.mark.parametrize("indices", ["", "-1,1", "1,0", "0,0", "missing"])
def test_invalid_explicit_frame_selection_does_not_run_media(extraction, indices):
    """Reject empty, negative, unsorted, repeated, or non-numeric indices before media runs."""
    source, output, calls, _ = extraction
    assert (
        command.main(
            [
                "--input",
                str(source),
                "--output",
                str(output),
                "--frame-indices",
                indices,
            ]
        )
        == 1
    )
    assert calls == []
