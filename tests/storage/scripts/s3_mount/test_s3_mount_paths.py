"""Regression tests for shared local S3 mount path defaults."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


REPO_ROOT = Path(__file__).resolve().parents[4]
S3_MOUNT_PATHS = REPO_ROOT / "storage" / "scripts" / "s3_mount" / "s3_mount_paths.sh"


def run_mount_path_helper(
    tmp_path: Path,
    *,
    ostype: str,
    bucket: str,
) -> subprocess.CompletedProcess[str]:
    """Run the mount-path helper as the Makefile and shell wrappers do."""
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(tmp_path),
            "OSTYPE": ostype,
            "S3_BUCKET": bucket,
        }
    )
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", str(S3_MOUNT_PATHS)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_macos_s3_mount_default_is_stable_volume_name(tmp_path: Path) -> None:
    """Keep the Finder-visible macOS S3 mount path independent from the bucket name."""
    proc = run_mount_path_helper(tmp_path, ostype="darwin22.0.0", bucket="ihv-cenic")

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "/Volumes/ihv-s3"


def test_linux_s3_mount_default_remains_bucket_scoped(tmp_path: Path) -> None:
    """Keep non-macOS local S3 mounts under the per-user bucket directory."""
    proc = run_mount_path_helper(tmp_path, ostype="linux-gnu", bucket="ihv-cenic")

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == str(tmp_path / "mnt" / "ihv-cenic")
