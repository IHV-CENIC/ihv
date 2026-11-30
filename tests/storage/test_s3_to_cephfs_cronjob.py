"""Tests for the S3-to-CephFS mirror CronJob manifest."""

from __future__ import annotations

import os
import subprocess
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


def test_mirror_failure_runtime_includes_audited_smtp_configuration() -> None:
    """Use the native mirror image and the existing authenticated delivery archive."""
    spec = _cronjob("ihv-s3-to-cephfs-nightly")["spec"]["jobTemplate"]["spec"]["template"][
        "spec"
    ]
    sync = next(container for container in spec["containers"] if container["name"] == "sync")
    assert sync["image"].startswith(
        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-s3-mirror@sha256:"
    )
    environment = {item["name"]: item for item in sync["env"]}
    assert environment["FAILURE_ALERT_NOTIFICATIONS_ENABLED"]["value"] == "1"
    assert environment["FAILURE_ALERT_AUDIT_URL"]["value"] == (
        "http://ihv-alert-audit.ihv-cenic.svc:8080/chirpstack-integration?event=alert_delivery"
    )
    assert environment["FAILURE_ALERT_AUDIT_TOKEN"]["valueFrom"]["secretKeyRef"] == {
        "name": "map-sensor-ingestion-runtime",
        "key": "SENSOR_INGESTION_TOKEN",
    }


def test_cephfs_cronjobs_keep_scoped_exclusions_and_west_preference() -> None:
    """Keep the nightly mirror and free-space check on their separate hold lists."""

    excluded_hosts = {
        "ihv-s3-to-cephfs-nightly": [
            ["pas.hart2.net.internet2.edu", "nautilus-ext-gpu01.fullerton.edu"],
        ],
        "ihv-cephfs-free-space-health": [
            ["pas.hart2.net.internet2.edu"],
            ["prp-gpu-2.t2.ucsd.edu"],
        ],
    }
    for name, host_groups in excluded_hosts.items():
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
        ]["nodeSelectorTerms"] == [
            {
                "matchExpressions": [
                    {
                        "key": "kubernetes.io/hostname",
                        "operator": "NotIn",
                        "values": hosts,
                    }
                    for hosts in host_groups
                ]
            }
        ]


def test_media_refresh_reports_sorted_failure_to_lease_sidecar(tmp_path: Path) -> None:
    """A sorted-copy failure must keep the complete mirror from reporting success."""
    sync = _cronjob("ihv-s3-to-cephfs-nightly")["spec"]["jobTemplate"]["spec"]["template"][
        "spec"
    ]["containers"][0]
    status_dir = tmp_path / "lease-status"
    script = sync["args"][0].replace("/lease-status", str(status_dir))
    script = script.replace("/tmp/rclone.conf", str(tmp_path / "rclone.conf"))
    binary = tmp_path / "rclone"
    binary.write_text(
        "#!/bin/sh\n"
        'printf "%s|%s|%s\\n" "$1" "$2" "$3" >> "$CALL_LOG"\n'
        'if [ "$1" = copy ]; then exit 7; fi\n'
    )
    binary.chmod(0o755)
    log = tmp_path / "calls.txt"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "CALL_LOG": str(log),
        "S3_BUCKET": "ihv-cenic",
        "S3_PREFIX": "IHV_UPLOAD",
        "S3_ENDPOINT_URL": "http://example.invalid",
        "AWS_ACCESS_KEY_ID": "test-key",
        "AWS_SECRET_ACCESS_KEY": "test-secret",
    }
    result = subprocess.run(["sh", "-c", script], env=env, capture_output=True, text=True)
    assert result.returncode == 7
    assert "Sync complete." not in result.stdout
    assert log.read_text().splitlines() == [
        "sync|s3src:ihv-cenic/IHV_UPLOAD/|/data/IHV_UPLOAD/",
        "copy|s3src:ihv-cenic/IHV/SORTED/|/data/IHV/SORTED/",
    ]
    assert (status_dir / "exit-code").read_text() == "7\n"
    assert (status_dir / "done").exists()
