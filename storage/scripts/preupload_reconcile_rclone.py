"""Own rclone transport policy for the backup pre-upload reconcile workflow."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import os
import subprocess

from storage.s3.s3_uri import is_s3_uri as _is_s3_uri
from storage.s3.s3_uri import parse_s3_uri as _parse_s3_uri


CommandRunner = Callable[[Sequence[str]], None]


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
    """Build environment defaults for rclone's ephemeral S3 backend.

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
    if _is_s3_uri(value):
        bucket, key = _parse_s3_uri(value, preserve_trailing_slash=True)
        return f":s3:{bucket}/{key}" if key else f":s3:{bucket}"
    return value


def rclone_s3_uri(bucket: str, key: str) -> str:
    """Build an ephemeral rclone S3 backend URI for a bucket key.

    Args:
        bucket: S3 bucket name.
        key: Object key, with or without surrounding slashes.

    Returns:
        An ephemeral ``:s3:`` URI.
    """

    return f":s3:{bucket}/{key.strip('/')}"


def is_remote_uri(uri: str) -> bool:
    """Classify an rclone remote URI.

    Args:
        uri: Local path or possible rclone remote value.

    Returns:
        ``True`` when the value uses an rclone remote URI scheme.
    """

    return uri.startswith(":") or ":" in uri.split("/", 1)[0]


def relative_key_under_prefix(source_key: str, s3_prefix: str) -> str | None:
    """Resolve an S3 source key below the configured upload prefix.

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


__all__ = [
    "CommandRunner",
    "is_remote_uri",
    "normalize_report_uri",
    "relative_key_under_prefix",
    "rclone_env",
    "rclone_s3_uri",
    "run_command",
]
