"""Define the configuration and the command contract of the Mac Studio archive watchdog.

The watchdog entry module and its check modules all read :class:`WatchdogConfig`, so it lives
here, below every module that uses it. :class:`CommandExecutor` is the seam between the
checks and the local commands that they run.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Protocol, Sequence

from common.config.environment import (
    positive_float_env as _positive_float_env,
    positive_int_env as _positive_int_env,
    required_text_env as _required_text_env,
)
from common.values.time_helpers import parse_aware_rfc3339_utc


DEFAULT_COMPOSE_DIRECTORY = "/Users/ihv/chirpstack-docker"
DEFAULT_QOS_CUTOFF = "2026-08-21T05:12:20Z"
# The Mac Studio trees that the Nextcloud client syncs. Only the external drive holds IHV.
DEFAULT_NEXTCLOUD_ROOTS = (
    "/Volumes/ihv-cenic-nvme/IHV-UPLOAD:"
    "/Volumes/ihv-studio-ext/IHV-UPLOAD:"
    "/Volumes/ihv-studio-ext/IHV"
)
DEFAULT_MEDIA_HOLD_ROOTS = (
    "/Volumes/ihv-cenic-nvme/IHV-UPLOAD-HOLD:/Volumes/ihv-studio-ext/IHV-UPLOAD-HOLD"
)
# The repository bundle that the deploy script syncs holds the tracked findings doc.
DEFAULT_MEDIA_SIDECAR_FINDINGS_FILE = (
    Path(__file__).resolve().parents[2] / "recovery/media-sidecar-findings.md"
)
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
        media_landing_state_file: Internal-disk state of the media-landing agent.
        media_landing_max_age_seconds: Maximum time since the last successful landing run.
        media_landing_walk_max_age_seconds: Maximum time since the stalest complete tree walk.
        media_landing_audit_grace_seconds: Time added to both landing limits while the weekly
            checksum audit runs.
        nextcloud_push_state_file: Internal-disk state of the one-way Nextcloud push agent.
        nextcloud_push_max_age_seconds: Maximum time since the last successful push run.
        nextcloud_push_sync_max_age_seconds: Maximum time since each share's last sync.
        nextcloud_push_run_max_age_seconds: Longest push run that may stand in for a recent
            success while its process lives.
        upload_bisync_state_file: Internal-disk state of the IHV-UPLOAD bisync and its hold
            guard.
        upload_bisync_max_age_seconds: Maximum time since the last finished bisync run.
        upload_bisync_restore_alert_seconds: How long a restore by the hold guard keeps the
            check failing.
        archive_parity_state_file: Internal-disk state of the weekly archive parity job.
        archive_parity_max_age_seconds: Maximum time since the last finished parity run.
        archive_parity_copy_alert_seconds: How long a copy of a lost capture keeps the check
            failing.
        archive_backup_state_file: Encrypted archive backup completion state path.
        archive_backup_max_age_seconds: Maximum age of the last verified backup.
        checksum_audit_state_file: Independent weekly checksum-audit state path.
        checksum_audit_max_age_seconds: Maximum time since its last run began.
        checksum_audit_run_max_age_seconds: Maximum active checksum-audit duration.
        nextcloud_roots: Nextcloud-synced media trees scanned for temporary chunks.
        nextcloud_temp_audit_state_file: Dedicated cached audit result on the internal disk.
        nextcloud_temp_audit_interval_seconds: Interval between full local chunk scans.
        nextcloud_temp_orphan_age_seconds: Age after which a chunk is considered orphaned.
        nextcloud_temp_audit_result_file: Last verdict of the Nextcloud audit agent.
        nextcloud_temp_audit_result_max_age_seconds: Maximum age of that verdict.
        media_sidecar_state_file: Sidecar findings from the last tree audit.
        media_sidecar_findings_file: Tracked doc of the sidecar findings we know about.
        media_trash_roots: Trash folders of our user that must hold no media.
        media_hold_roots: Hold folders that bisync, the reconciler, and the align script fill.
        media_hold_state_file: When the watchdog first saw each held file.
        media_hold_alert_seconds: How long a newly held file keeps the hold check failing.
        heartbeat_url: Authenticated external dead-man endpoint.
        heartbeat_token: Bearer token for the external heartbeat.
        heartbeat_timeout_seconds: External heartbeat request deadline.
        heartbeat_state_file: The failed samples in a row of each heartbeat post.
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
    media_landing_state_file: Path
    media_landing_max_age_seconds: float
    media_landing_walk_max_age_seconds: float
    media_landing_audit_grace_seconds: float
    nextcloud_push_state_file: Path
    nextcloud_push_max_age_seconds: float
    nextcloud_push_sync_max_age_seconds: float
    nextcloud_push_run_max_age_seconds: float
    upload_bisync_state_file: Path
    upload_bisync_max_age_seconds: float
    upload_bisync_restore_alert_seconds: float
    archive_parity_state_file: Path
    archive_parity_max_age_seconds: float
    archive_parity_copy_alert_seconds: float
    archive_backup_state_file: Path
    archive_backup_max_age_seconds: float
    checksum_audit_state_file: Path
    checksum_audit_max_age_seconds: float
    checksum_audit_run_max_age_seconds: float
    nextcloud_roots: tuple[Path, ...]
    nextcloud_temp_audit_state_file: Path
    nextcloud_temp_audit_interval_seconds: float
    nextcloud_temp_orphan_age_seconds: float
    nextcloud_temp_audit_result_file: Path
    nextcloud_temp_audit_result_max_age_seconds: float
    media_sidecar_state_file: Path
    media_sidecar_findings_file: Path
    media_trash_roots: tuple[Path, ...]
    media_hold_roots: tuple[Path, ...]
    media_hold_state_file: Path
    media_hold_alert_seconds: float
    heartbeat_url: str
    heartbeat_token: str
    heartbeat_timeout_seconds: int
    heartbeat_state_file: Path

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
            media_landing_state_file=state_directory / "media-landing-state.json",
            media_landing_max_age_seconds=_positive_float_env(
                "IHV_MEDIA_LANDING_MAX_AGE_SECONDS", 3_600
            ),
            media_landing_walk_max_age_seconds=_positive_float_env(
                "IHV_MEDIA_LANDING_WALK_MAX_AGE_SECONDS", 10_800
            ),
            media_landing_audit_grace_seconds=_positive_float_env(
                "IHV_MEDIA_LANDING_AUDIT_GRACE_SECONDS", 7_200
            ),
            nextcloud_push_state_file=state_directory / "nextcloud-push-state.json",
            nextcloud_push_max_age_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_PUSH_MAX_AGE_SECONDS", 3_600
            ),
            nextcloud_push_sync_max_age_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_PUSH_SYNC_MAX_AGE_SECONDS", 129_600
            ),
            nextcloud_push_run_max_age_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_PUSH_RUN_MAX_AGE_SECONDS", 43_200
            ),
            upload_bisync_state_file=state_directory / "upload-bisync-state.json",
            # The agent starts every 15 minutes but waits up to 12 hours for the media lock.
            upload_bisync_max_age_seconds=_positive_float_env(
                "IHV_UPLOAD_BISYNC_MAX_AGE_SECONDS", 86_400
            ),
            upload_bisync_restore_alert_seconds=_positive_float_env(
                "IHV_UPLOAD_BISYNC_RESTORE_ALERT_SECONDS", 21_600
            ),
            archive_parity_state_file=state_directory / "archive-parity-state.json",
            # The job runs weekly, and a run can wait hours for the media lock.
            archive_parity_max_age_seconds=_positive_float_env(
                "IHV_ARCHIVE_PARITY_MAX_AGE_SECONDS", 691_200
            ),
            archive_parity_copy_alert_seconds=_positive_float_env(
                "IHV_ARCHIVE_PARITY_COPY_ALERT_SECONDS", 86_400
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
            nextcloud_roots=_paths_env("IHV_NEXTCLOUD_ROOTS", DEFAULT_NEXTCLOUD_ROOTS),
            nextcloud_temp_audit_state_file=(state_directory / "nextcloud-temp-audit.json"),
            nextcloud_temp_audit_interval_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_TEMP_AUDIT_INTERVAL_SECONDS", 21_600
            ),
            nextcloud_temp_orphan_age_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_TEMP_ORPHAN_AGE_SECONDS", 86_400
            ),
            nextcloud_temp_audit_result_file=(
                state_directory / "nextcloud-temp-audit-result.json"
            ),
            # The agent runs every 5 minutes. A scan took up to 8 minutes in December 2026.
            nextcloud_temp_audit_result_max_age_seconds=_positive_float_env(
                "IHV_NEXTCLOUD_TEMP_AUDIT_RESULT_MAX_AGE_SECONDS", 3_600
            ),
            media_sidecar_state_file=state_directory / "media-sidecar-audit.json",
            media_sidecar_findings_file=Path(
                os.environ.get(
                    "IHV_MEDIA_SIDECAR_FINDINGS_FILE", str(DEFAULT_MEDIA_SIDECAR_FINDINGS_FILE)
                )
            ),
            media_trash_roots=_paths_env(
                "IHV_MEDIA_TRASH_ROOTS",
                f"{Path.home() / '.Trash'}:"
                f"/Volumes/ihv-cenic-nvme/.Trashes/{os.getuid()}:"
                f"/Volumes/ihv-studio-ext/.Trashes/{os.getuid()}",
            ),
            media_hold_roots=_paths_env("IHV_MEDIA_HOLD_ROOTS", DEFAULT_MEDIA_HOLD_ROOTS),
            media_hold_state_file=state_directory / "media-hold-audit.json",
            media_hold_alert_seconds=_positive_float_env(
                "IHV_MEDIA_HOLD_ALERT_SECONDS", 21_600
            ),
            heartbeat_url=os.environ.get(
                "IHV_ARCHIVE_HEARTBEAT_URL", DEFAULT_HEARTBEAT_URL
            ).strip(),
            heartbeat_token=_required_text_env("IHV_ARCHIVE_HEARTBEAT_TOKEN"),
            heartbeat_timeout_seconds=_positive_int_env(
                "IHV_ARCHIVE_HEARTBEAT_TIMEOUT_SECONDS", 15
            ),
            heartbeat_state_file=state_directory / "chirpstack-watchdog-heartbeats.json",
        )


def _paths_env(name: str, default: str) -> tuple[Path, ...]:
    """Read a colon-separated list of paths from the environment, skipping empty entries."""

    return tuple(Path(value) for value in os.environ.get(name, default).split(":") if value)


def _bounded_percent(name: str, default: int) -> int:
    """Read one percentage threshold from the environment, bounded to 1 through 100.

    Raises:
        ValueError: If the configured value falls outside that range.
    """

    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= 100:
        raise ValueError(f"{name} must be between 1 and 100")
    return value


class CommandExecutor(Protocol):
    """Provide the bounded command interface consumed by watchdog checks."""

    def run(self, command: Sequence[str]) -> str:
        """Run one command and return its standard output."""

        ...


__all__ = ["CommandExecutor", "WatchdogConfig"]
