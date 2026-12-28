"""Protect bounded audio preparation and Canary runtime ownership."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from map.field_capture.stt import audio_preparation as audio
from map.field_capture.stt import runtime


def _settings(**overrides: int) -> SimpleNamespace:
    """Return deterministic audio-preparation bounds with selected overrides."""

    values = {
        "max_upload_bytes": 1024,
        "max_duration_seconds": 120,
        "segment_seconds": 35,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_stt_audio_preparation_has_one_direct_owner() -> None:
    """Keep CPU media preparation out of the CUDA model runtime owner."""

    assert audio.__all__ == [
        "SttInputError",
        "prepare_upload_audio",
        "validate_media_content_type",
    ]
    assert runtime.__all__ == [
        "CANARY_QWEN_MODEL",
        "CanarySettings",
        "CanaryTranscriber",
        "SttConfigurationError",
        "SttRuntimeError",
    ]
    for name in (
        "SttInputError",
        "_duration_seconds",
        "_prepare_audio",
        "_run_media_tool",
        "_write_upload",
    ):
        assert not hasattr(runtime, name)

    runtime_source = Path(runtime.__file__).read_text(encoding="utf-8")
    server_source = Path("map/field_capture/stt/server.py").read_text(encoding="utf-8")
    assert "_audio.validate_media_content_type(content_type)" in runtime_source
    assert "_audio.prepare_upload_audio(" in runtime_source
    assert "stt.audio_preparation import SttInputError" in server_source
    assert "stt.runtime import SttInputError" not in server_source


@pytest.mark.parametrize("content_type", [None, "", "text/plain", "application/octet-stream"])
def test_stt_audio_preparation_rejects_non_media_content_types(
    content_type: str | None,
) -> None:
    """Reject uploads that do not declare audio or video media."""

    with pytest.raises(audio.SttInputError, match="audio or video content type"):
        audio.validate_media_content_type(content_type)


def test_canary_transcriber_validates_media_before_model_readiness() -> None:
    """Preserve client input rejection before reporting an unloaded model."""

    transcriber = runtime.CanaryTranscriber(SimpleNamespace())  # type: ignore[arg-type]

    with pytest.raises(audio.SttInputError, match="audio or video content type"):
        transcriber.transcribe_upload(BytesIO(b"text"), "text/plain")


def test_stt_audio_preparation_enforces_nonempty_upload_limit(tmp_path: Path) -> None:
    """Reject empty and oversized streams before running media tools."""

    with pytest.raises(audio.SttInputError, match="must not be empty"):
        audio.prepare_upload_audio(BytesIO(), tmp_path, _settings())

    with pytest.raises(audio.SttInputError, match="MAX_UPLOAD_BYTES"):
        audio.prepare_upload_audio(
            BytesIO(b"oversized"),
            tmp_path,
            _settings(max_upload_bytes=4),
        )


def test_stt_audio_preparation_runs_bounded_probe_and_segment_commands(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Normalize valid media to ordered mono 16 kHz WAV segments."""

    commands: list[list[str]] = []

    def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
        """Return a duration and materialize deterministic ffmpeg outputs."""

        commands.append(command)
        if command[0] == "ffprobe":
            return subprocess.CompletedProcess(command, 0, stdout="65.25\n", stderr="")
        (tmp_path / "segment-0001.wav").write_bytes(b"second")
        (tmp_path / "segment-0000.wav").write_bytes(b"first")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(audio, "_run_media_tool", _run)

    segments = audio.prepare_upload_audio(
        BytesIO(b"source-media"),
        tmp_path,
        _settings(max_duration_seconds=70, segment_seconds=35),
    )

    source_path = tmp_path / "upload"
    assert source_path.read_bytes() == b"source-media"
    assert segments == [tmp_path / "segment-0000.wav", tmp_path / "segment-0001.wav"]
    assert commands == [
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(source_path),
        ],
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "segment",
            "-segment_time",
            "35",
            "-reset_timestamps",
            "1",
            str(tmp_path / "segment-%04d.wav"),
        ],
    ]


def test_stt_audio_preparation_rejects_excess_duration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Stop before ffmpeg when ffprobe reports media beyond the duration bound."""

    monkeypatch.setattr(audio, "_duration_seconds", lambda _source: 41.0)

    with pytest.raises(audio.SttInputError, match="MAX_DURATION_SECONDS"):
        audio.prepare_upload_audio(
            BytesIO(b"source-media"),
            tmp_path,
            _settings(max_duration_seconds=40),
        )


def test_stt_audio_preparation_normalizes_missing_media_tools(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Translate missing ffprobe into the stable client-safe input failure."""

    def _missing_tool(*_args: object, **_kwargs: object) -> object:
        """Simulate an image that lacks the required media binary."""

        raise FileNotFoundError("ffprobe")

    monkeypatch.setattr(audio.subprocess, "run", _missing_tool)

    with pytest.raises(audio.SttInputError, match="could not be prepared"):
        audio.prepare_upload_audio(BytesIO(b"source-media"), tmp_path, _settings())


def test_canary_load_keeps_the_encoder_off_triton(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep NeMo's PyTorch subsampling: the image has no C compiler for Triton's helper."""

    fused = SimpleNamespace(fuse_triton=True)
    plain = SimpleNamespace()

    class FakeModel:
        def cuda(self) -> None:
            pass

        def eval(self) -> None:
            pass

        def modules(self) -> list[object]:
            return [self, fused, plain]

    loaded = FakeModel()
    fake_salm = SimpleNamespace(from_pretrained=lambda name: loaded)
    fake_torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: True))
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(
        sys.modules, "nemo.collections.speechlm2.models", SimpleNamespace(SALM=fake_salm)
    )

    runtime.CanaryTranscriber(SimpleNamespace(model=runtime.CANARY_QWEN_MODEL)).load()  # type: ignore[arg-type]

    assert fused.fuse_triton is False
    assert not hasattr(plain, "fuse_triton")
