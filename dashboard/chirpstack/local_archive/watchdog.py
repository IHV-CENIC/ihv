"""Configure the Mac archive watchdog and report transition-based health alerts."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Sequence
import urllib.request

from dashboard.chirpstack.local_archive.watchdog_contracts import (
    CheckResult as _CheckResult,
)
from dashboard.chirpstack.local_archive.watchdog_checks import (
    collect_checks as _collect_checks,
)
from scripts import k8s_failure_alert_smtp
from scripts.environment import positive_float_env as _positive_float_env
from scripts.send_k8s_failure_alert import main as send_failure_alert
from scripts.time_helpers import utc_now_iso


DEFAULT_COMPOSE_DIRECTORY = "/Users/ihv/chirpstack-docker"
DEFAULT_QOS_CUTOFF = "2026-08-21T05:12:20Z"
DEFAULT_HEARTBEAT_URL = (
    "https://map-ihv-cenic.nrp-nautilus.io/chirpstack-integration/watchdog-heartbeat"
)


@dataclass(frozen=True)
class WatchdogConfig:
    """Hold validated local paths, health thresholds, and reporting settings.

    Attributes:
        compose_directory: Local ChirpStack Compose project directory.
        compose_files: Ordered Compose files defining the monitored stack.
        qos_cutoff: Timezone-qualified start of the durable QoS contract.
        receipt_max_age_seconds: Maximum age of application and gateway receipts.
        backlog_max_age_seconds: Maximum age of outstanding delivery work.
        backlog_max_count: Maximum count of outstanding deliveries.
        disk_max_percent: Alert threshold for host and container data filesystems.
        command_timeout_seconds: Deadline applied to each local inspection command.
        observation_state_file: Owner-only restart observation state path.
        alert_state_file: Transition-aware alert state path.
        nightly_upload_state_file: Internal-disk nightly-upload stage state path.
        nightly_upload_reconcile_max_age_seconds: Reconcile-stage alert deadline.
        nightly_upload_max_age_seconds: Maximum age of any other active upload stage.
        nextcloud_unsorted_root: Nextcloud-backed unsorted tree scanned for temporary chunks.
        nextcloud_temp_audit_state_file: Dedicated cached audit result on the internal disk.
        nextcloud_temp_audit_interval_seconds: Interval between full local chunk scans.
        nextcloud_temp_orphan_age_seconds: Age after which a chunk is considered orphaned.
        heartbeat_url: Authenticated external dead-man endpoint.
        heartbeat_token: Bearer token for the external heartbeat.
        heartbeat_timeout_seconds: External heartbeat request deadline.
    """

    compose_directory: Path
    compose_files: tuple[Path, ...]
    qos_cutoff: str
    receipt_max_age_seconds: float
    backlog_max_age_seconds: float
    backlog_max_count: int
    disk_max_percent: int
    command_timeout_seconds: int
    observation_state_file: Path
    alert_state_file: Path
    nightly_upload_state_file: Path
    nightly_upload_reconcile_max_age_seconds: float
    nightly_upload_max_age_seconds: float
    nextcloud_unsorted_root: Path
    nextcloud_temp_audit_state_file: Path
    nextcloud_temp_audit_interval_seconds: float
    nextcloud_temp_orphan_age_seconds: float
    heartbeat_url: str
    heartbeat_token: str
    heartbeat_timeout_seconds: int

    @classmethod
    def from_environment(cls) -> WatchdogConfig:
        """Build watchdog configuration from process environment values.

        Returns:
            Validated local paths, thresholds, state destinations, and heartbeat settings.

        Raises:
            ValueError: If a required value is absent or a numeric/time value is invalid.
        """

        compose_directory = Path(
            os.environ.get("IHV_ARCHIVE_COMPOSE_DIRECTORY", DEFAULT_COMPOSE_DIRECTORY)
        )
        compose_files_value = os.environ.get("IHV_ARCHIVE_COMPOSE_FILES", "").strip()
        compose_files = (
            tuple(Path(value) for value in compose_files_value.split(":") if value)
            if compose_files_value
            else (
                compose_directory / "docker-compose.yml",
                compose_directory / "docker-compose.local-archive.yml",
            )
        )
        state_directory = Path(
            os.environ.get(
                "IHV_ARCHIVE_WATCHDOG_STATE_DIRECTORY",
                str(Path.home() / "Library/Application Support/IHV"),
            )
        )
        qos_cutoff = os.environ.get("IHV_ARCHIVE_QOS_CUTOFF", DEFAULT_QOS_CUTOFF)
        _parse_timestamp(qos_cutoff)
        return cls(
            compose_directory=compose_directory,
            compose_files=compose_files,
            qos_cutoff=qos_cutoff,
            receipt_max_age_seconds=_positive_float_env(
                "IHV_ARCHIVE_RECEIPT_MAX_AGE_SECONDS", 180
            ),
            backlog_max_age_seconds=_positive_float_env(
                "IHV_ARCHIVE_BACKLOG_MAX_AGE_SECONDS", 300
            ),
            backlog_max_count=_positive_int("IHV_ARCHIVE_BACKLOG_MAX_COUNT", 300),
            disk_max_percent=_bounded_percent("IHV_ARCHIVE_DISK_MAX_PERCENT", 85),
            command_timeout_seconds=_positive_int(
                "IHV_ARCHIVE_WATCHDOG_COMMAND_TIMEOUT_SECONDS", 15
            ),
            observation_state_file=state_directory / "chirpstack-watchdog-observations.json",
            alert_state_file=state_directory / "chirpstack-watchdog-alerts.json",
            nightly_upload_state_file=state_directory / "nightly-upload-state.json",
            nightly_upload_reconcile_max_age_seconds=_positive_float_env(
                "IHV_NIGHTLY_UPLOAD_RECONCILE_MAX_AGE_SECONDS", 900
            ),
            nightly_upload_max_age_seconds=_positive_float_env(
                "IHV_NIGHTLY_UPLOAD_MAX_AGE_SECONDS", 129_600
            ),
            nextcloud_unsorted_root=Path(
                os.environ.get(
                    "IHV_NEXTCLOUD_UNSORTED_ROOT",
                    "/Volumes/ihv-studio-ext/IHV-UPLOAD/_unsorted",
                )
            ),
            nextcloud_temp_audit_state_file=(state_directory / "nextcloud-temp-audit.json"),
            nextcloud_temp_audit_interval_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS", 21_600
            ),
            nextcloud_temp_orphan_age_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS", 86_400
            ),
            heartbeat_url=os.environ.get(
                "IHV_ARCHIVE_HEARTBEAT_URL", DEFAULT_HEARTBEAT_URL
            ).strip(),
            heartbeat_token=_required_environment("IHV_ARCHIVE_HEARTBEAT_TOKEN"),
            heartbeat_timeout_seconds=_positive_int(
                "IHV_ARCHIVE_HEARTBEAT_TIMEOUT_SECONDS", 15
            ),
        )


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


def _required_environment(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _positive_int(name: str, default: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


def _bounded_percent(name: str, default: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= 100:
        raise ValueError(f"{name} must be between 1 and 100")
    return value


def _parse_timestamp(value: str) -> datetime:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError("IHV_ARCHIVE_QOS_CUTOFF must include a timezone")
    return parsed.astimezone(timezone.utc)


def _publish_heartbeat(
    config: WatchdogConfig,
    checks: Sequence[_CheckResult],
) -> _CheckResult:
    observed_at = utc_now_iso()
    failed_checks = [check.name for check in checks if not check.ok]
    body = json.dumps(
        {
            "watchdogId": "chirpstack-archive",
            "time": observed_at,
            "healthy": not failed_checks,
            "failedChecks": failed_checks,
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
            "external-heartbeat",
            True,
            "cluster heartbeat accepted with HTTP 204",
            {"observed_at": observed_at, "status_code": status_code},
        )
    except Exception as exc:
        return _CheckResult(
            "external-heartbeat",
            False,
            f"cluster heartbeat failed: {type(exc).__name__}: {exc}",
            {"observed_at": observed_at, "error_type": type(exc).__name__},
        )


def _send_check(config: WatchdogConfig, check: _CheckResult) -> None:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8") as details:
        json.dump(asdict(check), details, indent=2, sort_keys=True)
        details.write("\n")
        details.flush()
        send_failure_alert(
            [
                "chirpstack-archive-watchdog",
                check.name,
                "ihv-mac-studio",
                "--status",
                "ok" if check.ok else "failing",
                "--reason",
                check.summary,
                "--exit-code",
                "0" if check.ok else "1",
                "--details-file",
                details.name,
                "--state-file",
                str(config.alert_state_file),
            ]
        )


def _configure_alert_environment() -> None:
    os.environ["FAILURE_ALERT_STATE_BACKEND"] = "file"
    os.environ["SEND_RECOVERY_ALERTS"] = "1"
    os.environ["FAILURE_ALERT_NOTIFICATIONS_ENABLED"] = "0"
    os.environ.setdefault("POD_NAME", "ihv-mac-studio")
    os.environ.setdefault("ALERT_EMAIL_SUBJECT_PREFIX", "[IHV Mac Studio]")


def _validate_alert_delivery(config: WatchdogConfig) -> int:
    with tempfile.TemporaryDirectory(prefix="ihv-watchdog-alert-") as state_directory:
        validation_config = WatchdogConfig(
            **{
                **asdict(config),
                "alert_state_file": Path(state_directory) / "alerts.json",
            }
        )
        failure = _CheckResult(
            "alert-delivery-validation",
            False,
            "intentional watchdog failure/recovery email-path validation",
            {"synthetic": True},
        )
        _send_check(validation_config, failure)
        _send_check(
            validation_config,
            _CheckResult(
                failure.name,
                True,
                "intentional watchdog email-path validation recovered",
                {"synthetic": True},
            ),
        )
    print(json.dumps({"alert_delivery_validation": "failure-and-recovery-sent"}))
    return 0


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-alert-delivery",
        action="store_true",
        help="send an isolated intentional failure/recovery pair through SMTP",
    )
    return parser.parse_args(argv)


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

    args = _parse_args(argv)
    config = WatchdogConfig.from_environment()
    _configure_alert_environment()
    missing = k8s_failure_alert_smtp.missing_required_environment()
    if missing:
        raise RuntimeError("watchdog SMTP environment is incomplete: " + ", ".join(missing))
    if args.validate_alert_delivery:
        return _validate_alert_delivery(config)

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
    checks.append(_publish_heartbeat(config, checks))
    healthy = all(check.ok for check in checks)
    print(
        json.dumps(
            {
                "healthy": healthy,
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "checks": [asdict(check) for check in checks],
            },
            sort_keys=True,
        )
    )
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
