"""Run the Mac archive watchdog checks and report transition-based health alerts.

``watchdog_contracts.WatchdogConfig`` reads the configuration from the environment.
"""

from __future__ import annotations

from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import subprocess
import time
from typing import Any, Sequence
import urllib.request

from storage.scripts.mac_watchdog.watchdog_checks import (
    collect_checks as _collect_checks,
)
from storage.scripts.mac_watchdog.watchdog_contracts import WatchdogConfig
from k8s.alerting import smtp
from k8s.monitoring.monitor_checks import (
    CheckResult as _CheckResult,
    send_check,
    send_check_delivery_validation_pair,
)
from k8s.alerting.monitor import (
    configure_file_alert_environment as _configure_file_alert_environment,
    delivery_validation_requested as _delivery_validation_requested,
)
from common.values.time_helpers import utc_now_iso, utc_now_iso_offset


_ALERT_RESOURCE_TYPE = "chirpstack-archive-watchdog"
_ALERT_NAMESPACE = "ihv-mac-studio"
# A failed heartbeat post is sent once more after this pause. On December 29 and 30 single
# timeouts of one post failed the cluster dead-man three times.
_HEARTBEAT_RETRY_SECONDS = 2
# A heartbeat post counts as failed only after this many failed samples in a row.
_HEARTBEAT_FAILURES_TO_REPORT = 2


class CommandRunner:
    """Run bounded local commands from the configured Compose directory.

    Attributes:
        cwd: Working directory used for every command.
        timeout_seconds: Deadline applied to each child process.
    """

    def __init__(self, *, cwd: Path, timeout_seconds: int) -> None:
        """Store the command working directory and deadline.

        Args:
            cwd: Working directory used for every command.
            timeout_seconds: Positive child-process deadline.
        """

        self.cwd = cwd
        self.timeout_seconds = timeout_seconds

    def run(self, command: Sequence[str]) -> str:
        """Run one command and return stripped standard output.

        Args:
            command: Executable and arguments to invoke without a shell.

        Returns:
            Stripped standard output from a successful command.

        Raises:
            RuntimeError: If the command exits unsuccessfully.
            subprocess.TimeoutExpired: If the configured deadline expires.
        """

        result = subprocess.run(
            list(command),
            cwd=self.cwd,
            check=False,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "no command output"
            raise RuntimeError(
                f"command {command[0]!r} exited {result.returncode}: {detail[-1000:]}"
            )
        return result.stdout.strip()


def _post_heartbeat(
    config: WatchdogConfig,
    watchdog_id: str,
    result_name: str,
    checks: Sequence[_CheckResult],
) -> _CheckResult:
    """Publish one named heartbeat with its failed checks and their detail.

    The heartbeat is what proves the watchdog itself is alive, so it reports the run
    even when checks failed. ``failures`` keeps the summary (at most 300 characters) and
    the integer exit code of each failed check, so the cluster keeps the reason.
    A failed post is sent once more after ``_HEARTBEAT_RETRY_SECONDS``.

    Args:
        config: Watchdog endpoint and credential settings.
        checks: Results of every check this run performed.

    Returns:
        The result of the heartbeat publication itself.
    """

    observed_at = utc_now_iso()
    failed = [check for check in checks if not check.ok]
    body = json.dumps(
        {
            "watchdogId": watchdog_id,
            "time": observed_at,
            "healthy": not failed,
            "failedChecks": [check.name for check in failed],
            "failures": [_failure(check) for check in failed],
        },
        separators=(",", ":"),
    ).encode("utf-8")
    request = urllib.request.Request(
        config.heartbeat_url,
        data=body,
        method="POST",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {config.heartbeat_token}",
            "Content-Type": "application/json",
            "User-Agent": "ihv-chirpstack-archive-watchdog/1",
        },
    )

    def send() -> None:
        with urllib.request.urlopen(
            request, timeout=config.heartbeat_timeout_seconds
        ) as response:
            status_code = response.status
        if status_code != 204:
            raise RuntimeError(f"heartbeat endpoint returned HTTP {status_code}")

    attempts = 1
    try:
        send()
    except Exception:
        time.sleep(_HEARTBEAT_RETRY_SECONDS)
        attempts = 2
        try:
            send()
        except Exception as exc:
            return _CheckResult(
                result_name,
                False,
                f"cluster heartbeat failed twice: {type(exc).__name__}: {exc}",
                {"observed_at": observed_at, "error_type": type(exc).__name__},
            )
    return _CheckResult(
        result_name,
        True,
        "cluster heartbeat accepted with HTTP 204",
        {"observed_at": observed_at, "status_code": 204, "attempts": attempts},
    )


def _settle_heartbeat(config: WatchdogConfig, result: _CheckResult) -> _CheckResult:
    """Report a failed heartbeat post only on its second failed sample in a row.

    The state file keeps the failed samples in a row of each post. If the file cannot be
    written, the failure is reported at once, so a state fault cannot hide an outage.

    Args:
        config: Watchdog settings with the heartbeat state file.
        result: The result of one heartbeat post from :func:`_post_heartbeat`.

    Returns:
        The result, or a passed result that keeps the failure detail for the first failed
        sample.
    """

    path = config.heartbeat_state_file
    try:
        counts = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        counts = {}
    if not isinstance(counts, dict):
        counts = {}
    previous = counts.get(result.name)
    failures = 0 if result.ok else (previous if type(previous) is int else 0) + 1
    counts[result.name] = failures
    try:
        partial = path.with_name(f".{path.name}.partial")
        partial.write_text(json.dumps(counts, sort_keys=True), encoding="utf-8")
        os.replace(partial, path)
    except OSError as error:
        if result.ok:
            return result
        return replace(result, details={**result.details, "state_error": str(error)})
    if result.ok:
        return result
    details = {**result.details, "failed_samples_in_a_row": failures}
    if failures >= _HEARTBEAT_FAILURES_TO_REPORT:
        return replace(result, details=details)
    return _CheckResult(
        result.name, True, f"{result.summary}; reported if the next sample also fails", details
    )


def _failure(check: _CheckResult) -> dict[str, Any]:
    """Return the heartbeat detail of one failed check: its name, summary, and exit code."""

    exit_code = check.details.get("exit_code")
    return {
        "name": check.name,
        "summary": check.summary[:300],
        "exitCode": exit_code if type(exit_code) is int else None,
    }


def _publish_heartbeats(
    config: WatchdogConfig, checks: Sequence[_CheckResult]
) -> tuple[_CheckResult, _CheckResult]:
    """Publish backup health separately before the aggregate archive health."""

    backup_by_name = {
        check.name: check
        for check in checks
        if check.name in {"archive-backup", "core-backup", "service-state-backup"}
    }
    backup_checks = tuple(
        backup_by_name.get(
            name, _CheckResult(name, False, "backup check was not collected", {})
        )
        for name in ("archive-backup", "core-backup", "service-state-backup")
    )
    backup_publish = _settle_heartbeat(
        config,
        _post_heartbeat(
            config, "chirpstack-archive-backup", "archive-backup-heartbeat", backup_checks
        ),
    )
    aggregate_publish = _settle_heartbeat(
        config,
        _post_heartbeat(
            config, "chirpstack-archive", "external-heartbeat", (*checks, backup_publish)
        ),
    )
    return backup_publish, aggregate_publish


def _send_check(config: WatchdogConfig, check: _CheckResult) -> None:
    """Report one check outcome through the shared alert transition boundary.

    Each check is its own alert resource, so one failing check does not suppress the
    transitions of the others.
    """

    send_check(
        check,
        resource_type=_ALERT_RESOURCE_TYPE,
        namespace=_ALERT_NAMESPACE,
        state_file=config.alert_state_file,
    )


def _validate_alert_delivery() -> int:
    """Send the watchdog's isolated intentional failure/recovery pair."""

    result = send_check_delivery_validation_pair(
        resource_type=_ALERT_RESOURCE_TYPE,
        namespace=_ALERT_NAMESPACE,
        failure_reason="intentional watchdog failure/recovery email-path validation",
        recovery_reason="intentional watchdog email-path validation recovered",
    )
    print(json.dumps({"alert_delivery_validation": "failure-and-recovery-sent"}))
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run one observation and update transition-aware alert state.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        Zero when every runtime and heartbeat check is healthy, otherwise one.

    Raises:
        RuntimeError: If required SMTP configuration is incomplete.
        ValueError: If watchdog environment configuration is invalid.
    """

    validate_alert_delivery = _delivery_validation_requested(
        argv,
        description=__doc__,
        option="--validate-alert-delivery",
        help_text="send an isolated intentional failure/recovery pair through SMTP",
    )
    config = WatchdogConfig.from_environment()
    _configure_file_alert_environment(
        notifications_enabled=False,
        pod_name="ihv-mac-studio",
        subject_prefix="[IHV][Mac Studio]",
    )
    missing = smtp.missing_required_environment()
    if missing:
        raise RuntimeError("watchdog SMTP environment is incomplete: " + ", ".join(missing))
    if validate_alert_delivery:
        return _validate_alert_delivery()

    runner = CommandRunner(
        cwd=config.compose_directory,
        timeout_seconds=config.command_timeout_seconds,
    )
    try:
        checks = _collect_checks(config, runner)
    except Exception as exc:
        runtime = _CheckResult(
            "watchdog-runtime",
            False,
            f"watchdog collection failed: {type(exc).__name__}: {exc}",
            {"error_type": type(exc).__name__, "error": str(exc)},
        )
        _send_check(config, runtime)
        print(json.dumps({"healthy": False, "checks": [asdict(runtime)]}, sort_keys=True))
        return 1

    _send_check(
        config,
        _CheckResult(
            "watchdog-runtime",
            True,
            "watchdog collection completed",
            {"check_count": len(checks)},
        ),
    )
    for check in checks:
        _send_check(config, check)
    checks.extend(_publish_heartbeats(config, checks))
    healthy = all(check.ok for check in checks)
    print(
        json.dumps(
            {
                "healthy": healthy,
                "observed_at": utc_now_iso_offset(),
                "checks": [asdict(check) for check in checks],
            },
            sort_keys=True,
        )
    )
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
