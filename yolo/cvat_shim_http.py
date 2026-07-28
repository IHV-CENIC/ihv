"""Own CVAT/Nuclio HTTP routes shared by direct model-service shims.

Model-specific packages provide their dashboard metadata, inference backend, and opt-in preload
policy. This module registers the invariant CVAT discovery, invocation, and health endpoints so
SAM3 and YOLO26 cannot drift from the public protocol while retaining independent entrypoints.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import FastAPI, Header, HTTPException, Request


class CvatInvocationBackend(Protocol):
    """Describe the model-specific operation required by the shared HTTP routes."""

    def invoke(self, payload: Mapping[str, Any]) -> Any:
        """Return a JSON-serializable CVAT response for one invocation payload."""


@dataclass(frozen=True)
class CvatShimAppSettings:
    """Supply model-specific values to the invariant CVAT HTTP application.

    Attributes:
        title: OpenAPI title for the model-specific service.
        preload_environment: Environment variable that explicitly enables startup model
            loading.
        logger_name: Logger used when an unexpected model invocation fails.
        failure_label: Model name included in the operator-facing failure log.
        function_name: Resolve the only dashboard function this service exposes.
        function_document: Build the dashboard document for discovery or a targeted lookup.
        dashboard_versions: Build the Nuclio dashboard-version response.
    """

    title: str
    preload_environment: str
    logger_name: str
    failure_label: str
    function_name: Callable[[], str]
    function_document: Callable[[str | None], dict[str, Any]]
    dashboard_versions: Callable[[], dict[str, Any]]


def create_cvat_shim_app(
    settings: CvatShimAppSettings,
    *,
    backend_factory: Callable[[], CvatInvocationBackend],
    backend: CvatInvocationBackend | None = None,
) -> FastAPI:
    """Create one CVAT-compatible model shim without merging model ownership.

    Args:
        settings: Model-specific dashboard, preload, and logging configuration.
        backend_factory: Construct the model backend when callers do not inject one.
        backend: Optional ready backend for unit tests or an explicitly composed service.

    Returns:
        An ASGI application exposing Nuclio versions, function discovery, invocation, and
        health endpoints.
    """

    resolved_backend = backend or backend_factory()
    logger = logging.getLogger(settings.logger_name)

    @asynccontextmanager
    async def model_lifecycle(_: FastAPI) -> AsyncIterator[None]:
        """Preload only when the model-specific opt-in environment variable requests it."""
        if os.environ.get(settings.preload_environment, "0") == "1":
            preload = getattr(resolved_backend, "preload", None)
            if preload is not None:
                preload()
        yield

    app = FastAPI(title=settings.title, lifespan=model_lifecycle)

    @app.get("/api/versions")
    def versions() -> dict[str, Any]:
        """Return the Nuclio dashboard metadata required before discovery."""
        return settings.dashboard_versions()

    @app.get("/api/functions")
    def functions() -> dict[str, Any]:
        """Return the one named CVAT function advertised by this model service."""
        document = settings.function_document(None)
        return {document["metadata"]["name"]: document}

    @app.get("/api/functions/{requested_name}")
    def function(requested_name: str) -> dict[str, Any]:
        """Return one function document only when CVAT requests this service's function."""
        if requested_name != settings.function_name():
            raise HTTPException(status_code=404, detail="function not found")
        return settings.function_document(requested_name)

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
            return resolved_backend.invoke(await request.json())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("%s invocation failed", settings.failure_label)
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Report that the ASGI shim is reachable without invoking the model."""
        return {"status": "ok"}

    return app


__all__ = ["CvatInvocationBackend", "CvatShimAppSettings", "create_cvat_shim_app"]
