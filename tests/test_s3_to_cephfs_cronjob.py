"""Tests for the S3-to-CephFS mirror CronJob manifest."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


MANIFEST = Path("storage/k8s/s3-to-cephfs-cronjob.yaml")


def _cronjob(name: str) -> dict[str, Any]:
    """Return one named CronJob from the storage manifest."""

    documents = yaml.safe_load_all(MANIFEST.read_text(encoding="utf-8"))
    return next(
        document
        for document in documents
        if document
        and document.get("kind") == "CronJob"
        and document["metadata"]["name"] == name
    )


def test_s3_to_cephfs_release_sidecar_deletes_successful_sync_lease() -> None:
    """A successful nightly sync must not leave a lease that blocks tomorrow's run."""

    manifest = MANIFEST.read_text(encoding="utf-8")

    assert 'print("Deleted lease after successful sync.")' in manifest
    assert "leaving lease to expire" not in manifest
    assert "lease_duration = 90000" in manifest


def test_s3_to_cephfs_ignores_finder_metadata_at_every_depth() -> None:
    """Finder metadata must never be mirrored into the canonical media volume."""

    manifest = MANIFEST.read_text(encoding="utf-8")

    for pattern in (".DS_Store", "**/.DS_Store", "._*", "**/._*"):
        assert f'--exclude "{pattern}"' in manifest


def test_cephfs_cronjobs_avoid_node_with_observed_startup_failures() -> None:
    """Keep both storage jobs off the node that stalled the health pod."""

    for name in ("ihv-s3-to-cephfs-nightly", "ihv-cephfs-free-space-health"):
        pod_spec = _cronjob(name)["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        assert pod_spec["affinity"]["nodeAffinity"][
            "preferredDuringSchedulingIgnoredDuringExecution"
        ] == [
            {
                "weight": 100,
                "preference": {
                    "matchExpressions": [
                        {
                            "key": "topology.kubernetes.io/region",
                            "operator": "In",
                            "values": ["us-west"],
                        }
                    ]
                },
            }
        ]
        assert pod_spec["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"
        ]["nodeSelectorTerms"][0]["matchExpressions"] == [
            {
                "key": "kubernetes.io/hostname",
                "operator": "NotIn",
                "values": ["pas.hart2.net.internet2.edu"],
            }
        ]
