"""Expose a token-authenticated ChirpStack HTTP integration endpoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
import secrets
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response, status

from map.sensor_ingestion.contracts import uplink_from_http_event
from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import SensorIngestionSettings


def create_app(
    settings: SensorIngestionSettings | None = None,
    repository: SensorRepository | None = None,
) -> FastAPI:
    """Create the fail-closed sensor-ingestion application."""

    resolved_settings = settings or SensorIngestionSettings.from_env()
    resolved_repository = repository or SensorRepository.from_settings(
        resolved_settings.postgres
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> Any:
        try:
            yield
        finally:
            resolved_repository.close()

    app = FastAPI(
        title="IHV ChirpStack sensor ingestion",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        resolved_repository.ping()
        return {"status": "ok"}

    @app.post("/chirpstack-integration", include_in_schema=False, status_code=204)
    async def ingest_event(
        request: Request,
        event: Annotated[str, Query(min_length=1, max_length=32)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> Response:
        expected = f"Bearer {resolved_settings.token}"
        if authorization is None or not secrets.compare_digest(authorization, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="valid integration bearer token required",
            )
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                announced_length = int(content_length)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="invalid content length") from exc
            if announced_length > resolved_settings.max_event_bytes:
                raise HTTPException(status_code=413, detail="event body is too large")
        body = await request.body()
        if len(body) > resolved_settings.max_event_bytes:
            raise HTTPException(status_code=413, detail="event body is too large")
        try:
            payload: Any = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail="event body must be JSON") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="event body must be an object")
        try:
            if event == "up":
                resolved_repository.write_uplink(uplink_from_http_event(payload))
            else:
                resolved_repository.write_raw_event(event, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return Response(status_code=204)

    @app.get("/chirpstack-integration", include_in_schema=False, status_code=204)
    def integration_preflight(
        authorization: Annotated[str | None, Header()] = None,
    ) -> Response:
        expected = f"Bearer {resolved_settings.token}"
        if authorization is None or not secrets.compare_digest(authorization, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="valid integration bearer token required",
            )
        resolved_repository.ping()
        return Response(status_code=204)

    return app


__all__ = ["create_app"]
