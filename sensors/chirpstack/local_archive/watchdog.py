"""Run the Mac archive watchdog checks and report transition-based health alerts.

``watchdog_contracts.WatchdogConfig`` reads the configuration from the environment.
"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import subprocess
from typing import Any, Sequence
import urllib.request

from sensors.chirpstack.local_archive.watchdog_checks import (
    collect_checks as _collect_checks,
)
from sensors.chirpstack.local_archive.watchdog_contracts import WatchdogConfig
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
    try:
        with urllib.request.urlopen(
            request, timeout=config.heartbeat_timeout_seconds
        ) as response:
            status_code = response.status
        if status_code != 204:
            raise RuntimeError(f"heartbeat endpoint returned HTTP {status_code}")
        return _CheckResult(
            result_name,
            True,
            "cluster heartbeat accepted with HTTP 204",
            {"observed_at": observed_at, "status_code": status_code},
        )
    except Exception as exc:
        return _CheckResult(
            result_name,
            False,
            f"cluster heartbeat failed: {type(exc).__name__}: {exc}",
            {"observed_at": observed_at, "error_type": type(exc).__name__},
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
    backup_publish = _post_heartbeat(
        config, "chirpstack-archive-backup", "archive-backup-heartbeat", backup_checks
    )
    aggregate_publish = _post_heartbeat(
        config, "chirpstack-archive", "external-heartbeat", (*checks, backup_publish)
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
        subject_prefix="[IHV Mac Studio]",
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
