"""Evaluate the state that the backup Mac's one-way Nextcloud push publishes every 10 minutes.

The push agent sends landed media to Nextcloud every run and syncs each share once a day.
The sync moves a file that exists only on the server, and each server version that it
replaces, into a hold folder, so a change on the server can never delete a Mac file. This
module turns the push state file into one ``nextcloud-push`` watchdog result.

A daily sync that uploads much new media can run for hours, and the push publishes no new
success until it ends. While it works, the state names its process in ``running``. A live
run younger than its own limit stands in for a recent success, so a long upload is no alert
but a stopped or stuck run still is.
"""

from __future__ import annotations

from datetime import datetime, timezone
from collections.abc import Mapping
from typing import Any

from common.io.json_helpers import load_json_object_or_empty
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.mac_watchdog.watchdog_state_checks import (
    pid_is_alive,
    timestamp_age_seconds,
)


NAME = "nextcloud-push"


def nextcloud_push_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report a failing or stale Nextcloud push, a stale share, or files held from the server.

    Args:
        config: State path, the last-success age limit, the share-sync age limit, and the
            run age limit.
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
    running = dict(payload.get("running") or {})
    try:
        success_age = timestamp_age_seconds(_success_end(payload), observed_at)
        run_age = (
            timestamp_age_seconds(running.get("started_at"), observed_at)
            if running and pid_is_alive(running.get("pid"))
            else None
        )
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
    run = (
        None
        if run_age is None
        else {"age_seconds": run_age, "phase": str(running.get("phase") or "")}
    )
    ok, summary = nextcloud_push_verdict(
        status=status,
        reason=reason,
        success_age_seconds=success_age,
        shares=share_details,
        config=config,
        run=run,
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
            "maximum_run_age_seconds": config.nextcloud_push_run_max_age_seconds,
            "run_in_progress": run,
            "pushed_files": payload.get("pushed_files"),
            "shares": share_details,
        },
    )


def _success_end(payload: Mapping[str, Any]) -> Any:
    """Return the end of the last successful run, or its start when the state has no end.

    An ``ok`` state comes from a run that succeeded, and its ``updated_at`` is the end of that
    run. The marker of a later run keeps the field. So a sync of more than an hour does not
    fail the check after it ends, as it did at 3713 s on December 26.
    """

    if (
        payload.get("status") == "ok"
        and payload.get("last_success_at")
        and payload.get("updated_at")
    ):
        return payload["updated_at"]
    return payload.get("last_success_at")


def nextcloud_push_verdict(
    *,
    status: str,
    reason: str,
    success_age_seconds: float | None,
    shares: dict[str, dict[str, Any]],
    config: watchdog_contracts.WatchdogConfig,
    run: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Decide whether the push state is healthy, and summarize it in one line.

    Args:
        status: ``ok`` or ``failing`` from the last run, or an unknown value.
        reason: The last run's reason. Empty after a successful run.
        success_age_seconds: Seconds since the last successful run ended, or ``None`` when no
            run has succeeded.
        shares: Each share's ``last_sync_age_seconds``, ``blocked`` flag,
            ``server_only_count``, and ``server_replaced_count`` from its last sync report.
        config: ``nextcloud_push_max_age_seconds``, ``nextcloud_push_sync_max_age_seconds``,
            and ``nextcloud_push_run_max_age_seconds``.
        run: The ``age_seconds`` and ``phase`` of a run whose process lives, or ``None``.

    Returns:
        Whether the check passes, and its one-line summary. A failing run, an unknown status,
        or no successful run fails. A success over its age limit fails, unless a live run is
        younger than the run limit. A live run over the run limit fails. A share that has not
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
    run_note = ""
    if run is not None:
        run_note = f", run in progress for {run['age_seconds']:.0f}s ({run['phase']})"
    if success_age_seconds > config.nextcloud_push_max_age_seconds:
        if run is None:
            return False, (
                f"nextcloud push last succeeded {success_age_seconds:.0f}s ago "
                f"(limit {config.nextcloud_push_max_age_seconds:.0f}s)"
            )
        if run["age_seconds"] > config.nextcloud_push_run_max_age_seconds:
            return False, (
                f"nextcloud push run in progress for {run['age_seconds']:.0f}s "
                f"(limit {config.nextcloud_push_run_max_age_seconds:.0f}s), in phase "
                f"{run['phase'] or 'unknown'}; last success {success_age_seconds:.0f}s ago"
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
        f"last share syncs {ages} ago{run_note}"
    )


__all__ = ["NAME", "nextcloud_push_check", "nextcloud_push_verdict"]
