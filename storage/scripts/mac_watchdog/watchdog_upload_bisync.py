"""Evaluate the state that the IHV-UPLOAD bisync and its hold guard write after each run.

The bisync LaunchAgent keeps the two ``IHV-UPLOAD`` trees of the backup Mac in step. After
each run, ``storage.scripts.removals.bisync_hold_guard`` checks each file that the run moved
into a hold, puts back each one without a reason, and writes this state. This module turns
the state into one ``upload-bisync`` watchdog result. It fails for a failed bisync run, such as
a stop at the delete limit, for a guard that could not finish, for a run that is too old, and
for a while after the guard puts a file back.
"""

from __future__ import annotations

from datetime import datetime, timezone

from common.io.json_helpers import load_json_object_or_empty
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.mac_watchdog.watchdog_state_checks import timestamp_age_seconds


NAME = "upload-bisync"


def upload_bisync_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Report a failed or stale bisync run, a guard error, or a recent restore.

    Args:
        config: State path, the run age limit, and the restore alert window.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with the last run, its counts, and the last restore. Missing state
        passes, because the guard may not be installed yet. An invalid timestamp fails.
    """

    path = config.upload_bisync_state_file
    if not path.exists():
        return monitor_checks.CheckResult(
            name=NAME,
            ok=True,
            summary="upload bisync has not published state yet",
            details={"state_recorded": False},
        )
    state = load_json_object_or_empty(path)
    observed_at = now or datetime.now(timezone.utc)
    try:
        run_age = timestamp_age_seconds(state.get("finished_at"), observed_at)
        restore_age = timestamp_age_seconds(state.get("last_restore_at"), observed_at)
    except (TypeError, ValueError) as exc:
        return monitor_checks.CheckResult(
            name=NAME,
            ok=False,
            summary=f"upload bisync state has an invalid timestamp: {exc}",
            details={"error_type": type(exc).__name__},
        )
    bisync_status = int(state.get("bisync_status") or 0)
    error = str(state.get("error") or "")
    last_restored = list(state.get("last_restored") or [])
    if run_age is None or run_age > config.upload_bisync_max_age_seconds:
        summary = f"no finished bisync run for {_hours(run_age)}"
    elif error:
        summary = f"the hold guard could not finish: {error}"
    elif bisync_status:
        summary = f"bisync exited {bisync_status}; read ihv-upload-bisync.log"
    elif restore_age is not None and restore_age < config.upload_bisync_restore_alert_seconds:
        first = last_restored[0] if last_restored else "unknown path"
        summary = f"the hold guard put back held file(s) without a reason, first {first}"
    else:
        summary = ""
    return monitor_checks.CheckResult(
        name=NAME,
        ok=not summary,
        summary=summary
        or f"last run held {int(state.get('held_count') or 0)} file(s), all with a reason",
        details={
            "run_stamp": str(state.get("run_stamp") or ""),
            "run_age_seconds": run_age,
            "maximum_run_age_seconds": config.upload_bisync_max_age_seconds,
            "bisync_status": bisync_status,
            "error": error,
            "held_count": int(state.get("held_count") or 0),
            "reasons": dict(state.get("reasons") or {}),
            "restored_count": int(state.get("restored_count") or 0),
            "last_restore_age_seconds": restore_age,
            "last_restored": last_restored[:20],
            "restore_alert_seconds": config.upload_bisync_restore_alert_seconds,
        },
    )


def _hours(seconds: float | None) -> str:
    return "an unknown time" if seconds is None else f"{seconds / 3600:.1f} h"
