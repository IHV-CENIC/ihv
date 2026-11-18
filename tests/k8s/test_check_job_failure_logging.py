"""Regression coverage for S3-backed failure logging in the job inspection helper."""

from __future__ import annotations

import subprocess
from pathlib import Path

from tests.support.failure_log_kubectl_test_support import write_job_failure_log_kubectl_fake
from tests.support.failure_log_s3_test_support import setup_fake_s3_failure_log_harness


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_check_job_sources_direct_splat_helper_owners() -> None:
    """Keep the deleted aggregate helper from returning to the Job checker."""

    source = (REPO_ROOT / "k8s/jobs/check_job.sh").read_text(encoding="utf-8")

    assert 'source "${here}/../../splat/scripts/scene_identity.sh"' in source
    assert 'common_sh="${here}/common.sh"' not in source
    assert 'if [[ ! -f "${common_sh}" ]]' not in source


def test_check_job_persists_failure_logs_to_s3(tmp_path: Path) -> None:
    """Persist a structured S3 triage bundle when the job checker sees a failed wait."""
    check_job = REPO_ROOT / "k8s/jobs/check_job.sh"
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
    harness.assert_bundle_contains(
        bundle_dir,
        {
            "metadata.txt": "job reported failed while waiting",
            "job-describe.txt": "job describe output",
            "pods.txt": "demo-pod Failed",
        },
    )
    harness.assert_persisted_uri_reported(proc.stderr, "job", "demo-ns", "demo-job")
