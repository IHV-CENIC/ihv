"""Regression coverage for S3-backed failure logging in the shared Kubernetes job waiter."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_logging_test_support import (
    setup_fake_s3_failure_log_harness,
    write_job_failure_log_kubectl_fake,
)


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
    assert "job wait for completion failed" in (bundle_dir / "metadata.txt").read_text(
        encoding="utf-8"
    )
    assert "job describe output" in (bundle_dir / "job-describe.txt").read_text(
        encoding="utf-8"
    )
    assert "demo-pod Running" in (bundle_dir / "pods.txt").read_text(encoding="utf-8")
    assert "job logs output" in (bundle_dir / "job-logs.txt").read_text(encoding="utf-8")
    assert "pod describe output" in (bundle_dir / "demo-pod-describe.txt").read_text(
        encoding="utf-8"
    )
    assert "pod logs output" in (bundle_dir / "demo-pod-logs.txt").read_text(encoding="utf-8")
    assert "previous pod logs output" in (bundle_dir / "demo-pod-previous-logs.txt").read_text(
        encoding="utf-8"
    )
    assert (
        "Persisted failure logs to s3://ihv-cenic/_logs/job/demo-ns/demo-job/" in proc.stderr
    )
