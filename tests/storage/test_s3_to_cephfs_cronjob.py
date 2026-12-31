"""Tests for the S3-to-CephFS mirror CronJob manifest."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from k8s.nodes.cluster_node_exclusions import MANIFEST as NODE_MANIFEST
from k8s.nodes.cluster_node_exclusions import load_manifest
from tests.support.k8s_manifest_support import (
    NORTH_AMERICA_EXPRESSION,
    manifest_resource,
    pod_spec_of,
)
from tests.support.shell_script_test_support import write_executable


MANIFEST = Path("storage/k8s/s3-to-cephfs-cronjob.yaml")


def _cronjob(name: str) -> dict[str, Any]:
    """Return one named CronJob from the storage manifest."""

    return manifest_resource(MANIFEST, "CronJob", name)


def test_s3_to_cephfs_ignores_finder_metadata_at_every_depth() -> None:
    """Finder metadata must never be mirrored into the canonical media volume."""

    manifest = MANIFEST.read_text(encoding="utf-8")

    for pattern in (".DS_Store", "**/.DS_Store", "._*", "**/._*"):
        assert f'--exclude "{pattern}"' in manifest


def test_mirror_failure_runtime_includes_audited_smtp_configuration() -> None:
    """Use the native mirror image and the existing authenticated delivery archive."""
    spec = pod_spec_of(_cronjob("ihv-s3-to-cephfs-nightly"))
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

    profiles = load_manifest(NODE_MANIFEST)["profiles"]
    excluded_profiles = {
        "ihv-s3-to-cephfs-nightly": ["s3-cephfs-mirror"],
        "ihv-cephfs-free-space-health": ["internet2-hartford", "cvat-tls-cephfs-health"],
    }
    for name, profile_names in excluded_profiles.items():
        pod_spec = pod_spec_of(_cronjob(name))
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
                    NORTH_AMERICA_EXPRESSION,
                    *(
                        {
                            "key": "kubernetes.io/hostname",
                            "operator": "NotIn",
                            "values": profiles[profile],
                        }
                        for profile in profile_names
                    ),
                ]
            }
        ]


def test_media_refresh_reports_sorted_failure_to_lease_sidecar(tmp_path: Path) -> None:
    """A sorted-copy failure must keep the complete mirror from reporting success."""
    sync = pod_spec_of(_cronjob("ihv-s3-to-cephfs-nightly"))["containers"][0]
    status_dir = tmp_path / "lease-status"
    script = sync["args"][0].replace("/lease-status", str(status_dir))
    script = script.replace("/tmp/rclone.conf", str(tmp_path / "rclone.conf"))
    binary = tmp_path / "rclone"
    write_executable(
        binary,
        "#!/bin/sh\n"
        'printf "%s|%s|%s\\n" "$1" "$2" "$3" >> "$CALL_LOG"\n'
        'if [ "$1" = copy ]; then exit 7; fi\n',
    )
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


@pytest.mark.parametrize(
    ("weekday", "compare", "checkers"),
    [("3", ["--size-only"], "32"), ("7", [], "8")],
    ids=["weeknight-sizes", "sunday-sizes-and-times"],
)
def test_media_refresh_compares_times_only_on_sunday(
    tmp_path: Path, weekday: str, compare: list[str], checkers: str
) -> None:
    """Compare sizes each night, and sizes and times with the old load each Sunday."""
    sync = pod_spec_of(_cronjob("ihv-s3-to-cephfs-nightly"))["containers"][0]
    script = sync["args"][0].replace("/lease-status", str(tmp_path / "lease-status"))
    script = script.replace("/tmp/rclone.conf", str(tmp_path / "rclone.conf"))
    write_executable(tmp_path / "date", f'#!/bin/sh\necho "{weekday}"\n')
    write_executable(tmp_path / "rclone", '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALL_LOG"\n')
    log = tmp_path / "calls.txt"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "CALL_LOG": str(log),
        "S3_ENDPOINT_URL": "http://example.invalid",
        "AWS_ACCESS_KEY_ID": "test-key",
        "AWS_SECRET_ACCESS_KEY": "test-secret",
    }
    result = subprocess.run(["sh", "-c", script], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    calls = [line.split() for line in log.read_text().splitlines()]
    assert [call[:3] for call in calls] == [
        ["sync", "s3src:ihv-cenic/IHV_UPLOAD/", "/data/IHV_UPLOAD/"],
        ["copy", "s3src:ihv-cenic/IHV/SORTED/", "/data/IHV/SORTED/"],
    ]
    for call in calls:
        assert [word for word in call if word == "--size-only"] == compare
        assert call[call.index("--checkers") + 1] == checkers


def _free_space_check(checks: str) -> subprocess.CompletedProcess[str]:
    """Run the free-space CronJob's own check script with ``PVC_FREE_SPACE_CHECKS``."""

    (container,) = pod_spec_of(_cronjob("ihv-cephfs-free-space-health"))["containers"]
    return subprocess.run(
        ["python3", "-c", container["args"][0]],
        env={**os.environ, "PVC_FREE_SPACE_CHECKS": checks},
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_free_space_check_reports_each_claim_and_fails_on_a_low_one(tmp_path: Path) -> None:
    """Each listed claim gets a line, and one claim below its limit fails the whole check."""

    data, dagster = tmp_path / "data", tmp_path / "dagster"
    data.mkdir()
    dagster.mkdir()
    available = os.statvfs(tmp_path).f_bavail * os.statvfs(tmp_path).f_frsize

    passed = _free_space_check(
        f"ihv-data-cephfs-west-v1 {data} 1\nmap-dagster-data-west-v1 {dagster} 1\n"
    )
    failed = _free_space_check(
        f"ihv-data-cephfs-west-v1 {data} 1\n"
        f"map-dagster-data-west-v1 {dagster} {available * 2}\n"
    )

    assert passed.returncode == 0, passed.stderr
    assert "ihv-data-cephfs-west-v1 capacity:" in passed.stdout
    assert "map-dagster-data-west-v1 capacity:" in passed.stdout
    assert failed.returncode == 1
    assert "ihv-data-cephfs-west-v1 capacity:" in failed.stdout
    assert "PVC free-space alert: map-dagster-data-west-v1 has only" in failed.stderr
    assert "ihv-data-cephfs-west-v1 has only" not in failed.stderr


def test_free_space_check_mounts_each_listed_claim_read_only() -> None:
    """The Dagster West claim is checked hourly with the data claim, each at its own limit."""

    pod = pod_spec_of(_cronjob("ihv-cephfs-free-space-health"))
    (container,) = pod["containers"]
    env = {item["name"]: item.get("value") for item in container["env"]}
    checks = [line.split() for line in env["PVC_FREE_SPACE_CHECKS"].splitlines() if line]
    mounts = {mount["mountPath"]: mount for mount in container["volumeMounts"]}
    claims = {
        volume["name"]: volume["persistentVolumeClaim"]["claimName"]
        for volume in pod["volumes"]
    }

    assert [check[0] for check in checks] == [
        "ihv-data-cephfs-west-v1",
        "map-dagster-data-west-v1",
    ]
    for claim, path, minimum in checks:
        assert mounts[path]["readOnly"] is True
        assert claims[mounts[path]["name"]] == claim
        assert int(minimum) > 0
    # 500 GB for the 10 TiB data claim and 15 GiB for the 100 GiB Dagster claim.
    assert [int(check[2]) for check in checks] == [500_000_000_000, 15 * 1024**3]
