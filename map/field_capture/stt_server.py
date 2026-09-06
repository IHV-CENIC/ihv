"""OpenAI-compatible, ClusterIP-only HTTP adapter for Canary-Qwen transcription."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from map.field_capture.stt_audio_preparation import SttInputError
from map.field_capture.stt_runtime import (
    CanarySettings,
    CanaryTranscriber,
    SttRuntimeError,
)


def create_app() -> FastAPI:
    """Create the internal-only transcription adapter after loading its GPU model."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Load the transcription model once, before the service reports ready.

        The load runs in a thread so it does not block the event loop, and it finishes
        before the first request, which keeps a cold start out of request latency.
        """

        settings = CanarySettings.from_env()
        transcriber = CanaryTranscriber(settings)
        await run_in_threadpool(transcriber.load)
        app.state.settings = settings
        app.state.transcriber = transcriber
        yield

    app = FastAPI(
        title="IHV internal Canary transcription service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    @app.get("/healthz", include_in_schema=False)
    def healthz(request: Request) -> dict[str, str]:
        """Report ready only after the configured model has loaded on CUDA."""

        return {"status": "ok", "model": request.app.state.settings.model}

    @app.post(
        "/v1/audio/transcriptions",
        include_in_schema=False,
        response_model=None,
    )
    async def transcribe(
        request: Request,
        file: Annotated[UploadFile, File()],
        model: Annotated[str | None, Form()] = None,
        response_format: Annotated[Literal["json", "verbose_json", "text"], Form()] = "json",
    ) -> dict[str, str] | PlainTextResponse:
        """Transcribe media with the fixed deployment model, never a caller-selected one."""

        settings: CanarySettings = request.app.state.settings
        if model and model != settings.model:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="model must match the configured internal STT model",
            )
        try:
            text = await run_in_threadpool(
                request.app.state.transcriber.transcribe_upload,
                file.file,
                file.content_type,
            )
        except SttInputError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        except SttRuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="transcription service is unavailable",
            ) from exc
        finally:
            await file.close()
        if response_format == "text":
            return PlainTextResponse(text)
        return {"text": text}

    return app


app = create_app()
