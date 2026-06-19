"""Regression coverage for S3-backed failure logging in the shared Kubernetes job waiter."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_log_kubectl_test_support import write_job_failure_log_kubectl_fake
from failure_log_s3_test_support import setup_fake_s3_failure_log_harness


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_wait_job_persists_failure_logs_to_s3(tmp_path: Path) -> None:
    """Persist a structured S3 triage bundle when the shared job wait helper fails."""
    wait_job = REPO_ROOT / "scripts" / "wait_job.sh"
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
