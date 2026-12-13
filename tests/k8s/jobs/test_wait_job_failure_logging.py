"""Regression coverage for S3-backed failure logging in the shared Kubernetes job waiter."""

from __future__ import annotations

import subprocess
import os
import signal
import time
from pathlib import Path

import pytest

from tests.support.failure_log_kubectl_test_support import write_job_failure_log_kubectl_fake
from tests.support.failure_log_s3_test_support import setup_fake_s3_failure_log_harness
from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]
# Parallel test workers can delay the start of the Python kubectl fakes by seconds. Stay
# below their 30-second sleeps, so a waiter that leaves a watcher running still fails.
WATCHER_SECONDS = 15


@pytest.mark.parametrize(
    "outcome",
    ["failed", "complete", "observer-error", "timeout", "cancelled", "observer-killed"],
)
def test_wait_job_finishes_and_reaps_both_condition_watchers(tmp_path, outcome):
    """A terminal failure ends the success wait; observer errors do not invent failure."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake = fake_bin / "kubectl"
    write_executable(
        fake,
        "#!/usr/bin/env python3\n"
        "import os, signal, sys, time\n"
        "from pathlib import Path\n"
        "condition = next((x.split('=')[-1] for x in sys.argv\n"
        "                  if x.startswith('--for=')), None)\n"
        "if condition is None: raise SystemExit(0)\n"
        "pid_path = Path(os.environ['WAIT_TEST_DIR'], condition + '.pid')\n"
        "pending_path = pid_path.with_suffix('.pending')\n"
        "pending_path.write_text(str(os.getpid()))\n"
        "pending_path.replace(pid_path)\n"
        "outcome = os.environ['WAIT_TEST_OUTCOME']\n"
        "if condition == 'failed':\n"
        " if outcome == 'failed':\n"
        "  time.sleep(0.1); print('failed:0', flush=True); raise SystemExit(0)\n"
        " if outcome == 'observer-error': raise SystemExit(1)\n"
        " time.sleep(30); raise SystemExit(1)\n"
        "if outcome == 'observer-killed': os.kill(os.getpid(), signal.SIGKILL)\n"
        "if outcome in ('complete', 'observer-error'):\n"
        " time.sleep(0.2); print('complete:0', flush=True); raise SystemExit(0)\n"
        "if outcome == 'timeout': time.sleep(0.2); raise SystemExit(1)\n"
        "time.sleep(30); raise SystemExit(1)\n",
    )
    env = {
        **os.environ,
        "PATH": str(fake_bin) + os.pathsep + os.environ["PATH"],
        "WAIT_TEST_DIR": str(tmp_path),
        "TMPDIR": str(tmp_path),
        "WAIT_TEST_OUTCOME": outcome,
        "WAIT_TIMEOUT": "20m",
        "PERSIST_FAILURE_LOGS": "0",
    }
    try:
        command = ["bash", str(REPO_ROOT / "k8s/jobs/wait_job.sh"), "demo-job", "demo-ns"]
        if outcome == "cancelled":
            process = subprocess.Popen(
                command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
            try:
                deadline = time.monotonic() + WATCHER_SECONDS
                while len(list(tmp_path.glob("*.pid"))) != 2:
                    assert process.poll() is None, "Waiter ended before its watchers started"
                    assert time.monotonic() < deadline, "Both condition watchers must start"
                    time.sleep(0.01)
                process.terminate()
                process.communicate(timeout=WATCHER_SECONDS)
                assert process.returncode == 143
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=WATCHER_SECONDS)
        else:
            result = subprocess.run(
                command,
                env=env,
                capture_output=True,
                text=True,
                timeout=WATCHER_SECONDS,
                check=False,
            )
            assert result.returncode == (0 if outcome in ("complete", "observer-error") else 1)
        assert not list(tmp_path.glob("ihv-job-wait.*"))
        for path in tmp_path.glob("*.pid"):
            with pytest.raises(ProcessLookupError):
                os.kill(int(path.read_text()), 0)
    finally:
        # Also bound the red case against the old waiter, which leaves its kubectl child alive.
        for path in tmp_path.glob("*.pid"):
            try:
                os.kill(int(path.read_text()), signal.SIGTERM)
            except ProcessLookupError:
                pass


def test_wait_job_persists_failure_logs_to_s3(tmp_path: Path) -> None:
    """Persist a structured S3 triage bundle when the shared job wait helper fails."""
    wait_job = REPO_ROOT / "k8s/jobs/wait_job.sh"
    harness = setup_fake_s3_failure_log_harness(tmp_path)

    write_job_failure_log_kubectl_fake(
        harness.fake_bin / "kubectl",
        wait_fails=True,
    )

    proc = subprocess.run(
        ["bash", str(wait_job), "demo-job", "demo-ns"],
        check=False,
        capture_output=True,
        text=True,
        env=harness.env,
    )

    assert proc.returncode == 1
    bundle_dir = harness.single_persisted_bundle("job", "demo-ns", "demo-job")
    harness.assert_bundle_contains(
        bundle_dir,
        {
            "metadata.txt": "job wait for completion failed",
            "job-describe.txt": "job describe output",
            "pods.txt": "demo-pod Running",
            "job-logs.txt": "job logs output",
            "demo-pod-describe.txt": "pod describe output",
            "demo-pod-logs.txt": "pod logs output",
            "demo-pod-previous-logs.txt": "previous pod logs output",
        },
    )
    harness.assert_persisted_uri_reported(proc.stderr, "job", "demo-ns", "demo-job")
