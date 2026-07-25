"""Nuclio-dashboard-compatible CVAT endpoint for one staged YOLO26 detector."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request

from yolo.yolo26_shim.backends import DetectorBackend, backend_from_env
from yolo.yolo26_shim.cvat import dashboard_versions, function_document, function_name


LOGGER = logging.getLogger("yolo26_shim")


def create_app(backend: DetectorBackend | None = None) -> FastAPI:
    """Create the CVAT detector API without loading an unchecked model eagerly."""
    app = FastAPI(title="CVAT YOLO26 Detector Shim")
    resolved_backend = backend or backend_from_env()

    @app.on_event("startup")
    def maybe_load_model() -> None:
        if os.environ.get("YOLO26_LOAD_ON_STARTUP", "0") == "1":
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
    ) -> list[dict[str, Any]]:
        requested_name = x_nuclio_function_name or request.headers.get("x-nuclio-target")
        if requested_name != function_name():
            raise HTTPException(status_code=404, detail="function not found")
        try:
            return resolved_backend.invoke(await request.json())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.exception("YOLO26 invocation failed")
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
