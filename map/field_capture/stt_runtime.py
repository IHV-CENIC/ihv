"""NVIDIA NeMo Canary-Qwen transcription runtime kept behind the internal STT Service."""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Mapping


CANARY_QWEN_MODEL = "nvidia/canary-qwen-2.5b"


class SttConfigurationError(ValueError):
    """Raised when the internal Canary server is configured unsafely."""


class SttInputError(ValueError):
    """Raised when an uploaded media file cannot be prepared for transcription."""


class SttRuntimeError(RuntimeError):
    """Raised when the GPU model cannot be loaded or invoked."""


@dataclass(frozen=True)
class CanarySettings:
    """Bounded runtime configuration for the single supported internal ASR model."""

    model: str
    max_upload_bytes: int
    max_duration_seconds: int
    segment_seconds: int
    max_new_tokens: int
    work_dir: Path

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "CanarySettings":
        """Load the internal-service contract without accepting arbitrary model IDs."""

        values = os.environ if environ is None else environ
        model = values.get("FIELD_CAPTURE_STT_MODEL", CANARY_QWEN_MODEL).strip()
        if model != CANARY_QWEN_MODEL:
            raise SttConfigurationError(f"FIELD_CAPTURE_STT_MODEL must be {CANARY_QWEN_MODEL}")
        work_dir = Path(values.get("FIELD_CAPTURE_STT_WORK_DIR", "/tmp")).resolve()
        if not work_dir.is_dir():
            raise SttConfigurationError(
                "FIELD_CAPTURE_STT_WORK_DIR must be an existing directory"
            )
        return cls(
            model=model,
            max_upload_bytes=_bounded_int(
                values,
                "FIELD_CAPTURE_STT_MAX_UPLOAD_BYTES",
                default=512 * 1024 * 1024,
                minimum=1,
                maximum=2 * 1024 * 1024 * 1024,
            ),
            max_duration_seconds=_bounded_int(
                values,
                "FIELD_CAPTURE_STT_MAX_DURATION_SECONDS",
                default=3600,
                minimum=1,
                maximum=4 * 3600,
            ),
            segment_seconds=_bounded_int(
                values,
                "FIELD_CAPTURE_STT_SEGMENT_SECONDS",
                default=35,
                minimum=1,
                maximum=40,
            ),
            max_new_tokens=_bounded_int(
                values,
                "FIELD_CAPTURE_STT_MAX_NEW_TOKENS",
                default=256,
                minimum=1,
                maximum=1024,
            ),
            work_dir=work_dir,
        )


class CanaryTranscriber:
    """Load NeMo once, then transcribe bounded 16 kHz mono audio segments on the GPU."""

    def __init__(self, settings: CanarySettings) -> None:
        self._settings = settings
        self._model: Any | None = None
        self._torch: Any | None = None

    def load(self) -> None:
        """Load the exact configured model and require a CUDA device."""

        try:
            import torch
            from nemo.collections.speechlm2.models import SALM
        except ImportError as exc:
            raise SttRuntimeError(
                "NeMo and CUDA PyTorch must be installed in the STT image"
            ) from exc
        if not torch.cuda.is_available():
            raise SttRuntimeError(
                "NVIDIA CUDA is required for the Canary transcription service"
            )
        model = SALM.from_pretrained(self._settings.model)
        model.cuda()
        model.eval()
        self._model = model
        self._torch = torch

    def transcribe_upload(self, source: BinaryIO, content_type: str | None) -> str:
        """Copy, normalize, bound, and transcribe one audio or video upload."""

        if not content_type or not content_type.startswith(("audio/", "video/")):
            raise SttInputError("file must have an audio or video content type")
        model, torch = self._require_loaded()
        with tempfile.TemporaryDirectory(dir=self._settings.work_dir) as temporary_dir:
            work_dir = Path(temporary_dir)
            source_path = work_dir / "upload"
            _write_upload(source, source_path, self._settings.max_upload_bytes)
            segments = _prepare_audio(source_path, work_dir, self._settings)
            transcripts = [
                self._transcribe_segment(model, torch, segment) for segment in segments
            ]
        return " ".join(text for text in transcripts if text).strip()

    def _require_loaded(self) -> tuple[Any, Any]:
        if self._model is None or self._torch is None:
            raise SttRuntimeError("Canary transcription model is not ready")
        return self._model, self._torch

    def _transcribe_segment(self, model: Any, torch: Any, audio_path: Path) -> str:
        prompt = f"Transcribe the following: {model.audio_locator_tag}"
        with torch.inference_mode():
            answer_ids = model.generate(
                prompts=[
                    [
                        {
                            "role": "user",
                            "content": prompt,
                            "audio": [str(audio_path)],
                        }
                    ]
                ],
                max_new_tokens=self._settings.max_new_tokens,
            )
        return str(model.tokenizer.ids_to_text(answer_ids[0].cpu())).strip()


def _write_upload(source: BinaryIO, target: Path, maximum_bytes: int) -> None:
    written = 0
    with target.open("wb") as destination:
        while chunk := source.read(1024 * 1024):
            written += len(chunk)
            if written > maximum_bytes:
                raise SttInputError("file exceeds FIELD_CAPTURE_STT_MAX_UPLOAD_BYTES")
            destination.write(chunk)
    if written == 0:
        raise SttInputError("file must not be empty")


def _prepare_audio(source: Path, work_dir: Path, settings: CanarySettings) -> list[Path]:
    duration_seconds = _duration_seconds(source)
    if duration_seconds > settings.max_duration_seconds:
        raise SttInputError("audio exceeds FIELD_CAPTURE_STT_MAX_DURATION_SECONDS")
    segment_pattern = work_dir / "segment-%04d.wav"
    _run_media_tool(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "segment",
            "-segment_time",
            str(settings.segment_seconds),
            "-reset_timestamps",
            "1",
            str(segment_pattern),
        ]
    )
    segments = sorted(work_dir.glob("segment-*.wav"))
    if not segments:
        raise SttInputError("file did not contain decodable audio")
    return segments


def _duration_seconds(source: Path) -> float:
    completed = _run_media_tool(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(source),
        ]
    )
    try:
        duration = float(completed.stdout.strip())
    except ValueError as exc:
        raise SttInputError("could not determine audio duration") from exc
    if duration <= 0:
        raise SttInputError("audio duration must be positive")
    return duration


def _run_media_tool(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SttInputError("file could not be prepared for transcription") from exc


def _bounded_int(
    values: Mapping[str, str], name: str, *, default: int, minimum: int, maximum: int
) -> int:
    raw = values.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise SttConfigurationError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise SttConfigurationError(f"{name} must be between {minimum} and {maximum}")
    return value
