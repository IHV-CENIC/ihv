"""Register direct CVAT discovery, invocation, and health route groups."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request

import yolo.cvat_shim_contracts as _contracts
from yolo.cvat_shim_support import cvat_dashboard_versions


def register_cvat_discovery_routes(
    app: FastAPI,
    settings: _contracts.CvatShimAppSettings,
) -> None:
    """Register Nuclio version and function-discovery routes.

    Args:
        app: Model-specific FastAPI application.
        settings: Model-specific dashboard callbacks and function identity.
    """

    @app.get("/api/versions")
    def versions() -> dict[str, Any]:
        """Return the Nuclio dashboard metadata required before discovery."""
        return cvat_dashboard_versions(settings.dashboard_version)

    @app.get("/api/functions")
    def functions() -> dict[str, Any]:
        """Return the one named CVAT function advertised by this model service."""
        document = settings.function_document(None)
        return {document["metadata"]["name"]: document}

    @app.get("/api/functions/{requested_name}")
    def function(requested_name: str) -> dict[str, Any]:
        """Return the function document only for this service's public function."""
        if requested_name != settings.function_name():
            raise HTTPException(status_code=404, detail="function not found")
        return settings.function_document(requested_name)


def register_cvat_invocation_route(
    app: FastAPI,
    settings: _contracts.CvatShimAppSettings,
    backend: _contracts.CvatInvocationBackend,
) -> None:
    """Register the targeted model invocation route and error translation.

    Args:
        app: Model-specific FastAPI application.
        settings: Model function identity and failure-logging configuration.
        backend: Ready model-specific invocation backend.
    """

    logger = logging.getLogger(settings.logger_name)

    @app.post("/api/function_invocations")
    async def invoke(
        request: Request,
        x_nuclio_function_name: str | None = Header(default=None),
    ) -> Any:
        """Invoke the model after validating either CVAT function-target header."""
        requested_name = x_nuclio_function_name or request.headers.get("x-nuclio-target")
        if requested_name != settings.function_name():
            raise HTTPException(status_code=404, detail="function not found")
        try:
            return backend.invoke(await request.json())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("%s invocation failed", settings.failure_label)
            raise HTTPException(status_code=503, detail=str(exc)) from exc


def register_cvat_health_route(app: FastAPI) -> None:
    """Register the reachability endpoint without invoking a model.

    Args:
        app: Model-specific FastAPI application.
    """

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Report that the ASGI shim is reachable without invoking the model."""
        return {"status": "ok"}


__all__ = [
    "register_cvat_discovery_routes",
    "register_cvat_health_route",
    "register_cvat_invocation_route",
]
