"""Expose a token-authenticated ChirpStack HTTP integration endpoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
import re
import secrets
from typing import Annotated, Any, Mapping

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
        """Report readiness only when the database answers a ping.

        Raises:
            HTTPException: 503 when the database is unavailable.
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
        """Record one external watchdog heartbeat.

        The heartbeat is stored as a raw event under a fixed source, so the Mac Studio
        watchdog never writes into the uplink stream.

        Args:
            request: Incoming request carrying the JSON heartbeat body.
            authorization: Bearer header carrying the integration token.

        Returns:
            An empty 204 response.

        Raises:
            HTTPException: 401 for a bad token, 400 or 413 for an unusable body, and
                422 when the heartbeat fails validation.
        """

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
        """Return the latest heartbeat one watchdog recorded, with its age.

        The stored payload is validated again on read, so a heartbeat written before a
        contract change cannot be reported as healthy.

        Args:
            watchdog_id: Watchdog identifier from the query string.
            authorization: Bearer header carrying the integration token.

        Returns:
            The watchdog identity, both timestamps, the age in seconds, the health
            flag, and the failed check names.

        Raises:
            HTTPException: 401 for a bad token, 404 when no heartbeat exists, and 422
                when the stored heartbeat fails validation.
        """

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

        _require_authorization(authorization, resolved_settings.token)
        resolved_repository.ping()
        return Response(status_code=204)

    return app


_WATCHDOG_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _require_authorization(authorization: str | None, token: str) -> None:
    """Require the exact integration bearer token.

    The comparison is constant time, so a rejected request does not reveal how much
    of the token was correct.

    Args:
        authorization: Authorization header value, or None when absent.
        token: Configured integration token.

    Raises:
        HTTPException: 401 when the header is absent or does not match.
    """

    expected = f"Bearer {token}"
    if authorization is None or not secrets.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="valid integration bearer token required",
        )


async def _json_body(request: Request, maximum_bytes: int) -> dict[str, Any]:
    """Read one bounded JSON object from the request body.

    An announced length over the bound is rejected before the body is read, and the
    body itself is measured again, because the announced length can be wrong.

    Args:
        request: Incoming request.
        maximum_bytes: Largest accepted body size.

    Returns:
        The decoded JSON object.

    Raises:
        HTTPException: 413 when the body is too large, and 400 when the content
            length, the encoding, or the JSON shape is unusable.
    """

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


def _validate_watchdog_heartbeat(payload: Mapping[str, Any]) -> None:
    """Require every field the heartbeat contract defines.

    The identifier, the failed check names, and their count are all bounded, so one
    heartbeat cannot store an unbounded payload.

    Args:
        payload: Decoded heartbeat body.

    Raises:
        HTTPException: 422 naming the first field that fails the contract.
    """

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
