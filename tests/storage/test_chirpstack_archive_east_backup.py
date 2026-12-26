"""Contracts for the independent East ChirpStack ciphertext copy."""

import re
import subprocess
from pathlib import Path

import yaml

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of

ROOT = Path(__file__).resolve().parents[2]
COPY_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east.yaml"
READBACK_MANIFEST = ROOT / "storage/k8s/chirpstack-archive-backup-east-readback.job.yaml"


def test_east_copy_runs_in_the_region_of_its_claim() -> None:
    """Require a us-east node, because each run hashes about 2.3 GB of the East claim.

    On December 26 the hashes took 23 minutes from Korea and passed the deadline from
    us-central. On December 14 a whole run took 8 minutes on a us-east node.
    """

    _claim, cronjob = manifest_documents(COPY_MANIFEST)
    pod = pod_spec_of(cronjob)

    assert pod["nodeSelector"] == {"topology.kubernetes.io/region": "us-east"}
    node_affinity = pod["affinity"]["nodeAffinity"]
    assert "preferredDuringSchedulingIgnoredDuringExecution" not in node_affinity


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
    assert 'backup_set_day="$(newest_complete_day < "${backup_index}")"' in script
    assert (
        'newest_files_of_day "${backup_set_day}" < "${backup_index}" > "${verified_files}"'
        in script
    )
    assert "while read -r database verified_file; do" in script
    assert "The latest East encrypted backup failed checksum verification." in script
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
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-alert-audit-backup")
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


def _day_functions() -> str:
    _claim, cronjob = manifest_documents(COPY_MANIFEST)
    script = pod_spec_of(cronjob)["containers"][0]["args"][0]
    functions = [
        re.search(rf"(?ms)^{name}\(\) \{{.*?^\}}", script)
        for name in ("newest_complete_day", "newest_files_of_day")
    ]
    assert all(functions), "the copy script defines both day functions"
    return "\n".join(match.group() for match in functions if match)


def _run_day_functions(index: str, call: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["/bin/sh", "-c", _day_functions() + "\n" + call],
        input=index,
        capture_output=True,
        text=True,
        check=False,
    )


def _index(*files: tuple[str, str]) -> str:
    """Return copy index lines: kind, UTC day, database, and filename."""

    lines = []
    for database, filename in files:
        kind = filename.split("-")[0] if database == "chirpstack_state" else database
        lines.append(f"{kind} {filename.split('-')[1][:8]} {database} {filename}\n")
    return "".join(lines)


DECEMBER_14_INDEX = _index(
    ("chirpstack_integration", "chirpstack_integration-20261213T090012Z.dump.age"),
    ("chirpstack_integration", "chirpstack_integration-20261214T034043Z.dump.age"),
    ("chirpstack", "chirpstack-20261213T091004Z.dump.age"),
    ("chirpstack_state", "mosquitto-20261213T092001Z.db.age"),
    ("chirpstack_state", "mosquitto_archive-20261213T092002Z.db.age"),
    ("chirpstack_state", "redis-20261213T092003Z.rdb.age"),
)


def test_east_copy_uses_the_newest_complete_backup_day() -> None:
    """Pick the newest UTC day that has every backup kind, not the newest file of each.

    On December 14 an extra archive backup at 03:40 UTC wrote a December 14 integration dump
    while the other dumps were from December 13, and five hourly copies failed until the 09:00
    UTC set arrived.
    """

    day = _run_day_functions(DECEMBER_14_INDEX, "newest_complete_day")
    assert day.returncode == 0, day.stderr
    assert day.stdout == "20261213\n"

    files = _run_day_functions(DECEMBER_14_INDEX, "newest_files_of_day 20261213 | sort")
    assert files.returncode == 0, files.stderr
    assert files.stdout.splitlines() == [
        "chirpstack chirpstack-20261213T091004Z.dump.age",
        "chirpstack_integration chirpstack_integration-20261213T090012Z.dump.age",
        "chirpstack_state mosquitto-20261213T092001Z.db.age",
        "chirpstack_state mosquitto_archive-20261213T092002Z.db.age",
        "chirpstack_state redis-20261213T092003Z.rdb.age",
    ]

    next_day = DECEMBER_14_INDEX + _index(
        ("chirpstack_integration", "chirpstack_integration-20261214T090011Z.dump.age"),
        ("chirpstack", "chirpstack-20261214T091003Z.dump.age"),
        ("chirpstack_state", "mosquitto-20261214T092001Z.db.age"),
        ("chirpstack_state", "mosquitto_archive-20261214T092002Z.db.age"),
        ("chirpstack_state", "redis-20261214T092003Z.rdb.age"),
    )
    assert _run_day_functions(next_day, "newest_complete_day").stdout == "20261214\n"
    newest = _run_day_functions(next_day, "newest_files_of_day 20261214").stdout
    assert "chirpstack_integration chirpstack_integration-20261214T090011Z.dump.age" in newest
    assert "034043Z" not in newest


def test_east_copy_reports_no_complete_backup_day() -> None:
    """Return no day when a backup kind is missing, so the copy stops before retention."""

    without_state_archive = (
        "\n".join(
            line
            for line in DECEMBER_14_INDEX.splitlines()
            if not line.startswith("mosquitto_archive")
        )
        + "\n"
    )
    day = _run_day_functions(without_state_archive, "newest_complete_day")
    assert day.returncode == 0, day.stderr
    assert day.stdout == ""

    _claim, cronjob = manifest_documents(COPY_MANIFEST)
    script = pod_spec_of(cronjob)["containers"][0]["args"][0]
    assert "West S3 has no UTC day with every ChirpStack backup." in script
    assert script.index("newest_complete_day <") < script.index("latest_allowed_day=")
    assert script.index("latest_allowed_day=") < script.index("rm -- ")
