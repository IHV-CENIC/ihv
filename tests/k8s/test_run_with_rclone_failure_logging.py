"""Regression tests for the rclone-based failure logging wrapper."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.support.failure_logging_test_support import (
    alert_module_call,
    setup_alert_module_python_harness,
    setup_shell_arg_logger_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_ok_alert_args,
)


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_rclone_wrapper_uploads_bundle_on_failure(tmp_path: Path) -> None:
    """Mirror child output and invoke rclone on nonzero exit."""

    wrapper = REPO_ROOT / "k8s/failure_logging/run_with_rclone_failure_logging.sh"
    alert_harness = setup_alert_module_python_harness(tmp_path)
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
        LOG_S3_ENDPOINT_URL="https://s3.example.test",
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
    alert_call = alert_harness.recorded_args()[0]
    expected_alert_args = wrapped_command_failure_alert_args(
        "job/run",
        "demo job/name",
        "demo ns",
        6,
    )
    assert alert_call.startswith(alert_module_call(expected_alert_args))
    assert " --details-file " in alert_call
    assert alert_call.endswith("/stderr.log")


def test_rclone_wrapper_skips_upload_on_success(tmp_path: Path) -> None:
    """Successful commands do not invoke rclone."""

    wrapper = REPO_ROOT / "k8s/failure_logging/run_with_rclone_failure_logging.sh"
    alert_harness = setup_alert_module_python_harness(tmp_path)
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
    assert alert_harness.recorded_args() == [
        alert_module_call(wrapped_command_ok_alert_args("job", "demo-job", "demo-ns"))
    ]


def test_rclone_wrapper_ignores_removed_compatibility_aliases(tmp_path: Path) -> None:
    """Use canonical defaults instead of removed job and namespace aliases."""

    wrapper = REPO_ROOT / "k8s/failure_logging/run_with_rclone_failure_logging.sh"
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


@pytest.mark.parametrize("upload_status", [0, 9])
def test_rclone_wrapper_keeps_upload_credentials_outside_failure_bundle(
    tmp_path: Path, upload_status: int
) -> None:
    """Upload diagnostics without the temporary credential configuration."""
    harness = setup_alert_module_python_harness(tmp_path)
    binary = tmp_path / "bin" / "rclone"
    binary.write_text(
        f"#!{sys.executable}\n"
        "import os, pathlib, shutil, sys\n"
        "config = pathlib.Path(sys.argv[sys.argv.index('--config') + 1])\n"
        "assert 'demo-secret' in config.read_text()\n"
        "assert config.stat().st_mode & 0o077 == 0\n"
        "pathlib.Path(os.environ['CONFIG_PATH_RECORD']).write_text(str(config))\n"
        "shutil.copytree(sys.argv[2], os.environ['UPLOADED_BUNDLE'])\n"
        "sys.exit(int(os.environ['UPLOAD_STATUS']))\n"
    )
    binary.chmod(0o755)
    destination = tmp_path / "uploaded"
    config_record = tmp_path / "config-path"
    result = subprocess.run(
        [
            "sh",
            str(REPO_ROOT / "k8s/failure_logging/run_with_rclone_failure_logging.sh"),
            "sh",
            "-c",
            "exit 6",
        ],
        capture_output=True,
        text=True,
        env=harness.env_with(
            AWS_ACCESS_KEY_ID="demo-access",
            AWS_SECRET_ACCESS_KEY="demo-secret",
            CONFIG_PATH_RECORD=str(config_record),
            UPLOADED_BUNDLE=str(destination),
            LOG_CAPTURE_DIR=str(tmp_path),
            UPLOAD_STATUS=str(upload_status),
        ),
    )
    assert result.returncode == 6
    assert (destination / "metadata.env").is_file(), result.stderr
    assert (destination / "stdout.log").is_file()
    assert (destination / "stderr.log").is_file()
    assert not any(b"demo-secret" in path.read_bytes() for path in destination.iterdir())
    assert not Path(config_record.read_text()).exists()
    assert len(harness.recorded_args()) == 1
