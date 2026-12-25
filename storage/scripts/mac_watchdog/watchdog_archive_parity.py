"""Evaluate the state that the weekly archive parity job writes on the backup Mac.

``storage.scripts.archive_parity.archive_parity`` copies each S3 capture that the archive
drive ``ihv-studio-ext`` lacks onto the drive. This module turns its state into one
``archive-parity`` watchdog result. It fails when the last run stopped, when no run finished
for eight days, when a staged copy failed its check or stayed in the stage folder, when a dry
run found a missing capture, and for a day after a run copied a capture, because a copy means
that the drive had lost a file.
"""

from __future__ import annotations

from datetime import datetime, timezone

from common.io.json_helpers import load_json_object_or_empty
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.mac_watchdog.watchdog_state_checks import timestamp_age_seconds


NAME = "archive-parity"


def archive_parity_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report a stopped or stale parity run, or a recent copy of a lost capture.

    Args:
        config: State path, the run age limit, and the copy alert window.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with the counts of the last run. Missing state passes, because the
        agent may not be installed yet. An invalid timestamp fails.
    """

    path = config.archive_parity_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name=NAME,
            ok=True,
            summary="archive parity has not published state yet",
            details={"state_recorded": False},
        )
    state = load_json_object_or_empty(path)
    observed_at = now or datetime.now(timezone.utc)
    try:
        run_age = timestamp_age_seconds(state.get("finished_at"), observed_at)
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name=NAME,
            ok=False,
            summary=f"archive parity state has an invalid timestamp: {exc}",
            details={"error_type": type(exc).__name__},
        )
    error = str(state.get("error") or "")
    copied = list(state.get("copied") or [])
    copied_count = int(state.get("copied_count") or 0)
    failed_checks = int(state.get("failed_checks") or 0)
    staged_unplaced = int(state.get("staged_unplaced") or 0)
    missing_captures = int(state.get("missing_captures") or 0)
    missing_listed = list(state.get("missing_captures_listed") or [])
    if run_age is None or run_age > config.archive_parity_max_age_seconds:
        age = "an unknown time" if run_age is None else f"{run_age / 86_400:.1f} days"
        summary = f"no finished archive parity run for {age}"
    elif error:
        summary = f"archive parity stopped: {error}"
    elif failed_checks or staged_unplaced:
        summary = (
            f"{failed_checks} staged capture(s) failed the S3 check and {staged_unplaced} "
            "staged capture(s) were not placed; they stay in the stage folder"
        )
    elif state.get("dry_run") and missing_captures:
        first = missing_listed[0] if missing_listed else "unknown path"
        summary = (
            f"a dry run found {missing_captures} S3 capture(s) that the archive drive lacks, "
            f"first {first}"
        )
    elif copied_count and run_age < config.archive_parity_copy_alert_seconds:
        first = copied[0] if copied else "unknown path"
        summary = (
            f"copied {copied_count} capture(s) that the archive drive lacked, first {first}"
        )
    else:
        summary = ""
    return monitor_checks.CheckResult(
        name=NAME,
        ok=not summary,
        summary=summary
        or (
            "the archive drive holds every S3 capture; "
            f"{int(state.get('missing_others') or 0)} other S3-only object(s)"
        ),
        details={
            "run_age_seconds": run_age,
            "maximum_run_age_seconds": config.archive_parity_max_age_seconds,
            "dry_run": bool(state.get("dry_run")),
            "error": error,
            "copied_count": copied_count,
            "copied": copied[:20],
            "missing_captures": missing_captures,
            "missing_captures_listed": missing_listed[:20],
            "missing_others": int(state.get("missing_others") or 0),
            "size_differs": int(state.get("size_differs") or 0),
            "ledger_skipped": int(state.get("ledger_skipped") or 0),
            "failed_checks": failed_checks,
            "staged_unplaced": staged_unplaced,
        },
    )
