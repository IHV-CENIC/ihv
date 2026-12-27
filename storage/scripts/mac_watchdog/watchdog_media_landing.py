"""Evaluate the state that the backup Mac's media-landing agent publishes every 5 minutes.

The landing agent copies each new ``IHV-UPLOAD`` file to S3 within minutes, so a new capture
never depends on a two-way sync folder until the nightly upload. This module turns its state
file into one ``media-landing`` watchdog result.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re

from common.io.json_helpers import load_json_object_or_empty
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts, watchdog_state_checks
from storage.scripts.mac_watchdog.watchdog_state_checks import timestamp_age_seconds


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
    payload = load_json_object_or_empty(path)
    observed_at = now or datetime.now(timezone.utc)
    status = str(payload.get("status", ""))
    reason = str(payload.get("reason", ""))
    try:
        success_age = timestamp_age_seconds(payload.get("last_success_at"), observed_at)
        walk_ages = {
            str(root): timestamp_age_seconds(walked_at, observed_at)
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
    audit_running = checksum_audit_running(config, observed_at)
    ok, summary = media_landing_verdict(
        status=status,
        reason=reason,
        success_age_seconds=success_age,
        oldest_walk_age_seconds=oldest_walk,
        lock_holder=lock_holder,
        checksum_audit_running=audit_running,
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
            "checksum_audit_running": audit_running,
            "landed_files": payload.get("landed_files"),
            "pending_files": payload.get("pending_files"),
        },
    )


def checksum_audit_running(
    config: watchdog_contracts.WatchdogConfig, observed_at: datetime
) -> bool:
    """Return whether the weekly checksum audit runs now, within its own run deadline.

    The audit reads the whole external disk for hours, so the landing agent's walk of that
    disk can take more than an hour. A stalled audit gets no grace, because the
    ``checksum-audit`` check owns it.

    Args:
        config: Audit state path and its run deadline.
        observed_at: Observation time.

    Returns:
        True when the audit state says ``running``, its process lives, and its run began no
        more than ``checksum_audit_run_max_age_seconds`` ago. False for missing or invalid
        state.
    """

    path = config.checksum_audit_state_file
    if not path.exists():
        return False
    payload = load_json_object_or_empty(path)
    if payload.get("status") != "running":
        return False
    if not watchdog_state_checks.pid_is_alive(payload.get("pid")):
        return False
    try:
        age = timestamp_age_seconds(payload.get("run_started_at"), observed_at)
    except (TypeError, ValueError):
        return False
    return age is not None and age <= config.checksum_audit_run_max_age_seconds


def media_landing_verdict(
    *,
    status: str,
    reason: str,
    success_age_seconds: float | None,
    oldest_walk_age_seconds: float | None,
    lock_holder: str | None,
    checksum_audit_running: bool = False,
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
        checksum_audit_running: Whether the weekly checksum audit runs within its deadline.
        config: ``media_landing_max_age_seconds``, ``media_landing_walk_max_age_seconds``,
            and ``media_landing_audit_grace_seconds``.

    Returns:
        Whether the check passes, and its one-line summary. One failing run, an unknown
        status, no successful run, no complete tree walk, or an age over its limit fails.
        A run that skipped behind the nightly upload gets the nightly's own deadline for
        both ages, because the ``nightly-upload`` check owns a nightly that runs too long.
        While the checksum audit runs, both limits get ``media_landing_audit_grace_seconds``
        more, because the audit's reads slow the walk of the external disk.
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
    if checksum_audit_running:
        age_limit += config.media_landing_audit_grace_seconds
        walk_limit += config.media_landing_audit_grace_seconds
    waiting = " during the checksum audit" if checksum_audit_running else ""
    waiting += f" while {lock_holder} holds the lock" if lock_holder else ""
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


__all__ = ["NAME", "media_landing_check", "media_landing_verdict"]
