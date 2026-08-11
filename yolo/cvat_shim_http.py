"""Compose lifecycle and backend state into the shared CVAT shim routes.

Model-specific packages provide their dashboard metadata, inference backend, and opt-in preload
policy. Direct route registrars own the invariant discovery, invocation, and health endpoints
so SAM3 and YOLO26 cannot drift while retaining independent entrypoints.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

import yolo.cvat_shim_contracts as _contracts
import yolo.cvat_shim_routes as _routes


def create_cvat_shim_app(
    settings: _contracts.CvatShimAppSettings,
    *,
    backend_factory: Callable[[], _contracts.CvatInvocationBackend],
    backend: _contracts.CvatInvocationBackend | None = None,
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

    @asynccontextmanager
    async def model_lifecycle(_: FastAPI) -> AsyncIterator[None]:
        """Preload only when the model-specific opt-in environment variable requests it."""
        if os.environ.get(settings.preload_environment, "0") == "1":
            preload = getattr(resolved_backend, "preload", None)
            if preload is not None:
                preload()
        yield

    app = FastAPI(title=settings.title, lifespan=model_lifecycle)
    _routes.register_cvat_discovery_routes(app, settings)
    _routes.register_cvat_invocation_route(app, settings, resolved_backend)
    _routes.register_cvat_health_route(app)
    return app


__all__ = ["create_cvat_shim_app"]
