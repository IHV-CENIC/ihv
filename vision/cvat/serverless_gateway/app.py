"""Adapt independently scaled CVAT shims to the canonical dashboard API routes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, HTTPException
from vision.cvat.serverless_gateway.registry import Upstream, discover, upstreams_from_env

from vision.cvat import cvat_shim_routes


class GatewayCvatRouteProvider:
    """Discover and invoke independently deployed functions for the shared CVAT routes."""

    def __init__(self, upstreams: Sequence[Upstream]) -> None:
        """Retain upstreams in their configured discovery order.

        Args:
            upstreams: Direct model services exposed through the aggregate endpoint.
        """

        self._upstreams = tuple(upstreams)

    def versions(self) -> Mapping[str, Any]:
        """Return the aggregate gateway's stable Nuclio dashboard identity."""

        return {
            "dashboard": {
                "arch": "amd64",
                "label": "cvat-serverless-gateway",
                "os": "linux",
            }
        }

    def functions(self) -> Mapping[str, dict[str, Any]]:
        """Discover ready upstream functions for the current request."""

        return {name: document for name, (_, document) in discover(self._upstreams).items()}

    def invoke(self, requested_name: str | None, payload: Any) -> Any:
        """Route one invocation through the currently discovered upstream owner.

        Args:
            requested_name: Function selected by the canonical target-header policy.
            payload: Parsed JSON request passed unchanged to the selected upstream.

        Returns:
            Upstream model's JSON-compatible response.

        Raises:
            HTTPException: With status 404 when the function is unavailable or 503 when the
                selected upstream rejects the invocation as unavailable.
        """

        function_name = str(requested_name)
        try:
            upstream, _ = discover(self._upstreams)[function_name]
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="function not found") from exc
        try:
            return upstream.invoke(function_name, payload)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc


def create_app(upstreams: Sequence[Upstream] | None = None) -> FastAPI:
    """Create the single CVAT endpoint that fans out to independent model services.

    Args:
        upstreams: Optional direct model services; environment configuration is used when
            omitted.

    Returns:
        ASGI application using the canonical discovery, invocation, and health routes.
    """

    resolved_upstreams = tuple(upstreams) if upstreams is not None else upstreams_from_env()
    app = FastAPI(title="CVAT Serverless Gateway")
    cvat_shim_routes.register_cvat_api_routes(
        app,
        GatewayCvatRouteProvider(resolved_upstreams),
    )
    return app


app = create_app()


__all__ = ["GatewayCvatRouteProvider", "create_app"]
