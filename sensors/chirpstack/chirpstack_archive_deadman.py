#!/usr/bin/env python3
"""Alert when the external Mac Studio archive-watchdog heartbeat becomes stale."""

from __future__ import annotations

import json
import math
import sys
import time
from typing import Any, Mapping
import urllib.error
import urllib.request

from common.config.environment import (
    positive_float_env as _positive_float_env,
    required_text_env as _required_text_env,
)
from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.failure_logging.k8s_failure_alert_state import STATUS_FAILING, STATUS_OK
from k8s.failure_logging.k8s_failure_alert_monitor import send_transition_with_json_details
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition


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


def _fetch_heartbeat_once() -> dict[str, Any]:
    """Read the watchdog heartbeat once, without retrying.

    The caller owns the retry policy, so this reports every failure to it rather than
    deciding which ones deserve another attempt.
    """

    request = urllib.request.Request(
        _required_text_env("DEADMAN_HEARTBEAT_STATUS_URL", DEFAULT_STATUS_URL),
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {_required_text_env('SENSOR_INGESTION_TOKEN')}",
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
    """Report whether a heartbeat read failure is worth another attempt.

    A server error or a transport failure can pass, so it is retried. A client error
    such as a rejected token will not pass, so it is reported immediately.
    """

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
    payload: Mapping[str, Any],
    maximum_age_seconds: float,
    *,
    expected_watchdog_id: str = "chirpstack-archive",
) -> tuple[bool, str]:
    """Require fresh receipt and observation times before reporting external health."""

    if payload.get("watchdogId") != expected_watchdog_id:
        raise ValueError("heartbeat response has the wrong watchdogId")
    age_value = payload.get("ageSeconds")
    if isinstance(age_value, bool) or not isinstance(age_value, (int, float)):
        raise ValueError("heartbeat response has no numeric ageSeconds")
    age_seconds = float(age_value)
    if not math.isfinite(age_seconds) or age_seconds < 0:
        raise ValueError("heartbeat response ageSeconds must be finite and nonnegative")
    reported_healthy = payload.get("healthy")
    if not isinstance(reported_healthy, bool):
        raise ValueError("heartbeat response has no boolean healthy state")
    failed_checks = payload.get("failedChecks")
    if not isinstance(failed_checks, list) or not all(
        isinstance(value, str) for value in failed_checks
    ):
        raise ValueError("heartbeat response has no valid failedChecks list")
    timestamps = []
    for field in ("observedAt", "receivedAt"):
        value = payload.get(field)
        if not isinstance(value, str):
            raise ValueError(f"heartbeat response has no valid {field}")
        timestamps.append(parse_aware_rfc3339_utc(value))
    observed_at, received_at = timestamps
    delivery_delay = (received_at - observed_at).total_seconds()
    # Receipt age remains authoritative if the sender clock is slightly ahead.
    observation_age = age_seconds + max(0.0, delivery_delay)
    summary = (
        f"latest cluster-received Mac Studio watchdog heartbeat is {age_seconds:.1f}s old "
        f"(limit {maximum_age_seconds:.0f}s)"
    )
    if not reported_healthy:
        failed_summary = ", ".join(failed_checks) or "unspecified local check"
        summary = f"{summary}; Mac watchdog reports failure: {failed_summary}"
    if observation_age > maximum_age_seconds:
        summary += f"; original observation is {observation_age:.1f}s old"
    return observation_age <= maximum_age_seconds and reported_healthy, summary


def _send_transition(
    *,
    status: str,
    reason: str,
    details: Mapping[str, object],
) -> int:
    """Send one dead-man transition with sender-owned temporary JSON details.

    Args:
        status: Current alert transition state.
        reason: Operator-facing heartbeat evaluation summary.
        details: JSON-serializable heartbeat evidence attached to the notification.

    Returns:
        The shared transition sender's exit code.
    """

    namespace = _required_text_env("DEADMAN_NAMESPACE", DEFAULT_NAMESPACE)
    owner = _required_text_env("DEADMAN_STATE_OWNER", DEFAULT_STATE_OWNER)
    return send_transition_with_json_details(
        AlertTransition(
            resource_type=RESOURCE_TYPE,
            resource_name=_required_text_env("DEADMAN_RESOURCE_NAME", RESOURCE_NAME),
            namespace=namespace,
            status=status,
            reason=reason,
            exit_code="0" if status == STATUS_OK else "1",
            state_owner_namespace=namespace,
            state_owner_resource_type="cronjob",
            state_owner_resource_name=owner,
        ),
        details,
    )


def run_deadman() -> int:
    """Fetch, evaluate, and transition-alert on the external heartbeat."""

    maximum_age_seconds = _positive_float_env("DEADMAN_MAX_AGE_SECONDS", 180)
    try:
        payload = _fetch_heartbeat()
        healthy, reason = evaluate_heartbeat(
            payload,
            maximum_age_seconds,
            expected_watchdog_id=_required_text_env(
                "DEADMAN_WATCHDOG_ID", "chirpstack-archive"
            ),
        )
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

    _send_transition(
        status=STATUS_OK if healthy else STATUS_FAILING,
        reason=reason,
        details=details,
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
