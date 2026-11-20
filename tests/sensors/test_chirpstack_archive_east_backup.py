"""Contracts for the independent East ChirpStack ciphertext copy."""

from pathlib import Path
import re
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[2]
COPY_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east.yaml"
READBACK_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east-readback.job.yaml"


def test_east_copy_keeps_completed_files_and_verifies_new_bytes() -> None:
    """Copy ciphertext into East CephFS without syncing source deletions."""

    claim, cronjob = yaml.safe_load_all(COPY_MANIFEST.read_text())
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod["containers"][0]
    script = container["args"][0]

    assert claim["spec"]["storageClassName"] == "rook-cephfs-east"
    assert claim["spec"]["resources"]["requests"]["storage"] == "100Gi"
    assert cronjob["spec"]["schedule"] == "30 * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    assert pod["volumes"][0]["persistentVolumeClaim"]["claimName"] == claim["metadata"]["name"]
    assert pod["automountServiceAccountToken"] is False
    assert container["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    assert container["securityContext"]["capabilities"] == {"drop": ["ALL"]}
    assert "rclone copyto" in script
    assert "for database in chirpstack_integration chirpstack chirpstack_state; do" in script
    assert 'source_root="archive:ihv-cenic/_backups/${database}"' in script
    assert 'target_root="/archive/${database}"' in script
    assert "--immutable" in script
    assert "source_sha" in script and "target_sha" in script
    assert "sha256sum" in script
    assert '[ -n "${latest_redis}" ] &&' in script
    assert '[ -n "${latest_mosquitto}" ] &&' in script
    assert '[ -n "${latest_mosquitto_archive}" ] ||' in script
    assert '[ "${redis_day}" = "${mosquitto_day}" ] &&' in script
    assert '[ "${redis_day}" = "${archive_day}" ] ||' in script
    assert (
        'set -- "${latest_redis}" "${latest_mosquitto}" "${latest_mosquitto_archive}"'
        in script
    )
    assert "for verified_file do" in script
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
    assert job["spec"]["activeDeadlineSeconds"] == 900
    assert container["image"].endswith(
        "@sha256:68d03987497b7d85d9d58886abf2dd017c254cd236668ac6baeb45c306ab2dc2"
    )
    assert container["command"] == [
        "python3",
        "-B",
        "/workspace/storage/scripts/archive_readback.py",
        "verify",
        "--root",
        "/archive",
        "--plan",
        "/readback/plan.json",
        "--batch",
        "$(READBACK_BATCH_INDEX)",
    ]
    assert container["volumeMounts"][1]["readOnly"] is True
    assert pod["volumes"][1]["configMap"] == {
        "name": "chirpstack-archive-readback-input",
        "items": [{"key": "plan.json", "path": "plan.json"}],
    }


def test_east_copy_rejects_a_mixed_day_recovery_set() -> None:
    """Exercise the deployed shell guard with matching and mismatched backup days."""

    _claim, cronjob = yaml.safe_load_all(COPY_MANIFEST.read_text())
    script = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0][
        "args"
    ][0]
    match = re.search(r"(?ms)^check_set_day\(\) \{.*?^\}", script)
    assert match is not None
    assert 'check_set_day "${backup_day}"' in script
    assert 'backup_day="${latest#"${database}"-}"' in script
    assert 'backup_day="${redis_day}"' in script

    same_day = subprocess.run(
        ["/bin/sh", "-c", match.group() + "\ncheck_set_day 20260929\ncheck_set_day 20260929"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert same_day.returncode == 0, same_day.stderr
    mixed_day = subprocess.run(
        ["/bin/sh", "-c", match.group() + "\ncheck_set_day 20260929\ncheck_set_day 20260930"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert mixed_day.returncode == 1
    assert "different UTC days" in mixed_day.stderr
