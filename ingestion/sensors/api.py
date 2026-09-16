"""Expose a token-authenticated ChirpStack HTTP integration endpoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from ingestion.sensors.api_requests import json_body, require_authorization
from ingestion.sensors.api_watchdog import register_watchdog_routes
from ingestion.sensors.contracts import uplink_from_http_event
from ingestion.sensors.repository import SensorRepository
from ingestion.sensors.settings import SensorIngestionSettings


def create_app(
    settings: SensorIngestionSettings | None = None,
    repository: SensorRepository | None = None,
) -> FastAPI:
    """Create the fail-closed sensor-ingestion application."""

    resolved_settings = settings or SensorIngestionSettings.from_env()
    resolved_repository = repository or SensorRepository.from_settings(
        resolved_settings.postgres,
        connect_timeout_seconds=resolved_settings.postgres_connect_timeout_seconds,
        statement_timeout_ms=resolved_settings.postgres_statement_timeout_ms,
        lock_timeout_ms=resolved_settings.postgres_lock_timeout_ms,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> Any:
        """Close the repository once the application stops serving.

        The close runs in a finally block, so a startup failure still releases the
        connection pool.
        """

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

    @app.get("/livez", include_in_schema=False)
    async def livez() -> dict[str, str]:
        """Report that the process is running, without touching the database."""

        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> dict[str, str]:
        """Report readiness only when the database is reachable and writable.

        Raises:
            HTTPException: 503 when the database is unavailable or read-only.
        """

        try:
            await run_in_threadpool(resolved_repository.ping)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="database unavailable") from exc
        return {"status": "ok"}

    @app.post("/chirpstack-integration", include_in_schema=False, status_code=204)
    async def ingest_event(
        request: Request,
        event: Annotated[str, Query(min_length=1, max_length=32)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> Response:
        """Store one ChirpStack integration event.

        An ``up`` event is normalized into an uplink row. Every other event kind is
        retained raw, so a decoder change later can still reprocess it.

        Args:
            request: Incoming request carrying the JSON event body.
            event: ChirpStack event kind from the query string.
            authorization: Bearer header carrying the integration token.

        Returns:
            An empty 204 response.

        Raises:
            HTTPException: 401 for a bad token, 400 or 413 for an unusable body, and
                422 when the event violates the uplink contract.
        """

        require_authorization(authorization, resolved_settings.token)
        payload = await json_body(request, resolved_settings.max_event_bytes)
        try:
            if event == "up":
                await run_in_threadpool(
                    resolved_repository.write_uplink,
                    uplink_from_http_event(payload),
                )
            else:
                await run_in_threadpool(
                    resolved_repository.write_raw_event,
                    event,
                    payload,
                )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return Response(status_code=204)

    register_watchdog_routes(app, resolved_settings, resolved_repository)

    @app.get("/chirpstack-integration", include_in_schema=False, status_code=204)
    def integration_preflight(
        authorization: Annotated[str | None, Header()] = None,
    ) -> Response:
        """Answer the ChirpStack integration preflight.

        ChirpStack refuses to save an integration whose endpoint does not answer, so
        this route proves both the token and the database before that save.

        Args:
            authorization: Bearer header carrying the integration token.

        Returns:
            An empty 204 response.

        Raises:
            HTTPException: 401 for a bad token.
        """

        require_authorization(authorization, resolved_settings.token)
        resolved_repository.ping()
        return Response(status_code=204)

    return app


__all__ = ["create_app"]
