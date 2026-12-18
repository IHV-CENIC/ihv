"""Run the Nextcloud temporary-file audit in its own LaunchAgent, and report its verdict.

A full scan of the synced trees can take minutes. The minute watchdog must send its
heartbeat each minute, so the ``com.ihv.nextcloud-temp-audit`` agent runs :func:`main`
every 5 minutes instead. Each run scans when the cached audit is due, or repeats the cached
verdict, and writes that verdict to a result file. The watchdog calls :func:`result_check`,
which only reads the result file. It fails when the file is missing or unreadable, or older
than its limit.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
import subprocess
from typing import Any, Mapping, Sequence

from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import media_sidecars
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.mac_watchdog import watchdog_state_checks
from storage.scripts.mac_watchdog.nextcloud_temp_audit import (
    audit_nextcloud_temp_files as _audit_nextcloud_temp_files,
)
from common.io.json_helpers import (
    load_json_object_or_empty,
    write_json_object_atomically as _write_json_object_atomically,
)
from common.values.time_helpers import parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc


_CHECK_NAME = "nextcloud-temp-files"

_UPLOAD_BISYNC_PROCESS_PATTERN = "/run-ihv-upload-bisync.sh"


def _upload_bisync_is_running() -> bool:
    """Return whether the separate local IHV-UPLOAD bisync wrapper is active."""

    try:
        result = subprocess.run(
            ["pgrep", "-f", _UPLOAD_BISYNC_PROCESS_PATTERN],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


_NEXTCLOUD_DEFERRAL_CAUSES = {
    "nightly-upload-active": "nightly upload is active",
    "upload-bisync-active": "local bisync is active",
}


def _nextcloud_audit_deferral(
    config: watchdog_contracts.WatchdogConfig,
) -> dict[str, Any] | None:
    """Return why a fresh Nextcloud tree scan must wait, or ``None`` when it can run.

    Args:
        config: Location of the nightly-upload state file.

    Returns:
        Deferral details with the reason, or ``None`` when no live upload or bisync
        process uses the tree. A stale upload state with a dead process does not defer.
    """

    upload_state = load_json_object_or_empty(config.nightly_upload_state_file)
    if str(
        upload_state.get("status", "")
    ).lower() == "running" and watchdog_state_checks.pid_is_alive(upload_state.get("pid")):
        return {
            "deferred": True,
            "reason": "nightly-upload-active",
            "upload_stage": str(upload_state.get("stage", "unknown")),
        }
    if _upload_bisync_is_running():
        return {"deferred": True, "reason": "upload-bisync-active"}
    return None


def _nextcloud_temp_file_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Return a cached Nextcloud audit or scan and record a fresh observation.

    Live nightly-upload and bisync processes defer the tree scan. A deferral repeats the
    verdict of the last audit, so a busy tree never reads as a recovery. Missing or
    corrupt audit state acts as an empty cache. A fresh scan records owner-only state.

    Args:
        config: Upload state, Nextcloud tree, cache path, and audit thresholds.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with audit counts and cache status. A deferral adds its reason,
        and without a previous audit it passes. A scan failure returns a failed
        result. Confirmed orphaned chunks fail.

    Raises:
        OSError: If the fresh audit state cannot be written atomically.
    """

    observed_at = now or datetime.now(timezone.utc)
    state_path = config.nextcloud_temp_audit_state_file
    payload = load_json_object_or_empty(state_path)
    try:
        last_checked = _parse_aware_rfc3339_utc(str(payload.get("checked_at", "")))
    except (TypeError, ValueError):
        last_checked = None

    deferral = _nextcloud_audit_deferral(config)
    if deferral is not None:
        wait = f"audit deferred while {_NEXTCLOUD_DEFERRAL_CAUSES[deferral['reason']]}"
        if last_checked is None:
            return monitor_checks.CheckResult(
                name=_CHECK_NAME,
                ok=True,
                summary=f"Nextcloud temporary-file {wait}",
                details=deferral,
            )
        last = _nextcloud_audit_result(payload, cached=True)
        return monitor_checks.CheckResult(
            name=last.name,
            ok=last.ok,
            summary=f"{last.summary}; fresh {wait}",
            details={**last.details, **deferral},
        )

    cached = (
        last_checked is not None
        and max(0.0, (observed_at - last_checked).total_seconds())
        < config.nextcloud_temp_audit_interval_seconds
    )
    if not cached:
        sidecars = media_sidecars.SidecarIndex()
        try:
            payload = _audit_nextcloud_temp_files(
                config.nextcloud_roots,
                now=observed_at,
                orphan_age_seconds=config.nextcloud_temp_orphan_age_seconds,
                confirmation_seconds=config.nextcloud_temp_audit_interval_seconds,
                previous_payload=payload,
                visit=sidecars.visit,
            ).to_payload()
        except (OSError, ValueError) as exc:
            return monitor_checks.CheckResult(
                name=_CHECK_NAME,
                ok=False,
                summary=f"Nextcloud temporary-file audit failed: {exc}",
                details={
                    "roots": [str(root) for root in config.nextcloud_roots],
                    "error_type": type(exc).__name__,
                },
            )
        _write_json_object_atomically(
            config.media_sidecar_state_file,
            sidecars.payload(observed_at),
            parent_mode=0o700,
            file_mode=0o600,
        )
        _write_json_object_atomically(
            state_path,
            payload,
            parent_mode=0o700,
            file_mode=0o600,
        )
    return _nextcloud_audit_result(payload, cached=cached)


def _nextcloud_audit_result(
    payload: Mapping[str, Any], *, cached: bool
) -> monitor_checks.CheckResult:
    """Turn one stored audit payload into the check verdict.

    Args:
        payload: Audit counts as written to the audit state file.
        cached: Whether the payload comes from an earlier audit.

    Returns:
        A failed result when the audit confirmed orphaned chunks, else a passed result
        that names any aged candidates still awaiting confirmation.
    """

    orphan_count = int(payload.get("orphan_file_count") or 0)
    group_count = int(payload.get("orphan_group_count") or 0)
    candidate_count = int(payload.get("aged_candidate_file_count") or 0)
    candidate_group_count = int(payload.get("aged_candidate_group_count") or 0)
    counterpart_count = int(payload.get("complete_counterpart_group_count") or 0)
    missing_count = int(payload.get("missing_counterpart_group_count") or 0)
    if orphan_count:
        summary = (
            f"{orphan_count} orphaned Nextcloud chunk(s) in {group_count} transfer group(s); "
            f"complete counterparts={counterpart_count}, missing counterparts={missing_count}"
        )
    elif candidate_count:
        summary = (
            "no confirmed orphaned Nextcloud chunks; "
            f"{candidate_count} aged candidate(s) in "
            f"{candidate_group_count} transfer group(s) "
            "await unchanged confirmation"
        )
    else:
        summary = (
            "no orphaned Nextcloud chunks; "
            f"active temporary files={int(payload.get('active_file_count') or 0)}"
        )
    return monitor_checks.CheckResult(
        name=_CHECK_NAME,
        ok=orphan_count == 0,
        summary=summary,
        details={**payload, "cached": cached},
    )


def run_audit(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Run one audit agent pass and record its verdict for the watchdog.

    Args:
        config: Upload state, Nextcloud trees, cache and result paths, and thresholds.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        The verdict of this pass: a fresh scan, the cached audit, or a deferral.

    Raises:
        OSError: If the audit state or the result file cannot be written atomically.
    """

    observed_at = now or datetime.now(timezone.utc)
    result = _nextcloud_temp_file_check(config, now=observed_at)
    _write_json_object_atomically(
        config.nextcloud_temp_audit_result_file,
        {
            "version": 1,
            "observed_at": observed_at.isoformat(),
            "ok": result.ok,
            "summary": result.summary,
            "details": result.details,
        },
        parent_mode=0o700,
        file_mode=0o600,
    )
    return result


def result_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Return the last verdict of the audit agent without reading the Nextcloud trees.

    Args:
        config: Result path and its maximum age.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        The stored verdict with the age of the result. A missing, unreadable, or stale
        result fails, because then the agent has stopped or its scan runs too long.
    """

    observed_at = now or datetime.now(timezone.utc)
    stored = load_json_object_or_empty(config.nextcloud_temp_audit_result_file)
    try:
        age = watchdog_state_checks.timestamp_age_seconds(
            stored.get("observed_at"), observed_at
        )
    except ValueError:
        age = None
    if age is None or not isinstance(stored.get("ok"), bool):
        return monitor_checks.CheckResult(
            name=_CHECK_NAME,
            ok=False,
            summary="no readable result from the nextcloud-temp-audit agent",
            details={"result_file": str(config.nextcloud_temp_audit_result_file)},
        )
    limit = config.nextcloud_temp_audit_result_max_age_seconds
    if age > limit:
        return monitor_checks.CheckResult(
            name=_CHECK_NAME,
            ok=False,
            summary=(
                f"the nextcloud-temp-audit result is {age:.0f}s old (limit {limit:.0f}s); "
                "the agent stopped or its scan runs too long"
            ),
            details={
                "result_age_seconds": age,
                "last_ok": stored["ok"],
                "last_summary": str(stored.get("summary", "")),
            },
        )
    details = stored.get("details")
    return monitor_checks.CheckResult(
        name=_CHECK_NAME,
        ok=stored["ok"],
        summary=str(stored.get("summary", "")),
        details={
            **(details if isinstance(details, dict) else {}),
            "result_age_seconds": age,
        },
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one audit agent pass and print its verdict as one JSON line.

    Args:
        argv: Unused. The agent takes no arguments.

    Returns:
        Zero after the verdict is recorded, also when it reports orphaned chunks. The
        watchdog alerts on the verdict. A failure to record it raises instead.

    Raises:
        OSError: If the audit state or the result file cannot be written.
        ValueError: If the environment configuration is invalid.
    """

    del argv
    config = watchdog_contracts.WatchdogConfig.from_environment()
    observed_at = datetime.now(timezone.utc)
    result = run_audit(config, now=observed_at)
    print(
        json.dumps(
            {"observed_at": observed_at.isoformat(), "check": asdict(result)},
            sort_keys=True,
        )
    )
    return 0


__all__ = ["main", "result_check", "run_audit"]


if __name__ == "__main__":
    raise SystemExit(main())
