"""Regression coverage for shared manual CronJob trigger helpers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
HELPER = REPO_ROOT / "scripts" / "cronjob_manual_trigger_common.sh"
TRIGGER = REPO_ROOT / "storage" / "scripts" / "trigger_s3_to_cephfs_now.sh"


def test_manual_cronjob_helper_builds_name_and_create_call(tmp_path: Path) -> None:
    """Keep the shared helper on the common manual-job naming and create flow."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"

    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
        }
    )

    proc = subprocess.run(
        [
            "/bin/bash",
            "--noprofile",
            "--norc",
            "-lc",
            (
                f"source '{HELPER}'\n"
                "job_name=\"$(manual_cronjob_job_name demo-cron run-123)\"\n"
                "printf 'job=%s\\n' \"$job_name\"\n"
                "create_manual_cronjob_job demo-ns demo-cron \"$job_name\"\n"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == ["job=demo-cron-manual-run-123"]
    assert kubectl_log.read_text(encoding="utf-8").splitlines() == [
        "-n demo-ns create job --from=cronjob/demo-cron demo-cron-manual-run-123"
    ]


def test_storage_trigger_uses_shared_manual_cronjob_helper(tmp_path: Path) -> None:
    """Keep the storage trigger wrapper on the shared manual CronJob trigger path."""
    temp_repo = tmp_path / "repo"
    storage_scripts_dir = temp_repo / "storage" / "scripts"
    shared_scripts_dir = temp_repo / "scripts"
    storage_scripts_dir.mkdir(parents=True)
    shared_scripts_dir.mkdir(parents=True)

    (storage_scripts_dir / "trigger_s3_to_cephfs_now.sh").write_text(
        TRIGGER.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (storage_scripts_dir / "trigger_s3_to_cephfs_now.sh").chmod(0o755)
    (shared_scripts_dir / "cronjob_manual_trigger_common.sh").write_text(
        HELPER.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (shared_scripts_dir / "cronjob_manual_trigger_common.sh").chmod(0o755)

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    kubectl_log = tmp_path / "kubectl.log"
    write_executable(
        fake_bin / "kubectl",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$KUBECTL_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "KUBECTL_LOG": str(kubectl_log),
            "PATH": f"{fake_bin}:/usr/bin:/bin",
        }
    )

    proc = subprocess.run(
        ["/bin/bash", str(storage_scripts_dir / "trigger_s3_to_cephfs_now.sh"), "run-456"],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert kubectl_log.read_text(encoding="utf-8").splitlines() == [
        "-n ihv-cenic create job --from=cronjob/ihv-s3-to-cephfs-nightly "
        "ihv-s3-to-cephfs-nightly-manual-run-456"
    ]
    assert "Job 'ihv-s3-to-cephfs-nightly-manual-run-456' created" in proc.stdout
    assert (
        "kubectl -n ihv-cenic logs -f job/ihv-s3-to-cephfs-nightly-manual-run-456 -c sync"
        in proc.stdout
    )
