"""Regression tests for the rclone-based failure logging wrapper."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_rclone_wrapper_uploads_bundle_on_failure(tmp_path: Path) -> None:
    """Mirror child output and invoke rclone on nonzero exit."""

    wrapper = REPO_ROOT / "scripts" / "run_with_rclone_failure_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone_log = tmp_path / "rclone.log"

    write_executable(
        fake_bin / "rclone",
        "#!/bin/sh\n"
        "printf '%s\\n' \"$*\" >>\"$RCLONE_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "AWS_ACCESS_KEY_ID": "demo-access",
            "AWS_SECRET_ACCESS_KEY": "demo-secret",
            "LOG_S3_BUCKET": "demo-bucket",
            "LOG_S3_PREFIX": "_logs",
            "POD_NAMESPACE": "demo-ns",
            "RESOURCE_NAME": "demo-job",
            "RESOURCE_TYPE": "job",
            "RCLONE_LOG": str(rclone_log),
            "S3_ENDPOINT_URL": "https://s3.example.test",
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )

    proc = subprocess.run(
        [
            "sh",
            str(wrapper),
            "sh",
            "-lc",
            "printf 'demo stdout\\n'; printf 'demo stderr\\n' >&2; exit 6",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 6
    assert "demo stdout" in proc.stdout
    assert "demo stderr" in proc.stderr
    rclone_args = rclone_log.read_text(encoding="utf-8").splitlines()
    assert len(rclone_args) == 1
    assert rclone_args[0].startswith("copy ")
    assert "failurelogs:demo-bucket/_logs/job/demo-ns/demo-job/" in rclone_args[0]


def test_rclone_wrapper_skips_upload_on_success(tmp_path: Path) -> None:
    """Successful commands do not invoke rclone."""

    wrapper = REPO_ROOT / "scripts" / "run_with_rclone_failure_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone_log = tmp_path / "rclone.log"

    write_executable(
        fake_bin / "rclone",
        "#!/bin/sh\n"
        "printf '%s\\n' \"$*\" >>\"$RCLONE_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "RCLONE_LOG": str(rclone_log),
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )

    proc = subprocess.run(
        ["sh", str(wrapper), "sh", "-lc", "printf 'ok\\n'"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 0
    assert proc.stdout == "ok\n"
    assert not rclone_log.exists()


def test_rclone_wrapper_ignores_removed_job_name_alias(tmp_path: Path) -> None:
    """Use POD_NAME instead of the removed JOB_NAME compatibility alias."""

    wrapper = REPO_ROOT / "scripts" / "run_with_rclone_failure_logging.sh"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone_log = tmp_path / "rclone.log"

    write_executable(
        fake_bin / "rclone",
        "#!/bin/sh\n"
        "printf '%s\\n' \"$*\" >>\"$RCLONE_LOG\"\n",
    )

    env = os.environ.copy()
    env.update(
        {
            "AWS_ACCESS_KEY_ID": "demo-access",
            "AWS_SECRET_ACCESS_KEY": "demo-secret",
            "JOB_NAME": "removed-alias",
            "POD_NAME": "demo-pod",
            "RCLONE_LOG": str(rclone_log),
            "PATH": f"{fake_bin}:{env.get('PATH', '')}",
        }
    )

    proc = subprocess.run(
        ["sh", str(wrapper), "sh", "-lc", "exit 3"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 3
    assert "failurelogs:ihv-cenic/_logs/job/ihv-cenic/demo-pod/" in rclone_log.read_text(
        encoding="utf-8"
    )
