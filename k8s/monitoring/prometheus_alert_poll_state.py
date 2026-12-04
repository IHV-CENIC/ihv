"""Keep the alert bridge's poll counters in its shared transition state.

The bridge counts failed scoped Prometheus reads in a row. It sends an outage message only
when the count reaches ``PROMETHEUS_ALERT_CONSECUTIVE_FAILURES``. It also counts the polls in
which a firing series is missing. It sends a recovery message only when that count reaches
``PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS``. Both counts live in the bridge state under keys
that only this module reads and writes.
"""

from __future__ import annotations

from typing import Any

from common.config.environment import positive_int_env
from k8s.failure_logging.k8s_failure_alert_state import resource_key
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_terminal_job_alerts

_FETCH_STATE_KEY = "prometheus_alert_fetch"
_RECOVERY_STATE_KEY = "prometheus_alert_recovery_candidates"


def record_fetch_failure(state: dict[str, Any]) -> tuple[int, int]:
    """Add one failed scoped read to the stored streak.

    Args:
        state: Bridge transition state, changed in place. The caller writes it.

    Returns:
        The new number of failed reads in a row, and the number that sends an outage message.
    """

    failure_count = _fetch_failure_count(state) + 1
    failure_threshold = _consecutive_failure_threshold()
    state[_FETCH_STATE_KEY] = {"consecutive_failures": failure_count}
    return failure_count, failure_threshold


def clear_fetch_failures(state: dict[str, Any]) -> bool:
    """Clear the stored streak after a complete scoped read.

    Args:
        state: Bridge transition state, changed in place. The caller writes it.

    Returns:
        Whether the state changed.
    """

    if not _fetch_failure_count(state):
        return False
    state.pop(_FETCH_STATE_KEY, None)
    return True


def _consecutive_failure_threshold() -> int:
    """Return the number of failed scheduled checks required for an outage alert."""

    return positive_int_env(
        "PROMETHEUS_ALERT_CONSECUTIVE_FAILURES",
        3,
        blank_as_missing=True,
    )


def _recovery_confirmation_threshold() -> int:
    """Return successful missing-series polls required before sending recovery."""

    return positive_int_env(
        "PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS",
        3,
        blank_as_missing=True,
    )


def _fetch_failure_count(state: dict[str, Any]) -> int:
    """Return the persisted consecutive scoped-query failure count."""

    payload = state.get(_FETCH_STATE_KEY)
    if not isinstance(payload, dict):
        return 0
    count = payload.get("consecutive_failures")
    return count if isinstance(count, int) and not isinstance(count, bool) and count > 0 else 0


def confirmed_recoveries(
    state: dict[str, Any],
    *,
    current: set[tuple[str, str]],
    previous: set[tuple[str, str]],
) -> tuple[set[tuple[str, str]], bool]:
    """Debounce recoveries across transient empty or incomplete Prometheus reads.

    Args:
        state: Bridge transition state, changed in place. The caller writes it.
        current: Series identities that fire in this complete read.
        previous: Series identities that the stored state shows as failing.

    Returns:
        The series identities whose recovery is confirmed in this poll, and whether the
        stored recovery counts changed.
    """

    raw_candidates = state.get(_RECOVERY_STATE_KEY)
    candidates = (
        {
            key: value
            for key, value in raw_candidates.items()
            if isinstance(key, str)
            and isinstance(value, int)
            and not isinstance(value, bool)
            and value > 0
        }
        if isinstance(raw_candidates, dict)
        else {}
    )
    missing = {
        identity
        for identity in previous - current
        if not prometheus_terminal_job_alerts.is_terminal_failure(identity[1])
    }
    missing_by_key = {
        resource_key(
            namespace, prometheus_alert_contract.ALERT_RESOURCE_TYPE, resource_name
        ): (
            namespace,
            resource_name,
        )
        for namespace, resource_name in missing
    }
    next_candidates: dict[str, int] = {}
    confirmed: set[tuple[str, str]] = set()
    threshold = _recovery_confirmation_threshold()
    for key, identity in missing_by_key.items():
        count = candidates.get(key, 0) + 1
        if count >= threshold:
            confirmed.add(identity)
        else:
            next_candidates[key] = count

    changed = candidates != next_candidates
    if next_candidates:
        state[_RECOVERY_STATE_KEY] = next_candidates
    else:
        state.pop(_RECOVERY_STATE_KEY, None)
    return confirmed, changed


__all__ = ["clear_fetch_failures", "confirmed_recoveries", "record_fetch_failure"]
