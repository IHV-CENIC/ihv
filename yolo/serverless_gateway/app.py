"""Aggregate independently scaled direct CVAT shims behind one dashboard endpoint."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from yolo.serverless_gateway.registry import Upstream, discover, upstreams_from_env


def create_app(upstreams: Sequence[Upstream] | None = None) -> FastAPI:
    """Create the single CVAT endpoint that fans out to independent model services."""
    resolved_upstreams = tuple(upstreams) if upstreams is not None else upstreams_from_env()
    app = FastAPI(title="CVAT Serverless Gateway")

    @app.get("/api/versions")
    def versions() -> dict[str, Any]:
        return {
            "dashboard": {"arch": "amd64", "label": "cvat-serverless-gateway", "os": "linux"}
        }

    @app.get("/api/functions")
    def functions() -> dict[str, dict[str, Any]]:
        discovered = discover(resolved_upstreams)
        return {name: document for name, (_, document) in discovered.items()}

    @app.get("/api/functions/{requested_name}")
    def function(requested_name: str) -> dict[str, Any]:
        discovered = discover(resolved_upstreams)
        try:
            return discovered[requested_name][1]
        except KeyError as error:
            raise HTTPException(status_code=404, detail="function not found") from error

    @app.post("/api/function_invocations")
    async def invoke(
        request: Request,
        x_nuclio_function_name: str | None = Header(default=None),
    ) -> Any:
        requested_name = x_nuclio_function_name or request.headers.get("x-nuclio-target")
        discovered = discover(resolved_upstreams)
        try:
            upstream, _ = discovered[str(requested_name)]
        except KeyError as error:
            raise HTTPException(status_code=404, detail="function not found") from error
        try:
            return upstream.invoke(str(requested_name), await request.json())
        except RuntimeError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
