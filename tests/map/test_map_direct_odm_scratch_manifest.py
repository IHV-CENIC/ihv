"""Contract coverage for the direct-ODM CephFS workspace handoff."""

from __future__ import annotations

from pathlib import Path

import yaml

from ingestion.odm.direct_odm_batch_job_support import DIRECT_ODM_SCRATCH_CLAIM
from ingestion.odm.direct_odm_batch_transfer_jobs import build_direct_odm_transfer_job
from ingestion.odm.direct_odm_local_job import build_local_odm_job
from ingestion.odm.direct_odm_metadata_job import build_odm_metadata_job
from tests.support.k8s_manifest_support import pod_spec_of


def test_direct_odm_scratch_is_shared_cephfs_with_a_multi_job_quota() -> None:
    """The high-resource processor and low-resource uploader need the same workspace."""

    manifest = Path("map/k8s/direct-odm-scratch.yaml").read_text(encoding="utf-8")

    assert "name: map-direct-odm-scratch" in manifest
    assert "namespace: ihv-cenic" in manifest
    assert "- ReadWriteMany" in manifest
    assert "storageClassName: rook-cephfs-pacific" in manifest
    assert "storage: 4Ti" in manifest


def test_new_direct_odm_jobs_share_the_qualified_west_workspace() -> None:
    """Download, metadata and local diagnostics must use the qualified West claim."""
    assert DIRECT_ODM_SCRATCH_CLAIM == "map-direct-odm-scratch-west-v1"
    manifest = yaml.safe_load(Path("map/k8s/direct-odm-scratch-west-v1.yaml").read_text())
    assert manifest["metadata"]["name"] == DIRECT_ODM_SCRATCH_CLAIM
    assert manifest["metadata"]["namespace"] == "ihv-cenic"
    assert manifest["spec"] == {
        "accessModes": ["ReadWriteMany"],
        "storageClassName": "rook-cephfs",
        "resources": {"requests": {"storage": "4Ti"}},
    }
    entry = {
        "dataset_id": "west-scratch-control",
        "set_prefix": "IHV/SORTED/example",
        "asset_class": "drone_rgb_image",
        "file_count": 2,
        "total_size": 2048,
        "workspace_mode": "node_local",
        "source_image_scope": "root_native_only",
    }
    jobs = [
        build_direct_odm_transfer_job(entry, stage="source-download", batch_id="control"),
        build_odm_metadata_job(entry, batch_id="control"),
        build_local_odm_job(entry, batch_id="control", require_metadata=True),
    ]
    for job in jobs:
        claims = [
            volume["persistentVolumeClaim"]["claimName"]
            for volume in pod_spec_of(job)["volumes"]
            if "persistentVolumeClaim" in volume
        ]
        assert claims and set(claims) == {manifest["metadata"]["name"]}
