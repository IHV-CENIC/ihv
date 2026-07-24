"""FastAPI app that emulates the Nuclio dashboard endpoints CVAT calls."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request

from yolo.sam3_shim.backends import SegmentationBackend, backend_from_env
from yolo.sam3_shim.cvat import dashboard_versions, function_document, function_name


LOGGER = logging.getLogger("sam3_shim")


def create_app(backend: SegmentationBackend | None = None) -> FastAPI:
    """Create the CVAT serverless-compatible SAM3 API."""
    app = FastAPI(title="CVAT SAM3 Nuclio Shim")
    resolved_backend = backend or backend_from_env()

    @app.on_event("startup")
    def maybe_load_model() -> None:
        if os.environ.get("SAM3_LOAD_ON_STARTUP", "0") == "1":
            preload = getattr(resolved_backend, "preload", None)
            if preload is not None:
                preload()

    @app.get("/api/versions")
    def versions() -> dict[str, Any]:
        return dashboard_versions()

    @app.get("/api/functions")
    def functions() -> dict[str, Any]:
        document = function_document()
        return {document["metadata"]["name"]: document}

    @app.get("/api/functions/{requested_name}")
    def function(requested_name: str) -> dict[str, Any]:
        if requested_name != function_name():
            raise HTTPException(status_code=404, detail="function not found")
        return function_document(requested_name)

    @app.post("/api/function_invocations")
    async def invoke(
        request: Request,
        x_nuclio_function_name: str | None = Header(default=None),
    ) -> dict[str, Any]:
        requested_name = x_nuclio_function_name or request.headers.get("x-nuclio-target")
        if requested_name != function_name():
            raise HTTPException(status_code=404, detail="function not found")

        payload = await request.json()
        try:
            return resolved_backend.invoke(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.exception("SAM3 invocation failed")
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
