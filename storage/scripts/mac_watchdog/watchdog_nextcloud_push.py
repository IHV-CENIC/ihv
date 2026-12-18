"""Evaluate the state that the backup Mac's one-way Nextcloud push publishes every 10 minutes.

The push agent sends landed media to Nextcloud every run and syncs each share once a day.
The sync moves a file that exists only on the server, and each server version that it
replaces, into a hold folder, so a change on the server can never delete a Mac file. This
module turns the push state file into one ``nextcloud-push`` watchdog result.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from common.io.json_helpers import load_json_object_or_empty
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.mac_watchdog.watchdog_state_checks import timestamp_age_seconds


NAME = "nextcloud-push"


def nextcloud_push_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report a failing or stale Nextcloud push, a stale share, or files held from the server.

    Args:
        config: State path, the last-success age limit, and the share-sync age limit.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with the status, reason, ages, limits, and each share's sync record.
        Missing state passes, because the agent may not be installed yet. Invalid
        timestamps fail.
    """

    path = config.nextcloud_push_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name=NAME,
            ok=True,
            summary="nextcloud push has not published state yet",
            details={"state_recorded": False},
        )
    payload = load_json_object_or_empty(path)
    observed_at = now or datetime.now(timezone.utc)
    status = str(payload.get("status", ""))
    reason = str(payload.get("reason", ""))
    shares = {
        str(name): dict(record) for name, record in dict(payload.get("shares") or {}).items()
    }
    try:
        success_age = timestamp_age_seconds(payload.get("last_success_at"), observed_at)
        sync_ages = {
            name: timestamp_age_seconds(record.get("last_sync_at"), observed_at)
            for name, record in shares.items()
        }
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name=NAME,
            ok=False,
            summary=f"nextcloud push state has an invalid timestamp: {exc}",
            details={"status": status, "error_type": type(exc).__name__},
        )
    share_details = {
        name: {
            "last_sync_age_seconds": sync_ages[name],
            "blocked": bool(record.get("blocked")),
            "server_only_count": int(record.get("server_only_count") or 0),
            "server_only": list(record.get("server_only") or []),
            "server_replaced_count": int(record.get("server_replaced_count") or 0),
            "server_replaced": list(record.get("server_replaced") or []),
            "server_replaced_hold": str(record.get("server_replaced_hold") or ""),
            "counts": dict(record.get("counts") or {}),
        }
        for name, record in shares.items()
    }
    ok, summary = nextcloud_push_verdict(
        status=status,
        reason=reason,
        success_age_seconds=success_age,
        shares=share_details,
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
            "maximum_age_seconds": config.nextcloud_push_max_age_seconds,
            "maximum_sync_age_seconds": config.nextcloud_push_sync_max_age_seconds,
            "pushed_files": payload.get("pushed_files"),
            "shares": share_details,
        },
    )


def nextcloud_push_verdict(
    *,
    status: str,
    reason: str,
    success_age_seconds: float | None,
    shares: dict[str, dict[str, Any]],
    config: watchdog_contracts.WatchdogConfig,
) -> tuple[bool, str]:
    """Decide whether the push state is healthy, and summarize it in one line.

    Args:
        status: ``ok`` or ``failing`` from the last run, or an unknown value.
        reason: The last run's reason. Empty after a successful run.
        success_age_seconds: Seconds since the last successful run began, or ``None`` when no
            run has succeeded.
        shares: Each share's ``last_sync_age_seconds``, ``blocked`` flag,
            ``server_only_count``, and ``server_replaced_count`` from its last sync report.
        config: ``nextcloud_push_max_age_seconds`` and ``nextcloud_push_sync_max_age_seconds``.

    Returns:
        Whether the check passes, and its one-line summary. A failing run, an unknown status,
        no successful run, or a success over its age limit fails. A share that has not
        synced, synced too long ago, waits at the move cap, held files that only the server
        had, or replaced server versions that the Mac never had also fails. The held-file
        and replaced-version failures last until that share's next sync, because each sync
        replaces the counts, so one batch gives one alert.
    """

    if status not in {"ok", "failing"}:
        return False, f"nextcloud push state has unsupported status {status!r}"
    if status == "failing":
        return False, f"nextcloud push failed: {reason or 'no reason recorded'}"
    if success_age_seconds is None:
        return False, "nextcloud push has no successful run yet"
    if success_age_seconds > config.nextcloud_push_max_age_seconds:
        return False, (
            f"nextcloud push last succeeded {success_age_seconds:.0f}s ago "
            f"(limit {config.nextcloud_push_max_age_seconds:.0f}s)"
        )
    if not shares:
        return False, "nextcloud push has no share records"
    sync_limit = config.nextcloud_push_sync_max_age_seconds
    for name, share in sorted(shares.items()):
        age = share["last_sync_age_seconds"]
        if share["blocked"]:
            return False, f"nextcloud push share {name} reached the move cap and waits for us"
        if age is None:
            return False, f"nextcloud push share {name} has not synced yet"
        if age > sync_limit:
            return False, (
                f"nextcloud push share {name} last synced {age:.0f}s ago "
                f"(limit {sync_limit:.0f}s)"
            )
        if share["server_only_count"]:
            return False, (
                f"nextcloud push share {name} held {share['server_only_count']} files that "
                "only the server had, such as "
                f"{', '.join(share['server_only'][:3]) or 'unlisted paths'}"
            )
        if replaced := share.get("server_replaced_count"):
            return False, (
                f"nextcloud push share {name} replaced {replaced} server "
                "versions that the Mac never had, such as "
                f"{', '.join(share['server_replaced'][:3]) or 'unlisted paths'}. The old "
                f"versions are in {share['server_replaced_hold'] or 'the hold folder'}"
            )
    ages = ", ".join(
        f"{name} {share['last_sync_age_seconds']:.0f}s"
        for name, share in sorted(shares.items())
    )
    return True, (
        f"nextcloud push status={status}, last success {success_age_seconds:.0f}s ago, "
        f"last share syncs {ages} ago"
    )


__all__ = ["NAME", "nextcloud_push_check", "nextcloud_push_verdict"]
