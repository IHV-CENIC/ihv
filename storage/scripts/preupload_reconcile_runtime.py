"""Shared command, path, and rclone helpers for the pre-upload reconcile workflow.

The backup Mac uses these helpers for local quarantine moves and for the ephemeral rclone S3
backend used to fetch Dagster reports. Keeping those mechanics separate from report
interpretation keeps the CLI and report-action modules focused on orchestration and policy.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import filecmp
from pathlib import Path
import os
import subprocess


CommandRunner = Callable[[Sequence[str]], None]


@dataclass(frozen=True)
class MoveResult:
    """One local reconcile action written to the audit report.

    Attributes:
        action: Audit status such as ``moved``, ``duplicate_removed``, ``dry_run``, or
            ``missing``.
        source: Local source path.
        destination: Local destination or quarantine path.
        reason: Operator-facing explanation for the action.
    """

    action: str
    source: str
    destination: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-serializable audit row."""

        return {
            "action": self.action,
            "source": self.source,
            "destination": self.destination,
            "reason": self.reason,
        }


def move_local_path(
    source: Path,
    destination: Path,
    *,
    dry_run: bool,
    rclone_bin: str,
    runner: CommandRunner,
    reason: str,
) -> MoveResult:
    """Move one local path with rclone, or record why it could not be moved.

    Args:
        source: Local file or directory to move.
        destination: Target path for the move.
        dry_run: Whether rclone should plan the move without changing local files.
        rclone_bin: Executable used to run the rclone command.
        runner: Callable that executes one assembled command.
        reason: Operator-facing reason recorded with the move result.

    Returns:
        A move result containing ``missing``, ``dry_run``, or ``moved`` status.
    """

    if not source.exists():
        return MoveResult("missing", str(source), str(destination), reason)
    if not dry_run:
        destination.parent.mkdir(parents=True, exist_ok=True)
    command = [rclone_bin, "moveto", str(source), str(destination)]
    if dry_run:
        command.append("--dry-run")
    runner(command)
    return MoveResult("dry_run" if dry_run else "moved", str(source), str(destination), reason)


def remove_local_duplicate(
    source: Path,
    destination: Path,
    *,
    dry_run: bool,
    reason: str,
) -> MoveResult:
    """Remove a local duplicate after the canonical destination is verified identical."""

    if not source.exists():
        return MoveResult("missing", str(source), str(destination), reason)
    if dry_run:
        return MoveResult("dry_run_duplicate", str(source), str(destination), reason)
    source.unlink()
    return MoveResult("duplicate_removed", str(source), str(destination), reason)


def same_file_contents(left: Path, right: Path) -> bool:
    """Return whether two existing regular files have identical bytes."""

    try:
        if (
            not left.is_file()
            or not right.is_file()
            or left.stat().st_size != right.stat().st_size
        ):
            return False
        return filecmp.cmp(left, right, shallow=False)
    except OSError:
        return False


def run_command(command: Sequence[str]) -> None:
    """Run a subprocess with the inherited environment and rclone S3 defaults.

    Args:
        command: Complete command and argument sequence.

    Raises:
        RuntimeError: If the subprocess exits with a non-zero status.
    """

    env = rclone_env(os.environ)
    result = subprocess.run(command, check=False, text=True, env=env)
    if result.returncode != 0:
        raise RuntimeError(f"command failed with exit {result.returncode}: {command}")


def rclone_env(base: Mapping[str, str]) -> dict[str, str]:
    """Return environment defaults for rclone's ephemeral S3 backend.

    Args:
        base: Environment values to copy before applying missing rclone defaults.

    Returns:
        A copied environment containing Ceph provider, environment-auth, endpoint settings, and
        Ceph-compatible response-integrity behavior.
    """

    env = dict(base)
    env.setdefault("RCLONE_S3_PROVIDER", "Ceph")
    env.setdefault("RCLONE_S3_ENV_AUTH", "true")
    if env["RCLONE_S3_PROVIDER"].lower() == "ceph":
        # Ceph RGW does not return an AWS SDK-supported response checksum. Disabling the
        # AWS-specific protection avoids misleading successful-read warnings; operators can
        # still explicitly set this variable when their endpoint supports it.
        env.setdefault("RCLONE_S3_USE_DATA_INTEGRITY_PROTECTIONS", "false")
    endpoint = env.get("S3_ENDPOINT_URL")
    if endpoint:
        env.setdefault("RCLONE_S3_ENDPOINT", endpoint)
    return env


def normalize_report_uri(uri: str) -> str:
    """Normalize ``s3://`` report URIs to rclone's ephemeral ``:s3:`` syntax.

    Args:
        uri: Local path, rclone URI, or ``s3://`` URI.

    Returns:
        The URI form expected by the report fetch command.
    """

    value = uri.strip()
    if value.startswith("s3://"):
        bucket_and_key = value.removeprefix("s3://")
        return f":s3:{bucket_and_key}"
    return value


def rclone_s3_uri(bucket: str, key: str) -> str:
    """Return an rclone S3 backend URI for a bucket key.

    Args:
        bucket: S3 bucket name.
        key: Object key, with or without surrounding slashes.

    Returns:
        An ephemeral ``:s3:`` URI.
    """

    return f":s3:{bucket}/{key.strip('/')}"


def is_remote_uri(uri: str) -> bool:
    """Return whether a value uses an rclone remote URI scheme."""

    return uri.startswith(":") or ":" in uri.split("/", 1)[0]


def relative_key_under_prefix(source_key: str, s3_prefix: str) -> str | None:
    """Return an S3 source key relative to the upload-root prefix.

    Args:
        source_key: Full S3 object key from a sorting report.
        s3_prefix: Upload-root prefix that must contain the key.

    Returns:
        The key below ``s3_prefix``, or ``None`` when the key is outside that prefix.
    """

    clean_prefix = s3_prefix.strip("/")
    clean_key = source_key.strip("/")
    if clean_prefix:
        prefix = f"{clean_prefix}/"
        if not clean_key.startswith(prefix):
            return None
        return clean_key[len(prefix) :]
    return clean_key


def unique_path(path: Path) -> Path:
    """Return a non-existing path by adding a numeric conflict suffix when needed.

    Args:
        path: Preferred destination path.

    Returns:
        ``path`` when unused, otherwise the first available ``.conflict-NNN`` sibling.

    Raises:
        RuntimeError: If no conflict suffix is available within the bounded search.
    """

    if not path.exists():
        return path
    for index in range(1, 10_000):
        candidate = path.with_name(f"{path.name}.conflict-{index:03d}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"could not allocate unique quarantine path for {path}")


def prune_empty_directories(root: Path) -> None:
    """Remove empty directories below a local reconcile root.

    Args:
        root: Directory tree to prune after local moves.
    """

    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        try:
            path.rmdir()
        except OSError:
            pass


__all__ = [
    "CommandRunner",
    "MoveResult",
    "is_remote_uri",
    "move_local_path",
    "remove_local_duplicate",
    "normalize_report_uri",
    "prune_empty_directories",
    "relative_key_under_prefix",
    "rclone_env",
    "rclone_s3_uri",
    "run_command",
    "same_file_contents",
    "unique_path",
]
