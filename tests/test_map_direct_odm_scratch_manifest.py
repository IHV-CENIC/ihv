"""Contract coverage for the direct-ODM CephFS workspace handoff."""

from __future__ import annotations

from pathlib import Path


def test_direct_odm_scratch_is_shared_cephfs_with_a_multi_job_quota() -> None:
    """The high-resource processor and low-resource uploader need the same workspace."""

    manifest = Path("map/k8s/direct-odm-scratch.yaml").read_text(encoding="utf-8")

    assert "name: map-direct-odm-scratch" in manifest
    assert "namespace: ihv-cenic" in manifest
    assert "- ReadWriteMany" in manifest
    assert "storageClassName: rook-cephfs-pacific" in manifest
    assert "storage: 2Ti" in manifest
