"""Expose a token-authenticated ChirpStack HTTP integration endpoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
import re
import secrets
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response, status
from starlette.concurrency import run_in_threadpool

from map.sensor_ingestion.contracts import uplink_from_http_event
from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import SensorIngestionSettings
from scripts.time_helpers import parse_rfc3339_ns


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
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> dict[str, str]:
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
        _require_authorization(authorization, resolved_settings.token)
        payload = await _json_body(request, resolved_settings.max_event_bytes)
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

    @app.post(
        "/chirpstack-integration/watchdog-heartbeat",
        include_in_schema=False,
        status_code=204,
    )
    async def record_watchdog_heartbeat(
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
    ) -> Response:
        _require_authorization(authorization, resolved_settings.token)
        payload = await _json_body(request, resolved_settings.max_event_bytes)
        _validate_watchdog_heartbeat(payload)
        await run_in_threadpool(
            resolved_repository.write_raw_event,
            "watchdog_heartbeat",
            payload,
            source="mac_studio_watchdog",
        )
        return Response(status_code=204)

    @app.get(
        "/chirpstack-integration/watchdog-heartbeat",
        include_in_schema=False,
    )
    def watchdog_heartbeat_status(
        watchdog_id: Annotated[
            str,
            Query(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$"),
        ],
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict[str, Any]:
        _require_authorization(authorization, resolved_settings.token)
        heartbeat = resolved_repository.latest_watchdog_heartbeat(watchdog_id)
        if heartbeat is None:
            raise HTTPException(status_code=404, detail="watchdog heartbeat not found")
        payload = heartbeat.payload
        _validate_watchdog_heartbeat(payload)
        return {
            "watchdogId": payload["watchdogId"],
            "observedAt": payload["time"],
            "receivedAt": heartbeat.received_at.isoformat(),
            "ageSeconds": heartbeat.age_seconds,
            "healthy": payload["healthy"],
            "failedChecks": payload["failedChecks"],
        }

    @app.get("/chirpstack-integration", include_in_schema=False, status_code=204)
    def integration_preflight(
        authorization: Annotated[str | None, Header()] = None,
    ) -> Response:
        _require_authorization(authorization, resolved_settings.token)
        resolved_repository.ping()
        return Response(status_code=204)

    return app


_WATCHDOG_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _require_authorization(authorization: str | None, token: str) -> None:
    expected = f"Bearer {token}"
    if authorization is None or not secrets.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="valid integration bearer token required",
        )


async def _json_body(request: Request, maximum_bytes: int) -> dict[str, Any]:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            announced_length = int(content_length)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid content length") from exc
        if announced_length > maximum_bytes:
            raise HTTPException(status_code=413, detail="event body is too large")
    body = await request.body()
    if len(body) > maximum_bytes:
        raise HTTPException(status_code=413, detail="event body is too large")
    try:
        payload: Any = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="event body must be JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="event body must be an object")
    return payload


def _validate_watchdog_heartbeat(payload: dict[str, Any]) -> None:
    watchdog_id = payload.get("watchdogId")
    observed_at = payload.get("time")
    healthy = payload.get("healthy")
    failed_checks = payload.get("failedChecks")
    if not isinstance(watchdog_id, str) or _WATCHDOG_ID.fullmatch(watchdog_id) is None:
        raise HTTPException(status_code=422, detail="invalid watchdogId")
    if not isinstance(observed_at, str):
        raise HTTPException(status_code=422, detail="time must be RFC 3339 text")
    try:
        parse_rfc3339_ns(observed_at)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not isinstance(healthy, bool):
        raise HTTPException(status_code=422, detail="healthy must be boolean")
    if (
        not isinstance(failed_checks, list)
        or len(failed_checks) > 32
        or not all(isinstance(value, str) and 1 <= len(value) <= 64 for value in failed_checks)
    ):
        raise HTTPException(
            status_code=422,
            detail="failedChecks must contain at most 32 bounded names",
        )


__all__ = ["create_app"]
