"""Contracts for the independent East ChirpStack ciphertext copy."""

from pathlib import Path
import re
import subprocess

import yaml

from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of


ROOT = Path(__file__).resolve().parents[2]
COPY_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east.yaml"
READBACK_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east-readback.job.yaml"


def test_east_copy_keeps_completed_files_and_verifies_new_bytes() -> None:
    """Copy ciphertext into East CephFS without syncing source deletions."""

    claim, cronjob = manifest_documents(COPY_MANIFEST)
    pod = pod_spec_of(cronjob)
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


def test_east_copy_logs_each_file_before_a_deadline_can_stop_it() -> None:
    """Name each file before its copy, so a deadline stop leaves the file in progress.

    The wrapper saves stdout at a stop. On December 11 a 30-minute deadline stopped a run
    whose saved stdout was empty, because the loop printed nothing.
    """

    _claim, cronjob = manifest_documents(COPY_MANIFEST)
    script = pod_spec_of(cronjob)["containers"][0]["args"][0]

    count = script.index(
        'echo "Checking $(wc -l < "${names}" | tr -d \' \') ${database} names."'
    )
    start = script.index('echo "Copying ${database}/${filename}."')
    copy = script.index('rclone copyto "${source_file}" "${part_file}"')
    done = script.index('echo "Copied ${database}/${filename}."')
    hashed = script.index('echo "Hashed the East copy of ${database}/${filename}."')
    assert count < start < copy < done
    assert script.index('if [ -f "${target_file}" ] && [ ! -f "${hash_file}" ]; then') < hashed


def test_east_copy_logs_the_transfer_rate_of_each_read() -> None:
    """Print rclone's one-line stats each minute, so a deadline stop shows the read rate.

    On December 13 the 09:30 UTC run stopped in its copy of a 1.38 GB Mosquitto backup
    after 26 minutes, which the 8 MiB/s limit allows in 3. Its saved stdout named the file
    but could not show whether the copy or the hash read was slow.
    """

    _claim, cronjob = manifest_documents(COPY_MANIFEST)
    script = pod_spec_of(cronjob)["containers"][0]["args"][0]

    first_read = script.index("rclone lsf")
    for setting in (
        "export RCLONE_STATS=1m",
        "export RCLONE_STATS_ONE_LINE=true",
        "export RCLONE_STATS_LOG_LEVEL=NOTICE",
    ):
        assert script.index(setting) < first_read


def test_readback_uses_only_the_east_claim() -> None:
    """Verify the East files without the West S3 Secret or write access."""

    job = yaml.safe_load(READBACK_MANIFEST.read_text())
    pod = pod_spec_of(job)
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
        "@sha256:60da34398b3d5b3364a6bd9bd6fbebd2f8f3044147ed50212d0f3833448cf719"
    )
    assert container["command"] == [
        "python3",
        "-B",
        "/workspace/storage/scripts/chirpstack_readback/archive_readback.py",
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

    _claim, cronjob = manifest_documents(COPY_MANIFEST)
    script = pod_spec_of(cronjob)["containers"][0]["args"][0]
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
