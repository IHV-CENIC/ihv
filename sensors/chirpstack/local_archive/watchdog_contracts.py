"""Define shared contracts for Mac Studio archive watchdog checks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence


@dataclass(frozen=True)
class CheckResult:
    """Represent one stable watchdog check and its current health.

    Attributes:
        name: Stable transition-alert identity for the check.
        ok: Whether the current observation satisfies its contract.
        summary: Credential-free human-readable observation summary.
        details: Structured credential-free evidence for diagnostics.
    """

    name: str
    ok: bool
    summary: str
    details: Mapping[str, Any]


class WatchdogCheckConfig(Protocol):
    """Provide the configuration fields consumed by watchdog checks."""

    @property
    def compose_directory(self) -> Path:
        """Return the local Compose project directory."""

        ...

    @property
    def compose_files(self) -> tuple[Path, ...]:
        """Return the ordered Compose project files."""

        ...

    @property
    def qos_cutoff(self) -> str:
        """Return the timezone-qualified durable QoS cutoff."""

        ...

    @property
    def receipt_max_age_seconds(self) -> float:
        """Return the receipt freshness limit."""

        ...

    @property
    def backlog_max_age_seconds(self) -> float:
        """Return the oldest outstanding-delivery limit."""

        ...

    @property
    def backlog_max_count(self) -> int:
        """Return the outstanding-delivery count limit."""

        ...

    @property
    def disk_max_percent(self) -> int:
        """Return the disk utilization alert threshold."""

        ...

    @property
    def observation_state_file(self) -> Path:
        """Return the restart-observation state path."""

        ...

    @property
    def nightly_upload_state_file(self) -> Path:
        """Return the internal-disk nightly-upload stage state path."""

        ...

    @property
    def nightly_upload_reconcile_max_age_seconds(self) -> float:
        """Return the alert deadline for active pre-upload reconciliation."""

        ...

    @property
    def nightly_upload_max_age_seconds(self) -> float:
        """Return the alert deadline for every other active upload stage."""

        ...

    @property
    def archive_backup_state_file(self) -> Path:
        """Return the encrypted archive backup state path."""

        ...

    @property
    def archive_backup_max_age_seconds(self) -> float:
        """Return the deadline since the last verified archive backup."""

        ...

    @property
    def checksum_audit_state_file(self) -> Path:
        """Return the separate weekly checksum-audit state path."""

        ...

    @property
    def checksum_audit_max_age_seconds(self) -> float:
        """Return the deadline since the last checksum-audit run began."""

        ...

    @property
    def checksum_audit_run_max_age_seconds(self) -> float:
        """Return the deadline for an active checksum-audit process."""

        ...

    @property
    def nextcloud_unsorted_root(self) -> Path:
        """Return the Nextcloud-backed unsorted tree audited for temporary chunks."""

        ...

    @property
    def nextcloud_temp_audit_state_file(self) -> Path:
        """Return the dedicated Nextcloud temporary-file audit state path."""

        ...

    @property
    def nextcloud_temp_audit_interval_seconds(self) -> float:
        """Return the interval between full local temporary-file scans."""

        ...

    @property
    def nextcloud_temp_orphan_age_seconds(self) -> float:
        """Return the age after which a Nextcloud chunk is considered orphaned."""

        ...


class CommandExecutor(Protocol):
    """Provide the bounded command interface consumed by watchdog checks."""

    def run(self, command: Sequence[str]) -> str:
        """Run one command and return its standard output."""

        ...


__all__ = ["CheckResult", "CommandExecutor", "WatchdogCheckConfig"]
