"""Contracts for the independent East ChirpStack ciphertext copy."""

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
COPY_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east.yaml"
READBACK_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east-readback.job.yaml"


def test_east_copy_keeps_completed_files_and_verifies_new_bytes() -> None:
    """Copy ciphertext into East CephFS without syncing source deletions."""

    claim, cronjob = yaml.safe_load_all(COPY_MANIFEST.read_text())
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod["containers"][0]
    script = container["args"][0]

    assert claim["spec"]["storageClassName"] == "rook-cephfs-east"
    assert claim["spec"]["resources"]["requests"]["storage"] == "50Gi"
    assert cronjob["spec"]["schedule"] == "30 * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    assert pod["volumes"][0]["persistentVolumeClaim"]["claimName"] == claim["metadata"]["name"]
    assert pod["automountServiceAccountToken"] is False
    assert container["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    assert container["securityContext"]["capabilities"] == {"drop": ["ALL"]}
    assert "rclone copyto" in script
    assert "--immutable" in script
    assert "source_sha" in script and "target_sha" in script
    assert "sha256sum" in script
    assert "rclone sync" not in script
    assert "rclone delete" not in script


def test_readback_uses_only_the_east_claim() -> None:
    """Verify the East files without the West S3 Secret or write access."""

    job = yaml.safe_load(READBACK_MANIFEST.read_text())
    pod = job["spec"]["template"]["spec"]
    container = pod["containers"][0]

    assert pod["automountServiceAccountToken"] is False
    assert "envFrom" not in container
    assert pod["volumes"][0]["persistentVolumeClaim"] == {
        "claimName": "chirpstack-archive-backup-east",
        "readOnly": True,
    }
    assert container["volumeMounts"][0]["readOnly"] is True
    assert "sha256sum -c" in container["args"][0]
