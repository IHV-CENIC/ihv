"""Evaluate the state that the backup Mac's media-landing agent publishes every 5 minutes.

The landing agent copies each new ``IHV-UPLOAD`` file to S3 within minutes, so a new capture
never depends on a two-way sync folder until the nightly upload. This module turns its state
file into one ``media-landing`` watchdog result.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.monitoring import monitor_checks
from sensors.chirpstack.local_archive import watchdog_contracts
from sensors.chirpstack.local_archive.watchdog_state_checks import load_state


NAME = "media-landing"
# The operation name that storage/macos/run-nightly-upload.sh writes into the local lock.
NIGHTLY_LOCK_OPERATION = "nightly-upload"
# The landing agent's skip reason, such as "local media-tree lock is held by
# ihv-upload-bisync pid=123 since=...".
_LOCK_HOLDER = re.compile(r"lock is held by (\S+) pid=")


def media_landing_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report a failing or stale media-landing state from the internal disk.

    Args:
        config: State path and the last-success and tree-walk age limits.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with the status, reason, ages, limits, and lock holder. Missing
        state passes, because the agent may not be installed yet. Invalid timestamps fail.
    """

    path = config.media_landing_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name=NAME,
            ok=True,
            summary="media landing has not published state yet",
            details={"state_recorded": False},
        )
    payload = load_state(path)
    observed_at = now or datetime.now(timezone.utc)
    status = str(payload.get("status", ""))
    reason = str(payload.get("reason", ""))
    try:
        success_age = _age_seconds(payload.get("last_success_at"), observed_at)
        walk_ages = {
            str(root): _age_seconds(walked_at, observed_at)
            for root, walked_at in dict(payload.get("trees_walked_at") or {}).items()
        }
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name=NAME,
            ok=False,
            summary=f"media landing state has an invalid timestamp: {exc}",
            details={"status": status, "error_type": type(exc).__name__},
        )
    oldest_walk = max((age for age in walk_ages.values() if age is not None), default=None)
    holder = _LOCK_HOLDER.search(reason) if status == "skipped" else None
    lock_holder = holder.group(1) if holder else None
    ok, summary = media_landing_verdict(
        status=status,
        reason=reason,
        success_age_seconds=success_age,
        oldest_walk_age_seconds=oldest_walk,
        lock_holder=lock_holder,
        config=config,
    )
    return monitor_checks.CheckResult(
        name=NAME,
        ok=ok,
        summary=summary,
        details={
            "status": status,
            "reason": reason,
            "last_success_age_seconds": success_age,
            "maximum_age_seconds": config.media_landing_max_age_seconds,
            "tree_walk_age_seconds": walk_ages,
            "maximum_walk_age_seconds": config.media_landing_walk_max_age_seconds,
            "lock_holder": lock_holder,
            "landed_files": payload.get("landed_files"),
            "pending_files": payload.get("pending_files"),
        },
    )


def media_landing_verdict(
    *,
    status: str,
    reason: str,
    success_age_seconds: float | None,
    oldest_walk_age_seconds: float | None,
    lock_holder: str | None,
    config: watchdog_contracts.WatchdogConfig,
) -> tuple[bool, str]:
    """Decide whether the landing state is healthy, and summarize it in one line.

    Args:
        status: ``ok``, ``skipped``, or ``failing`` from the last run, or an unknown value.
        reason: The last run's reason. Empty after a successful run.
        success_age_seconds: Seconds since the last successful run began, or ``None`` when no
            run has succeeded.
        oldest_walk_age_seconds: Seconds since the stalest complete tree walk, or ``None``
            when no tree walk has completed.
        lock_holder: Operation that held the local media-tree lock when the run skipped, such
            as ``nightly-upload`` or ``ihv-upload-bisync``. ``None`` for other runs.
        config: ``media_landing_max_age_seconds`` and ``media_landing_walk_max_age_seconds``.

    Returns:
        Whether the check passes, and its one-line summary. One failing run, an unknown
        status, no successful run, no complete tree walk, or an age over its limit fails.
        A run that skipped behind the nightly upload gets the nightly's own deadline for
        both ages, because the ``nightly-upload`` check owns a nightly that runs too long.
    """

    if status not in {"ok", "skipped", "failing"}:
        return False, f"media landing state has unsupported status {status!r}"
    if status == "failing":
        return False, f"media landing failed: {reason or 'no reason recorded'}"
    age_limit = config.media_landing_max_age_seconds
    walk_limit = config.media_landing_walk_max_age_seconds
    if lock_holder == NIGHTLY_LOCK_OPERATION:
        age_limit = max(age_limit, config.nightly_upload_max_age_seconds)
        walk_limit = max(walk_limit, config.nightly_upload_max_age_seconds)
    waiting = f" while {lock_holder} holds the lock" if lock_holder else ""
    if success_age_seconds is None:
        return False, f"media landing has no successful run yet{waiting}"
    if success_age_seconds > age_limit:
        return False, (
            f"media landing last succeeded {success_age_seconds:.0f}s ago "
            f"(limit {age_limit:.0f}s){waiting}"
        )
    if oldest_walk_age_seconds is None:
        return False, "media landing has no complete tree walk yet"
    if oldest_walk_age_seconds > walk_limit:
        return False, (
            f"media landing walked its stalest tree {oldest_walk_age_seconds:.0f}s ago "
            f"(limit {walk_limit:.0f}s){waiting}"
        )
    return True, (
        f"media landing status={status}, last success {success_age_seconds:.0f}s ago, "
        f"stalest tree walk {oldest_walk_age_seconds:.0f}s ago{waiting}"
    )


def _age_seconds(value: Any, observed_at: datetime) -> float | None:
    """Return the age of one RFC 3339 timestamp, or ``None`` for an empty value.

    Raises:
        ValueError: If the value is not a timezone-qualified RFC 3339 timestamp.
    """

    if value in (None, ""):
        return None
    return max(0.0, (observed_at - parse_aware_rfc3339_utc(str(value))).total_seconds())


__all__ = ["NAME", "media_landing_check", "media_landing_verdict"]
