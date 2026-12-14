"""Register sensor watchdog heartbeat writes, validated status reads, and metrics.

``/metrics`` exports the heartbeat age and the failed checks of the Mac watchdogs for
Prometheus. It exports check names and exit codes only. NRP Prometheus is shared, so the
check summaries stay in the stored heartbeat, which the authorized status route returns.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Mapping

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from ingestion.sensors.api_requests import json_body, require_authorization
from ingestion.sensors.repository import SensorRepository, WatchdogHeartbeatStatus
from ingestion.sensors.settings import SensorIngestionSettings
from common.values.time_helpers import parse_rfc3339_ns


_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
"""Watchdog identifiers and check names: lowercase hyphenated words, safe as label values."""
_SUMMARY_CHARACTERS = 300
_FAILURE_KEYS = {"name", "summary", "exitCode"}

METRIC_WATCHDOG_IDS = ("chirpstack-archive", "chirpstack-archive-backup")
"""Watchdog identities that ``/metrics`` exports, as the Mac Studio watchdog publishes them."""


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
            "failures": payload.get("failures"),
        }

    @app.get("/metrics", include_in_schema=False)
    def watchdog_metrics() -> Response:
        """Export the newest heartbeat of each Mac watchdog in Prometheus text format.

        The Ingress routes only ``/chirpstack-integration``, so this route stays inside the
        cluster. A database error fails the scrape, and the missing-metrics alert fires.

        Returns:
            The heartbeat age and failed checks of each watchdog with a valid heartbeat.
        """

        heartbeats = {
            watchdog_id: repository.latest_watchdog_heartbeat(watchdog_id)
            for watchdog_id in METRIC_WATCHDOG_IDS
        }
        return Response(
            _render_watchdog_metrics(heartbeats),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )


def _render_watchdog_metrics(heartbeats: Mapping[str, WatchdogHeartbeatStatus | None]) -> str:
    """Render heartbeat age, failed checks, and exit codes as Prometheus text.

    The age follows the archive dead-man: the receipt age, plus any delay between the
    Mac's ``time`` and the receipt. A missing or invalid heartbeat exports nothing for its
    watchdog, so its series go absent and the missing-metrics alert fires.

    Args:
        heartbeats: Newest stored heartbeat of each watchdog, or ``None``.

    Returns:
        Prometheus text exposition with a trailing newline.
    """

    ages: list[str] = []
    failing: list[str] = []
    exit_codes: list[str] = []
    for watchdog_id, heartbeat in heartbeats.items():
        if heartbeat is None:
            continue
        try:
            _validate_watchdog_heartbeat(heartbeat.payload)
        except HTTPException:
            continue
        identity = f'watchdog_id="{watchdog_id}"'
        observed_at, _ = parse_rfc3339_ns(heartbeat.payload["time"])
        # The dead-man's rule: receipt age, plus any delay before the receipt.
        delay = max(0.0, (heartbeat.received_at - observed_at).total_seconds())
        ages.append(
            f"ihv_watchdog_heartbeat_age_seconds{{{identity}}} {heartbeat.age_seconds + delay}"
        )
        exit_by_name = {
            failure["name"]: failure["exitCode"]
            for failure in heartbeat.payload.get("failures") or []
        }
        for name in heartbeat.payload["failedChecks"]:
            series = f'{{{identity},check="{name}"}}'
            failing.append(f"ihv_watchdog_check_failing{series} 1")
            if exit_by_name.get(name) is not None:
                exit_codes.append(f"ihv_watchdog_check_exit_code{series} {exit_by_name[name]}")
    families = (
        (
            "ihv_watchdog_heartbeat_age_seconds",
            "Seconds since the Mac observed the newest valid heartbeat.",
            ages,
        ),
        (
            "ihv_watchdog_check_failing",
            "Failed checks of the newest valid heartbeat.",
            failing,
        ),
        ("ihv_watchdog_check_exit_code", "Exit code of a failed check, if any.", exit_codes),
    )
    lines = [
        line
        for name, description, samples in families
        for line in (f"# HELP {name} {description}", f"# TYPE {name} gauge", *samples)
    ]
    return "\n".join(lines) + "\n"


def _validate_watchdog_heartbeat(payload: Mapping[str, Any]) -> None:
    """Require every field the heartbeat contract defines.

    The identifier and each failed check name are lowercase hyphenated words of at most 64
    characters, and at most 32 checks can fail. So one heartbeat cannot store an unbounded
    payload, and every name is safe as a Prometheus label value. The optional ``failures``
    list names the failed checks in the same order, each with a summary of at most 300
    characters and an integer or null exit code.

    Args:
        payload: Decoded heartbeat body.

    Raises:
        HTTPException: 422 naming the first field that fails the contract.
    """

    watchdog_id = payload.get("watchdogId")
    observed_at = payload.get("time")
    healthy = payload.get("healthy")
    failed_checks = payload.get("failedChecks")
    if not isinstance(watchdog_id, str) or _NAME.fullmatch(watchdog_id) is None:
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
        or not all(isinstance(name, str) and _NAME.fullmatch(name) for name in failed_checks)
    ):
        raise HTTPException(
            status_code=422,
            detail="failedChecks must contain at most 32 lowercase hyphenated names",
        )
    failures = payload.get("failures")
    if failures is not None and (
        not isinstance(failures, list)
        or not all(_valid_failure(failure) for failure in failures)
        or [failure["name"] for failure in failures] != failed_checks
    ):
        raise HTTPException(
            status_code=422,
            detail="failures must name the failed checks in order with bounded detail",
        )


def _valid_failure(failure: object) -> bool:
    """Return whether one failure entry has exactly a name, a summary, and an exit code."""

    if not isinstance(failure, dict) or set(failure) != _FAILURE_KEYS:
        return False
    summary = failure["summary"]
    exit_code = failure["exitCode"]
    return (
        isinstance(summary, str)
        and len(summary) <= _SUMMARY_CHARACTERS
        and (exit_code is None or type(exit_code) is int)
    )


__all__ = ["METRIC_WATCHDOG_IDS", "register_watchdog_routes"]
