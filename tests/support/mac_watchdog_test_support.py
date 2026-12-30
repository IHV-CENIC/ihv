"""Shared fixtures for the split ChirpStack archive watchdog suites."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from storage.scripts.mac_watchdog import watchdog_contracts

__all__ = ["StaticRunner", "watchdog_config"]


def watchdog_config(tmp_path: Path) -> watchdog_contracts.WatchdogConfig:
    """Build the watchdog configuration every focused watchdog test starts from.

    Every path lives under the supplied temporary directory, so a test can write
    state files without touching the real Mac Studio deployment.

    Args:
        tmp_path: Temporary directory that owns the state and audit files.

    Returns:
        One complete watchdog configuration with the deployed threshold values.
    """

    return watchdog_contracts.WatchdogConfig(
        compose_directory=tmp_path,
        compose_files=(tmp_path / "docker-compose.yml",),
        qos_cutoff="2026-08-21T05:12:20Z",
        receipt_max_age_seconds=180,
        backlog_max_age_seconds=300,
        backlog_max_count=300,
        disk_max_percent=85,
        command_timeout_seconds=15,
        observation_state_file=tmp_path / "observations.json",
        alert_state_file=tmp_path / "alerts.json",
        nightly_upload_state_file=tmp_path / "nightly-upload-state.json",
        nightly_upload_reconcile_max_age_seconds=900,
        nightly_upload_max_age_seconds=129_600,
        media_landing_state_file=tmp_path / "media-landing-state.json",
        media_landing_max_age_seconds=3_600,
        media_landing_walk_max_age_seconds=10_800,
        media_landing_audit_grace_seconds=7_200,
        nextcloud_push_state_file=tmp_path / "nextcloud-push-state.json",
        nextcloud_push_max_age_seconds=3_600,
        nextcloud_push_sync_max_age_seconds=129_600,
        nextcloud_push_run_max_age_seconds=43_200,
        upload_bisync_state_file=tmp_path / "upload-bisync-state.json",
        upload_bisync_max_age_seconds=86_400,
        upload_bisync_restore_alert_seconds=21_600,
        archive_parity_state_file=tmp_path / "archive-parity-state.json",
        archive_parity_max_age_seconds=691_200,
        archive_parity_copy_alert_seconds=86_400,
        archive_backup_state_file=tmp_path / "chirpstack-archive-backup-state.json",
        archive_backup_max_age_seconds=129_600,
        checksum_audit_state_file=tmp_path / "checksum-audit-state.json",
        checksum_audit_max_age_seconds=864_000,
        checksum_audit_run_max_age_seconds=259_200,
        nextcloud_roots=(tmp_path / "_unsorted",),
        nextcloud_temp_audit_state_file=tmp_path / "nextcloud-temp-audit.json",
        nextcloud_temp_audit_interval_seconds=21_600,
        nextcloud_temp_orphan_age_seconds=86_400,
        nextcloud_temp_audit_result_file=tmp_path / "nextcloud-temp-audit-result.json",
        nextcloud_temp_audit_result_max_age_seconds=3_600,
        media_sidecar_state_file=tmp_path / "media-sidecar-audit.json",
        media_sidecar_findings_file=tmp_path / "media-sidecar-findings.md",
        media_trash_roots=(tmp_path / "Trash",),
        media_hold_roots=(tmp_path / "IHV-UPLOAD-HOLD",),
        media_hold_state_file=tmp_path / "media-hold-audit.json",
        media_hold_alert_seconds=21_600,
        heartbeat_url="https://heartbeat.example.test/watchdog",
        heartbeat_token="heartbeat-secret",
        heartbeat_timeout_seconds=15,
        heartbeat_state_file=tmp_path / "heartbeats.json",
    )


class StaticRunner:
    """Return one fixed command output and keep every command for assertions.

    Attributes:
        output: Text returned for each command.
        commands: Each command received, in call order.
    """

    def __init__(self, output: str) -> None:
        """Store the fixed output and start an empty command log."""
        self.output = output
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str]) -> str:
        """Record one command and return the fixed output.

        Args:
            command: Command and arguments the check wants to run.

        Returns:
            The configured output text.
        """

        self.commands.append(list(command))
        return self.output
