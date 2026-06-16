"""Tests for the S3-to-CephFS mirror CronJob manifest."""

from __future__ import annotations

from pathlib import Path


MANIFEST = Path("storage/k8s/s3-to-cephfs-cronjob.yaml")


def test_s3_to_cephfs_release_sidecar_deletes_successful_sync_lease() -> None:
    """A successful nightly sync must not leave a lease that blocks tomorrow's run."""

    manifest = MANIFEST.read_text(encoding="utf-8")

    assert 'print("Deleted lease after successful sync.")' in manifest
    assert "leaving lease to expire" not in manifest
    assert "lease_duration = 90000" in manifest
