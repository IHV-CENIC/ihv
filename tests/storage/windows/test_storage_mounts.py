"""Behavior coverage for the maintained Windows PowerShell mount helpers."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

import pytest
from tests.support.shell_script_test_support import write_executable


def _fake_rclone(tmp_path: Path, *, mount_exit: int = 0) -> Path:
    """Write a fake rclone that records its arguments and exits with the given code."""

    executable = tmp_path / "rclone"
    write_executable(
        executable,
        "#!/bin/sh\n"
        'if [ "$1" = obscure ]; then printf obscured; exit 0; fi\n'
        'printf "%s\\n" "$@" >"$RCLONE_ARGS_PATH"\n'
        f"exit {mount_exit}\n",
    )
    return executable


@pytest.mark.parametrize(
    ("script_name", "environment", "expected_remote"),
    [
        (
            "mount_s3_bucket.ps1",
            {"AWS_ACCESS_KEY_ID": "test-access", "AWS_SECRET_ACCESS_KEY": "test-secret"},
            "ihv-s3:ihv-cenic",
        ),
        (
            "mount_cephfs_pvc.ps1",
            {"WEBDAV_USER": "test-user", "WEBDAV_PASS": "test-pass"},
            "ihv-cephfs:",
        ),
    ],
)
def test_windows_mount_helpers_build_foreground_rclone_command(
    tmp_path: Path,
    script_name: str,
    environment: dict[str, str],
    expected_remote: str,
) -> None:
    """Exercise both scripts through PowerShell without contacting storage."""

    pwsh = shutil.which("pwsh")
    assert pwsh is not None, "make all requires PowerShell 7"
    args_path = tmp_path / "rclone-args.txt"
    process_environment = {
        **os.environ,
        **environment,
        "LOCALAPPDATA": str(tmp_path / "local-app-data"),
        "RCLONE_ARGS_PATH": str(args_path),
    }
    result = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-NonInteractive",
            "-File",
            f"storage/windows/{script_name}",
            "-Rclone",
            str(_fake_rclone(tmp_path)),
        ],
        check=True,
        capture_output=True,
        encoding="utf-8",
        env=process_environment,
    )

    rclone_args = args_path.read_text(encoding="utf-8").splitlines()
    assert rclone_args[:3] == ["mount", expected_remote, "S:" if "s3" in script_name else "Z:"]
    assert "--vfs-cache-mode" in rclone_args
    assert "Leave this PowerShell window open" in result.stdout
    assert all(secret not in result.stdout for secret in environment.values())


def test_windows_mount_helper_propagates_rclone_failure(tmp_path: Path) -> None:
    """Do not report a successful mount after the foreground rclone process fails."""

    pwsh = shutil.which("pwsh")
    assert pwsh is not None, "make all requires PowerShell 7"
    result = subprocess.run(
        [
            pwsh,
            "-NoProfile",
            "-NonInteractive",
            "-File",
            "storage/windows/mount_s3_bucket.ps1",
            "-Rclone",
            str(_fake_rclone(tmp_path, mount_exit=9)),
        ],
        check=False,
        capture_output=True,
        encoding="utf-8",
        env={
            **os.environ,
            "AWS_ACCESS_KEY_ID": "test-access",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "LOCALAPPDATA": str(tmp_path / "local-app-data"),
            "RCLONE_ARGS_PATH": str(tmp_path / "rclone-args.txt"),
        },
    )

    assert result.returncode != 0
    assert "rclone mount exited with status 9" in result.stderr
