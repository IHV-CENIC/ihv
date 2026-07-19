"""Regression tests for the canonical Makefile S3 commands."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
TEST_MOUNT_POINT = "/tmp/ihv-makefile-s3-target-test"


def run_make(*targets: str) -> subprocess.CompletedProcess[str]:
    """Run one Makefile target as a dry run with a harmless mount point."""
    environment = os.environ | {"S3_MOUNT_POINT": TEST_MOUNT_POINT}
    return subprocess.run(
        ["make", "--no-print-directory", "--dry-run", *targets],
        cwd=REPOSITORY_ROOT,
        env=environment,
        check=False,
        text=True,
        capture_output=True,
    )


def test_canonical_s3_targets_run_the_direct_scripts() -> None:
    """Keep the mount and unmount commands routed directly to their script owners."""
    mount = run_make("s3-mount")
    unmount = run_make("s3-unmount")

    assert mount.returncode == 0, mount.stderr
    assert "./storage/scripts/mount_s3_local.sh" in mount.stdout
    assert f"--mount-point {TEST_MOUNT_POINT}" in mount.stdout
    assert unmount.returncode == 0, unmount.stderr
    assert "./storage/scripts/unmount_s3_local.sh" in unmount.stdout
    assert TEST_MOUNT_POINT in unmount.stdout


def test_removed_s3_compatibility_targets_stay_absent() -> None:
    """Prevent the retired forwarding aliases from becoming public targets again."""
    for target in ("s3", "s3 mount", "s3 unmount"):
        result = run_make(target)
        assert result.returncode != 0
        assert "No rule to make target" in result.stderr
        assert target in result.stderr
