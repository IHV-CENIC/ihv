#!/usr/bin/env python3
"""Alert when the external Mac Studio archive-watchdog heartbeat becomes stale."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any, Mapping
import urllib.error
import urllib.request

from scripts.environment import positive_float_env as _positive_float_env
from scripts.k8s_failure_alert_state import STATUS_FAILING, STATUS_OK
from scripts import send_k8s_failure_alert


DEFAULT_STATUS_URL = (
    "http://map-sensor-ingestion.ihv-cenic.svc.cluster.local:8080/"
    "chirpstack-integration/watchdog-heartbeat?watchdog_id=chirpstack-archive"
)
HEARTBEAT_FETCH_ATTEMPTS = 3
HEARTBEAT_FETCH_RETRY_DELAY_SECONDS = 1.0
RESOURCE_TYPE = "external-deadman"
RESOURCE_NAME = "chirpstack-archive-watchdog"
DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_STATE_OWNER = "ihv-chirpstack-archive-deadman"


def _setting(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip() or default
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _fetch_heartbeat_once() -> dict[str, Any]:
    request = urllib.request.Request(
        _setting("DEADMAN_HEARTBEAT_STATUS_URL", DEFAULT_STATUS_URL),
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {_setting('SENSOR_INGESTION_TOKEN')}",
            "User-Agent": "ihv-chirpstack-archive-deadman/1",
        },
    )
    with urllib.request.urlopen(
        request,
        timeout=_positive_float_env("DEADMAN_HTTP_TIMEOUT_SECONDS", 20),
    ) as response:
        if response.status != 200:
            raise RuntimeError(f"heartbeat endpoint returned HTTP {response.status}")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("heartbeat endpoint did not return a JSON object")
    return payload


def _retryable_fetch_error(exc: Exception) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return 500 <= exc.code < 600
    return isinstance(exc, (TimeoutError, urllib.error.URLError))


def _fetch_heartbeat() -> dict[str, Any]:
    """Read the heartbeat after a bounded retry of transient transport failures."""

    last_error: Exception | None = None
    for attempt in range(1, HEARTBEAT_FETCH_ATTEMPTS + 1):
        try:
            return _fetch_heartbeat_once()
        except Exception as exc:
            if not _retryable_fetch_error(exc):
                raise
            last_error = exc
        if attempt < HEARTBEAT_FETCH_ATTEMPTS:
            time.sleep(HEARTBEAT_FETCH_RETRY_DELAY_SECONDS)
    if last_error is None:  # pragma: no cover - the loop always attempts a fetch
        raise RuntimeError("heartbeat fetch did not run")
    raise last_error


def evaluate_heartbeat(
    payload: Mapping[str, Any], maximum_age_seconds: float
) -> tuple[bool, str]:
    """Return external liveness and a credential-free operator summary."""

    if payload.get("watchdogId") != "chirpstack-archive":
        raise ValueError("heartbeat response has the wrong watchdogId")
    age_value = payload.get("ageSeconds")
    if isinstance(age_value, bool) or not isinstance(age_value, (int, float)):
        raise ValueError("heartbeat response has no numeric ageSeconds")
    age_seconds = float(age_value)
    if age_seconds < 0:
        raise ValueError("heartbeat response ageSeconds is negative")
    reported_healthy = payload.get("healthy")
    if not isinstance(reported_healthy, bool):
        raise ValueError("heartbeat response has no boolean healthy state")
    failed_checks = payload.get("failedChecks")
    if not isinstance(failed_checks, list) or not all(
        isinstance(value, str) for value in failed_checks
    ):
        raise ValueError("heartbeat response has no valid failedChecks list")
    summary = (
        f"latest cluster-received Mac Studio watchdog heartbeat is {age_seconds:.1f}s old "
        f"(limit {maximum_age_seconds:.0f}s)"
    )
    if not reported_healthy:
        failed_summary = ", ".join(failed_checks) or "unspecified local check"
        summary = f"{summary}; Mac watchdog reports failure: {failed_summary}"
    return age_seconds <= maximum_age_seconds and reported_healthy, summary


def _send_transition(*, status: str, reason: str, details_file: str = "") -> int:
    namespace = _setting("DEADMAN_NAMESPACE", DEFAULT_NAMESPACE)
    owner = _setting("DEADMAN_STATE_OWNER", DEFAULT_STATE_OWNER)
    argv = [
        RESOURCE_TYPE,
        RESOURCE_NAME,
        namespace,
        "--status",
        status,
        "--reason",
        reason,
        "--exit-code",
        "0" if status == STATUS_OK else "1",
        "--state-owner-namespace",
        namespace,
        "--state-owner-resource-type",
        "cronjob",
        "--state-owner-resource-name",
        owner,
    ]
    if details_file:
        argv.extend(["--details-file", details_file])
    return send_k8s_failure_alert.main(argv)


def run_deadman() -> int:
    """Fetch, evaluate, and transition-alert on the external heartbeat."""

    maximum_age_seconds = _positive_float_env("DEADMAN_MAX_AGE_SECONDS", 180)
    try:
        payload = _fetch_heartbeat()
        healthy, reason = evaluate_heartbeat(payload, maximum_age_seconds)
        details: dict[str, Any] = {
            "watchdogId": payload.get("watchdogId"),
            "observedAt": payload.get("observedAt"),
            "receivedAt": payload.get("receivedAt"),
            "ageSeconds": payload.get("ageSeconds"),
            "watchdogHealthy": payload.get("healthy"),
            "failedChecks": payload.get("failedChecks"),
            "maximumAgeSeconds": maximum_age_seconds,
        }
    except Exception as exc:
        healthy = False
        reason = (
            "external Mac Studio watchdog heartbeat could not be read: "
            f"{type(exc).__name__}: {exc}"
        )
        details = {"errorType": type(exc).__name__, "error": str(exc)}

    with tempfile.TemporaryDirectory(prefix="ihv-chirpstack-deadman-") as temp_dir:
        details_path = Path(temp_dir) / "heartbeat-status.json"
        details_path.write_text(
            json.dumps(details, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        _send_transition(
            status=STATUS_OK if healthy else STATUS_FAILING,
            reason=reason,
            details_file=str(details_path),
        )
    print(
        json.dumps(
            {"healthy": healthy, "reason": reason, "details": details},
            sort_keys=True,
        )
    )
    return 0 if healthy else 1


def main() -> int:
    """Run one external dead-man evaluation."""

    try:
        return run_deadman()
    except Exception as exc:
        print(f"ChirpStack archive dead-man failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
