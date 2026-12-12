"""Regression tests for the rclone-based failure logging wrapper."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.support.failure_logging_test_support import (
    alert_module_call,
    setup_alert_module_python_harness,
    setup_shell_arg_logger_harness,
    wrapped_command_failure_alert_args,
    wrapped_command_ok_alert_args,
)
from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]
WRAPPER = REPO_ROOT / "k8s/failure_logging/run_with_rclone_failure_logging.sh"


def test_rclone_wrapper_uploads_bundle_on_failure(tmp_path: Path) -> None:
    """Mirror child output and invoke rclone on nonzero exit."""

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
            str(WRAPPER),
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
        ["sh", str(WRAPPER), "sh", "-lc", "printf 'ok\\n'"],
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
        ["sh", str(WRAPPER), "sh", "-lc", "exit 3"],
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
    write_executable(
        binary,
        f"#!{sys.executable}\n"
        "import os, pathlib, shutil, sys\n"
        "config = pathlib.Path(sys.argv[sys.argv.index('--config') + 1])\n"
        "assert 'demo-secret' in config.read_text()\n"
        "assert config.stat().st_mode & 0o077 == 0\n"
        "pathlib.Path(os.environ['CONFIG_PATH_RECORD']).write_text(str(config))\n"
        "shutil.copytree(sys.argv[2], os.environ['UPLOADED_BUNDLE'])\n"
        "sys.exit(int(os.environ['UPLOAD_STATUS']))\n",
    )
    destination = tmp_path / "uploaded"
    config_record = tmp_path / "config-path"
    result = subprocess.run(
        [
            "sh",
            str(WRAPPER),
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


def _start_terminable_wrapper(
    tmp_path: Path, command: str, **env: str
) -> tuple[subprocess.Popen[bytes], Path, Path]:
    """Start the wrapper with a fake rclone that copies the uploaded bundle.

    The fake rclone adds one line to ``tmp_path / "uploads"`` per call. With
    ``RCLONE_TERMS_WRAPPER=1`` its first call also sends TERM to the wrapper.

    Returns the wrapper process, its stdout file, and the uploaded bundle path.
    """
    harness = setup_alert_module_python_harness(tmp_path)
    binary = tmp_path / "bin" / "rclone"
    write_executable(
        binary,
        f"#!{sys.executable}\n"
        "import os, shutil, signal, sys\n"
        "with open(os.environ['UPLOAD_LOG'], 'a+') as log:\n"
        "    log.write('upload\\n')\n"
        "    log.seek(0)\n"
        "    first = log.read() == 'upload\\n'\n"
        "if first and os.environ.get('RCLONE_TERMS_WRAPPER') == '1':\n"
        "    os.kill(os.getppid(), signal.SIGTERM)\n"
        "shutil.copytree(sys.argv[2], os.environ['UPLOADED_BUNDLE'], dirs_exist_ok=True)\n",
    )
    destination = tmp_path / "uploaded"
    output = tmp_path / "wrapper-stdout"
    with output.open("w") as stdout:
        proc = subprocess.Popen(
            [
                "sh",
                str(WRAPPER),
                "sh",
                "-c",
                command,
            ],
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            env=harness.env_with(
                AWS_ACCESS_KEY_ID="demo-access",
                AWS_SECRET_ACCESS_KEY="demo-secret",
                LOG_CAPTURE_DIR=str(tmp_path),
                UPLOADED_BUNDLE=str(destination),
                UPLOAD_LOG=str(tmp_path / "uploads"),
                **env,
            ),
            start_new_session=True,
        )
    deadline = time.monotonic() + 10
    while "started" not in output.read_text() and time.monotonic() < deadline:
        time.sleep(0.05)
    return proc, output, destination


def _stop_process_group(proc: subprocess.Popen[bytes]) -> None:
    """Kill the wrapper's leftover children, such as the test command's sleep."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


@pytest.mark.parametrize(
    ("trap_action", "grace_env"),
    [
        # A child of the command writes after the command exits, so the upload must wait
        # for the output readers.
        pytest.param(
            '(sleep 0.3; echo stopping) & touch "$TERM_MARK"; exit 143',
            {},
            id="late-output-from-a-child",
        ),
        # The command itself still runs when a broken watchdog would send KILL. A grace of
        # more than 5 digits falls back to 10 seconds. Unchecked, macOS and BusyBox sleep
        # reject this value at once.
        pytest.param(
            'touch "$TERM_MARK"; sleep 0.3; echo stopping; exit 143',
            {"FAILURE_LOG_TERM_GRACE_SECONDS": "99999999999999999999"},
            id="grace-too-long",
        ),
    ],
)
def test_rclone_wrapper_uploads_bundle_when_terminated(
    tmp_path: Path, trap_action: str, grace_env: dict[str, str]
) -> None:
    """A deadline TERM reaches the command, and its last output is uploaded.

    The output pipes leave the bundle first, because rclone cannot copy a FIFO.
    """
    marker = tmp_path / "command-got-term"
    command = f"trap '{trap_action}' TERM; echo started; sleep 30 & wait"
    proc, output, destination = _start_terminable_wrapper(
        tmp_path, command, TERM_MARK=str(marker), **grace_env
    )
    try:
        assert "started" in output.read_text()
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 143
        assert marker.exists()
        uploaded = (destination / "stdout.log").read_text()
        assert "started" in uploaded
        assert "stopping" in uploaded
        assert "exit_code=143" in (destination / "metadata.env").read_text()
        (bundle,) = tmp_path.glob("ihv-rclone-failure.*")
        assert [path.name for path in bundle.iterdir() if path.is_fifo()] == []
    finally:
        _stop_process_group(proc)


def test_rclone_wrapper_uploads_and_alerts_once_when_terminated_during_the_upload(
    tmp_path: Path,
) -> None:
    """A second TERM during the upload starts no second upload and no second alert."""
    proc, _output, destination = _start_terminable_wrapper(
        tmp_path, "echo started; sleep 30 & wait", RCLONE_TERMS_WRAPPER="1"
    )
    try:
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 143
        assert (tmp_path / "uploads").read_text() == "upload\n"
        alerts = (tmp_path / "alert-module.log").read_text().splitlines()
        assert len(alerts) == 1, alerts
        assert "exit_code=143" in (destination / "metadata.env").read_text()
    finally:
        _stop_process_group(proc)


def test_rclone_wrapper_uploads_after_the_grace_when_terminate_is_ignored(
    tmp_path: Path,
) -> None:
    """A command that ignores TERM is killed after the grace, and the log is uploaded."""
    proc, output, destination = _start_terminable_wrapper(
        tmp_path,
        "trap '' TERM; echo started; sleep 30",
        FAILURE_LOG_TERM_GRACE_SECONDS="1",
    )
    try:
        assert "started" in output.read_text()
        started = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 143
        assert time.monotonic() - started >= 1
        assert "started" in (destination / "stdout.log").read_text()
    finally:
        _stop_process_group(proc)


def test_rclone_wrapper_runs_the_command_with_stdin_closed(tmp_path: Path) -> None:
    """A caller with no standard input still gets its command run."""
    harness = setup_alert_module_python_harness(tmp_path)
    proc = subprocess.run(
        ["sh", "-c", 'exec 0<&-; exec sh "$0" sh -c "echo ran"', str(WRAPPER)],
        check=False,
        capture_output=True,
        text=True,
        env=harness.env_with(LOG_CAPTURE_DIR=str(tmp_path)),
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "ran\n"


def test_rclone_wrapper_stops_an_upload_that_outlasts_its_limit(tmp_path: Path) -> None:
    """A stalled upload ends at its limit, so the wrapper exits inside the Pod grace."""
    harness = setup_alert_module_python_harness(tmp_path)
    binary = tmp_path / "bin" / "rclone"
    write_executable(binary, "#!/bin/sh\nexec sleep 60\n")
    env = harness.env_with(
        AWS_ACCESS_KEY_ID="demo-access",
        AWS_SECRET_ACCESS_KEY="demo-secret",
        LOG_CAPTURE_DIR=str(tmp_path),
        SEND_FAILURE_ALERTS="0",
        FAILURE_LOG_UPLOAD_LIMIT_SECONDS="1",
    )
    proc = subprocess.Popen(
        ["sh", str(WRAPPER), "sh", "-c", "echo before; exit 6"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        deadline = time.monotonic() + 6
        while proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        assert proc.poll() is not None, "the wrapper still waits for the stalled upload"
        out, err = proc.communicate()
        assert proc.returncode == 6
        assert out == b"before\n"
        assert b"stopped the failure bundle upload after 1 seconds" in err
    finally:
        _stop_process_group(proc)


@pytest.mark.parametrize(
    ("hide", "seen"),
    [
        ("1", "id=unset secret=unset"),
        ("0", "id=demo-access secret=demo-secret"),
        (None, "id=demo-access secret=demo-secret"),
    ],
)
def test_rclone_wrapper_hides_the_upload_keys_from_the_command_on_request(
    tmp_path: Path, hide: str | None, seen: str
) -> None:
    """Only FAILURE_LOG_HIDE_S3_KEYS=1 hides the keys from the command. The upload has them."""
    harness = setup_alert_module_python_harness(tmp_path)
    binary = tmp_path / "bin" / "rclone"
    write_executable(
        binary,
        f"#!{sys.executable}\n"
        "import os, pathlib, shutil, sys\n"
        "config = pathlib.Path(sys.argv[sys.argv.index('--config') + 1])\n"
        "text = config.read_text()\n"
        "assert 'demo-access' in text and 'demo-secret' in text\n"
        "shutil.copytree(sys.argv[2], os.environ['UPLOADED_BUNDLE'])\n",
    )
    destination = tmp_path / "uploaded"
    flag = {} if hide is None else {"FAILURE_LOG_HIDE_S3_KEYS": hide}
    result = subprocess.run(
        [
            "sh",
            str(WRAPPER),
            "sh",
            "-c",
            'echo "id=${AWS_ACCESS_KEY_ID-unset} secret=${AWS_SECRET_ACCESS_KEY-unset}"'
            "; exit 6",
        ],
        capture_output=True,
        text=True,
        env=harness.env_with(
            AWS_ACCESS_KEY_ID="demo-access",
            AWS_SECRET_ACCESS_KEY="demo-secret",
            UPLOADED_BUNDLE=str(destination),
            LOG_CAPTURE_DIR=str(tmp_path),
            SEND_FAILURE_ALERTS="0",
            **flag,
        ),
    )
    assert result.returncode == 6, result.stderr
    assert result.stdout == f"{seen}\n"
    assert (destination / "stdout.log").is_file(), f"the upload lacked a key: {result.stderr}"
    assert (destination / "stdout.log").read_text() == f"{seen}\n"
