"""Register the canonical CVAT discovery, invocation, and health API routes.

Direct model services and the aggregate serverless gateway supply provider-specific version,
function, invocation, and error policy. This module owns the invariant FastAPI paths, target
header precedence, targeted function lookup, and health response shared by both deployments.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from fastapi import FastAPI, Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool


class CvatRouteProvider(Protocol):
    """Supply deployment-specific values to the canonical CVAT API routes."""

    def versions(self) -> Mapping[str, Any]:
        """Return the Nuclio dashboard-version payload."""

    def functions(self) -> Mapping[str, dict[str, Any]]:
        """Return currently discoverable functions indexed by public name."""

    def invoke(self, requested_name: str | None, payload: Any) -> Any:
        """Invoke one requested function or raise its deployment-specific HTTP error."""


def register_cvat_api_routes(app: FastAPI, provider: CvatRouteProvider) -> None:
    """Register one complete CVAT-compatible API over a deployment-specific provider.

    Args:
        app: Direct model or aggregate gateway FastAPI application.
        provider: Deployment-specific versions, discovery, and invocation owner.
    """

    @app.get("/api/versions")
    def versions() -> Mapping[str, Any]:
        """Return the provider's Nuclio dashboard metadata."""

        return provider.versions()

    @app.get("/api/functions")
    def functions() -> Mapping[str, dict[str, Any]]:
        """Return the provider's currently discoverable function documents."""

        return provider.functions()

    @app.get("/api/functions/{requested_name}")
    def function(requested_name: str) -> dict[str, Any]:
        """Return one currently discoverable function document.

        Args:
            requested_name: Public CVAT function identity from the request path.

        Returns:
            Matching Nuclio-shaped function document.

        Raises:
            HTTPException: With status 404 when the current provider does not expose the name.
        """

        try:
            return provider.functions()[requested_name]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="function not found") from exc

    @app.post("/api/function_invocations")
    async def invoke(
        request: Request,
        x_nuclio_function_name: str | None = Header(default=None),
    ) -> Any:
        """Invoke the target selected by CVAT's preferred or alternate header.

        Args:
            request: Incoming JSON invocation request.
            x_nuclio_function_name: Preferred CVAT function target header, when present.

        Returns:
            Provider-specific JSON-compatible invocation response.
        """

        requested_name = x_nuclio_function_name or request.headers.get("x-nuclio-target")
        # Model inference and gateway forwarding use synchronous clients. Keep the
        # ASGI event loop free to answer health checks during long invocations.
        return await run_in_threadpool(provider.invoke, requested_name, await request.json())

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Report that the CVAT API process is reachable without invoking a model."""

        return {"status": "ok"}


__all__ = ["CvatRouteProvider", "register_cvat_api_routes"]
