"""NVIDIA NeMo Canary-Qwen transcription runtime kept behind the internal STT Service."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Mapping

from map.field_capture.stt import audio_preparation as _audio
from common.config.environment import bounded_int_env


CANARY_QWEN_MODEL = "nvidia/canary-qwen-2.5b"


class SttConfigurationError(ValueError):
    """Raised when the internal Canary server is configured unsafely."""


class SttRuntimeError(RuntimeError):
    """Raised when the GPU model cannot be loaded or invoked."""


@dataclass(frozen=True)
class CanarySettings:
    """Bounded runtime configuration for the single supported internal ASR model.

    Attributes:
        model: Exact supported Hugging Face model identifier.
        max_upload_bytes: Maximum accepted media upload size.
        max_duration_seconds: Maximum accepted media duration.
        segment_seconds: Target normalized WAV segment duration.
        max_new_tokens: Maximum generated token count per segment.
        work_dir: Existing parent directory for request-local temporary files.
    """

    model: str
    max_upload_bytes: int
    max_duration_seconds: int
    segment_seconds: int
    max_new_tokens: int
    work_dir: Path

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "CanarySettings":
        """Load the internal-service contract without accepting arbitrary model IDs.

        Args:
            environ: Optional environment mapping; process values are used when omitted.

        Returns:
            Validated bounded Canary settings.

        Raises:
            SttConfigurationError: If the model, work directory, or numeric bounds are unsafe.
        """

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
            max_upload_bytes=bounded_int_env(
                "FIELD_CAPTURE_STT_MAX_UPLOAD_BYTES",
                default=512 * 1024 * 1024,
                minimum=1,
                maximum=2 * 1024 * 1024 * 1024,
                environ=values,
                error_type=SttConfigurationError,
            ),
            max_duration_seconds=bounded_int_env(
                "FIELD_CAPTURE_STT_MAX_DURATION_SECONDS",
                default=3600,
                minimum=1,
                maximum=4 * 3600,
                environ=values,
                error_type=SttConfigurationError,
            ),
            segment_seconds=bounded_int_env(
                "FIELD_CAPTURE_STT_SEGMENT_SECONDS",
                default=35,
                minimum=1,
                maximum=40,
                environ=values,
                error_type=SttConfigurationError,
            ),
            max_new_tokens=bounded_int_env(
                "FIELD_CAPTURE_STT_MAX_NEW_TOKENS",
                default=256,
                minimum=1,
                maximum=1024,
                environ=values,
                error_type=SttConfigurationError,
            ),
            work_dir=work_dir,
        )


class CanaryTranscriber:
    """Load NeMo once, then transcribe bounded 16 kHz mono audio segments on the GPU."""

    def __init__(self, settings: CanarySettings) -> None:
        """Initialize an unloaded transcriber with validated settings.

        Args:
            settings: Bounded model and media-processing settings.
        """

        self._settings = settings
        self._model: Any | None = None
        self._torch: Any | None = None

    def load(self) -> None:
        """Load the exact configured model and require a CUDA device.

        Raises:
            SttRuntimeError: If NeMo/PyTorch is unavailable or CUDA is not ready.
        """

        try:
            import torch  # type: ignore[import-not-found]
            from nemo.collections.speechlm2.models import SALM  # type: ignore[import-not-found]
        except ImportError as exc:
            raise SttRuntimeError(
                "NeMo and CUDA PyTorch must be installed in the STT image"
            ) from exc
        if not torch.cuda.is_available():
            raise SttRuntimeError(
                "NVIDIA CUDA is required for the Canary transcription service"
            )
        model = SALM.from_pretrained(self._settings.model)
        # NeMo 3.1 runs the Conformer subsampling through a fused Triton kernel whenever Triton
        # is installed. Triton then builds a C helper at the first request, and this image has
        # no C compiler and a read-only home, so the encoder keeps NeMo's PyTorch path.
        for module in model.modules():
            if getattr(module, "fuse_triton", False):
                module.fuse_triton = False
        model.cuda()
        model.eval()
        self._model = model
        self._torch = torch

    def transcribe_upload(self, source: BinaryIO, content_type: str | None) -> str:
        """Prepare and transcribe one bounded audio or video upload.

        Args:
            source: Binary upload stream positioned at its first byte.
            content_type: Declared upload MIME type.

        Returns:
            Whitespace-normalized transcript assembled in segment order.

        Raises:
            map.field_capture.stt.audio_preparation.SttInputError: If preparation fails.
            SttRuntimeError: If the Canary model has not loaded.
        """

        _audio.validate_media_content_type(content_type)
        model, torch = self._require_loaded()
        with tempfile.TemporaryDirectory(dir=self._settings.work_dir) as temporary_dir:
            work_dir = Path(temporary_dir)
            segments = _audio.prepare_upload_audio(
                source,
                work_dir,
                self._settings,
            )
            transcripts = [
                self._transcribe_segment(model, torch, segment) for segment in segments
            ]
        return " ".join(text for text in transcripts if text).strip()

    def _require_loaded(self) -> tuple[Any, Any]:
        """Return the loaded model and torch module or fail readiness closed.

        Returns:
            Loaded Canary model and imported torch module.

        Raises:
            SttRuntimeError: If model loading has not completed.
        """

        if self._model is None or self._torch is None:
            raise SttRuntimeError("Canary transcription model is not ready")
        return self._model, self._torch

    def _transcribe_segment(self, model: Any, torch: Any, audio_path: Path) -> str:
        """Generate and decode one normalized audio segment transcript.

        Args:
            model: Loaded Canary model.
            torch: Imported PyTorch module used for inference mode.
            audio_path: Request-local normalized WAV segment.

        Returns:
            Decoded transcript with surrounding whitespace removed.
        """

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


__all__ = [
    "CANARY_QWEN_MODEL",
    "CanarySettings",
    "CanaryTranscriber",
    "SttConfigurationError",
    "SttRuntimeError",
]
