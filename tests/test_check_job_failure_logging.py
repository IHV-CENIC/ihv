"""Regression coverage for S3-backed failure logging in the job inspection helper."""

from __future__ import annotations

import subprocess
from pathlib import Path

from failure_logging_test_support import (
    setup_fake_s3_failure_log_harness,
    write_job_failure_log_kubectl_fake,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_check_job_persists_failure_logs_to_s3(tmp_path: Path) -> None:
    """Persist a structured S3 triage bundle when the job checker sees a failed wait."""
    check_job = REPO_ROOT / "scripts" / "check_job.sh"
    harness = setup_fake_s3_failure_log_harness(tmp_path)

    write_job_failure_log_kubectl_fake(
        harness.fake_bin / "kubectl",
        job_failed=True,
        pod_status="Failed",
    )
    env = harness.env | {"SCENE_CONFIG_LOADED": "1"}

    proc = subprocess.run(
        [
            "bash",
            str(check_job),
            "demo-job",
            "demo-ns",
            "--wait",
            "--poll",
            "0",
            "--timeout",
            "1",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert proc.returncode == 2
    bundle_dir = harness.single_persisted_bundle("job", "demo-ns", "demo-job")
    assert "job reported failed while waiting" in (bundle_dir / "metadata.txt").read_text(
        encoding="utf-8"
    )
    assert "job describe output" in (bundle_dir / "job-describe.txt").read_text(
        encoding="utf-8"
    )
    assert "demo-pod Failed" in (bundle_dir / "pods.txt").read_text(encoding="utf-8")
    assert (
        "Persisted failure logs to s3://ihv-cenic/_logs/job/demo-ns/demo-job/" in proc.stderr
    )
