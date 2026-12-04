"""Configure the Mac archive watchdog and report transition-based health alerts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import subprocess
from typing import Sequence
import urllib.request

from sensors.chirpstack.local_archive.watchdog_contracts import (
    CheckResult as _CheckResult,
)
from sensors.chirpstack.local_archive.watchdog_checks import (
    collect_checks as _collect_checks,
)
from k8s.failure_logging import k8s_failure_alert_smtp
from common.config.environment import (
    positive_float_env as _positive_float_env,
    positive_int_env as _positive_int_env,
    required_text_env as _required_text_env,
)
from k8s.monitoring.check_delivery_validation import send_check_delivery_validation_pair
from k8s.failure_logging.k8s_failure_alert_monitor import (
    configure_file_alert_environment as _configure_file_alert_environment,
    delivery_validation_requested as _delivery_validation_requested,
    send_transition_with_json_details as _send_transition_with_json_details,
)
from k8s.failure_logging.send_k8s_failure_alert import AlertTransition
from common.values.time_helpers import parse_aware_rfc3339_utc, utc_now_iso, utc_now_iso_offset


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
        archive_backup_state_file: Encrypted archive backup completion state path.
        archive_backup_max_age_seconds: Maximum age of the last verified backup.
        checksum_audit_state_file: Independent weekly checksum-audit state path.
        checksum_audit_max_age_seconds: Maximum time since its last run began.
        checksum_audit_run_max_age_seconds: Maximum active checksum-audit duration.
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
    archive_backup_state_file: Path
    archive_backup_max_age_seconds: float
    checksum_audit_state_file: Path
    checksum_audit_max_age_seconds: float
    checksum_audit_run_max_age_seconds: float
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
        try:
            parse_aware_rfc3339_utc(qos_cutoff)
        except ValueError as error:
            if str(error) == "timestamps must include a timezone":
                raise ValueError("IHV_ARCHIVE_QOS_CUTOFF must include a timezone") from error
            raise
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
            backlog_max_count=_positive_int_env("IHV_ARCHIVE_BACKLOG_MAX_COUNT", 300),
            disk_max_percent=_bounded_percent("IHV_ARCHIVE_DISK_MAX_PERCENT", 85),
            command_timeout_seconds=_positive_int_env(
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
            archive_backup_state_file=state_directory / "chirpstack-archive-backup-state.json",
            archive_backup_max_age_seconds=_positive_float_env(
                "IHV_ARCHIVE_BACKUP_MAX_AGE_SECONDS", 129_600
            ),
            checksum_audit_state_file=state_directory / "checksum-audit-state.json",
            checksum_audit_max_age_seconds=_positive_float_env(
                "IHV_CHECKSUM_AUDIT_MAX_AGE_SECONDS", 864_000
            ),
            checksum_audit_run_max_age_seconds=_positive_float_env(
                "IHV_CHECKSUM_AUDIT_RUN_MAX_AGE_SECONDS", 259_200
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
            heartbeat_token=_required_text_env("IHV_ARCHIVE_HEARTBEAT_TOKEN"),
            heartbeat_timeout_seconds=_positive_int_env(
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


def _bounded_percent(name: str, default: int) -> int:
    """Read one percentage threshold from the environment, bounded to 1 through 100.

    Raises:
        ValueError: If the configured value falls outside that range.
    """

    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= 100:
        raise ValueError(f"{name} must be between 1 and 100")
    return value


def _post_heartbeat(
    config: WatchdogConfig,
    watchdog_id: str,
    result_name: str,
    checks: Sequence[_CheckResult],
) -> _CheckResult:
    """Publish one named heartbeat with its failed check names.

    The heartbeat is what proves the watchdog itself is alive, so it reports the run
    even when checks failed.

    Args:
        config: Watchdog endpoint and credential settings.
        checks: Results of every check this run performed.

    Returns:
        The result of the heartbeat publication itself.
    """

    observed_at = utc_now_iso()
    failed_checks = [check.name for check in checks if not check.ok]
    body = json.dumps(
        {
            "watchdogId": watchdog_id,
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

    _send_transition_with_json_details(
        AlertTransition(
            resource_type="chirpstack-archive-watchdog",
            resource_name=check.name,
            namespace="ihv-mac-studio",
            status="ok" if check.ok else "failing",
            reason=check.summary,
            exit_code="0" if check.ok else "1",
            state_file=str(config.alert_state_file),
        ),
        asdict(check),
    )


def _validate_alert_delivery() -> int:
    """Send the watchdog's isolated intentional failure/recovery pair."""

    result = send_check_delivery_validation_pair(
        resource_type="chirpstack-archive-watchdog",
        namespace="ihv-mac-studio",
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
    missing = k8s_failure_alert_smtp.missing_required_environment()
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
