"""Compose lifecycle and backend state into the shared CVAT shim routes.

Model-specific packages provide their dashboard metadata, inference backend, and opt-in preload
policy. The canonical route registrar owns the invariant public CVAT API so direct models and
the aggregate gateway cannot drift while retaining independent providers and entrypoints.
"""

from __future__ import annotations

import os
import logging
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException

import vision.cvat.cvat_shim_contracts as _contracts
import vision.cvat.cvat_shim_routes as _routes
from vision.cvat.cvat_shim_support import cvat_dashboard_versions


class _DirectCvatRouteProvider:
    """Adapt one direct model shim to the canonical CVAT route contract."""

    def __init__(
        self,
        settings: _contracts.CvatShimAppSettings,
        backend: _contracts.CvatInvocationBackend,
    ) -> None:
        """Bind one model's settings, backend, and logger.

        Args:
            settings: Model-specific dashboard identity and failure policy.
            backend: Ready model-specific invocation backend.
        """

        self._settings = settings
        self._backend = backend
        self._logger = logging.getLogger(settings.logger_name)

    def versions(self) -> Mapping[str, Any]:
        """Return the direct model's environment-derived dashboard version."""

        return cvat_dashboard_versions(self._settings.dashboard_version)

    def functions(self) -> Mapping[str, dict[str, Any]]:
        """Return the direct service's single current function document."""

        document = self._settings.function_document(None)
        return {document["metadata"]["name"]: document}

    def invoke(self, requested_name: str | None, payload: Any) -> Any:
        """Invoke this model after validating its public function identity.

        Args:
            requested_name: Function selected by the canonical target-header policy.
            payload: Parsed JSON request passed unchanged to the model backend.

        Returns:
            Model-specific JSON-compatible inference response.

        Raises:
            HTTPException: With status 404 for another function, 400 for invalid model input,
                or 503 for an unexpected model failure.
        """

        if requested_name != self._settings.function_name():
            raise HTTPException(status_code=404, detail="function not found")
        try:
            return self._backend.invoke(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            self._logger.exception("%s invocation failed", self._settings.failure_label)
            raise HTTPException(status_code=503, detail=str(exc)) from exc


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
    _routes.register_cvat_api_routes(
        app,
        _DirectCvatRouteProvider(settings, resolved_backend),
    )
    return app


__all__ = ["create_cvat_shim_app"]
