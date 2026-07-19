"""Regression tests for the rclone-based failure logging wrapper."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_logging_test_support import (
    setup_shell_arg_logger_harness,
    setup_wrapped_command_alert_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_ok_alert_args,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_rclone_wrapper_uploads_bundle_on_failure(tmp_path: Path) -> None:
    """Mirror child output and invoke rclone on nonzero exit."""

    wrapper = REPO_ROOT / "scripts" / "run_with_rclone_failure_logging.sh"
    alert_harness = setup_wrapped_command_alert_harness(tmp_path)
    rclone_harness = setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=tmp_path / "bin" / "rclone",
        log_name="rclone.log",
        log_env_var="RCLONE_LOG",
        base_env=alert_harness.env,
        prepend_executable_dir_to_path=True,
    )

    env = rclone_harness.env_with(
        AWS_ACCESS_KEY_ID="demo-access",
        AWS_SECRET_ACCESS_KEY="demo-secret",
        LOG_S3_BUCKET="demo-bucket",
        LOG_S3_PREFIX="_logs",
        POD_NAMESPACE="demo ns",
        RESOURCE_NAME="demo job/name",
        RESOURCE_TYPE="job/run",
        S3_ENDPOINT_URL="https://s3.example.test",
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
    rclone_args = rclone_harness.recorded_args()
    assert len(rclone_args) == 1
    assert rclone_args[0].startswith("copy ")
    assert "failurelogs:demo-bucket/_logs/job-run/demo-ns/demo-job-name/" in rclone_args[0]
    alert_lines = alert_harness.recorded_args()
    expected_alert_args = wrapped_command_failure_alert_args(
        "job/run",
        "demo job/name",
        "demo ns",
        6,
    )
    assert alert_lines[: len(expected_alert_args)] == expected_alert_args
    assert alert_lines[len(expected_alert_args)] == "--details-file"
    assert alert_lines[len(expected_alert_args) + 1].endswith("/stderr.log")


def test_rclone_wrapper_skips_upload_on_success(tmp_path: Path) -> None:
    """Successful commands do not invoke rclone."""

    wrapper = REPO_ROOT / "scripts" / "run_with_rclone_failure_logging.sh"
    alert_harness = setup_wrapped_command_alert_harness(tmp_path)
    rclone_harness = setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=tmp_path / "bin" / "rclone",
        log_name="rclone.log",
        log_env_var="RCLONE_LOG",
        base_env=alert_harness.env,
        prepend_executable_dir_to_path=True,
    )

    env = rclone_harness.env_with(
        K8S_NAMESPACE="demo-ns",
        RESOURCE_NAME="demo-job",
        RESOURCE_TYPE="job",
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
    assert not rclone_harness.log.exists()
    assert alert_harness.recorded_args() == wrapped_command_ok_alert_args(
        "job",
        "demo-job",
        "demo-ns",
    )


def test_rclone_wrapper_ignores_removed_compatibility_aliases(tmp_path: Path) -> None:
    """Use canonical defaults instead of removed job and namespace aliases."""

    wrapper = REPO_ROOT / "scripts" / "run_with_rclone_failure_logging.sh"
    rclone_harness = setup_shell_arg_logger_harness(
        tmp_path,
        executable_path=tmp_path / "bin" / "rclone",
        log_name="rclone.log",
        log_env_var="RCLONE_LOG",
        prepend_executable_dir_to_path=True,
    )

    env = rclone_harness.env_with(
        AWS_ACCESS_KEY_ID="demo-access",
        AWS_SECRET_ACCESS_KEY="demo-secret",
        JOB_NAME="removed-alias",
        NAMESPACE="removed-alias",
        POD_NAME="demo-pod",
    )

    proc = subprocess.run(
        ["sh", str(wrapper), "sh", "-lc", "exit 3"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 3
    assert "failurelogs:ihv-cenic/_logs/job/ihv-cenic/demo-pod/" in (
        rclone_harness.log.read_text(encoding="utf-8")
    )
