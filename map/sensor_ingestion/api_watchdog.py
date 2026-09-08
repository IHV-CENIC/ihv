"""Register sensor watchdog heartbeat writes and validated status reads."""

from __future__ import annotations

import re
from typing import Annotated, Any, Mapping

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from map.sensor_ingestion.api_requests import json_body, require_authorization
from map.sensor_ingestion.repository import SensorRepository
from map.sensor_ingestion.settings import SensorIngestionSettings
from scripts.time_helpers import parse_rfc3339_ns


_WATCHDOG_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def register_watchdog_routes(
    app: FastAPI,
    settings: SensorIngestionSettings,
    repository: SensorRepository,
) -> None:
    """Attach heartbeat routes using the application's settings and repository."""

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

        require_authorization(authorization, settings.token)
        payload = await json_body(request, settings.max_event_bytes)
        _validate_watchdog_heartbeat(payload)
        await run_in_threadpool(
            repository.write_raw_event,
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

        require_authorization(authorization, settings.token)
        heartbeat = repository.latest_watchdog_heartbeat(watchdog_id)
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


__all__ = ["register_watchdog_routes"]
